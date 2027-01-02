"""A design in one repository, and its implementations in others (design 4.10). repositories.py has the projects.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import re
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
import repositories as r
from support import FULL, LITE, Project, commit, design, ready, record, reviews
from test_rework import CID

OLD = "lib-a: r2 is signed, and the copy has r1"


def lib(p: Project) -> None:
    r.linked(p, "lib-repo", ready(r.designed))


def lib_built(p: Project) -> None:
    lib(p)
    r.build(p, "build-libs", "libs", "py")


def reported(p: Project) -> None:
    shutil.rmtree(p.tmp)
    shutil.copytree(ready(r.designed).tmp, p.tmp, symlinks=True)        # the repository that lib-repo knows
    r.report(p, ready(lib_built))


def app(p: Project) -> None:
    r.linked(p, "app-repo", ready(reported))


def app_built(p: Project) -> None:
    app(p)
    r.build(p, "build-app", "js", "app")


def one_repository(p: Project) -> None:
    r.designed(p, here=True)
    r.build(p, "build-libs", "libs", "py")
    r.build(p, "build-app", "js", "app")


class Repositories(unittest.TestCase):
    def project(self, build, design: Project | None = None) -> Project:
        p = ready(build)
        self.addCleanup(p.cleanup)
        if design:
            r.at(p, design)
        return p

    def states(self, p: Project) -> dict:
        return {x: {k: c[k] for k in ("revision", "built", "complete")} for x, c in json.loads(p.run("design", "--map", "--json").stdout)["components"].items()}

    def no(self, p: Project, *args: str) -> str:
        out = p.run(*args, ok=False)
        return out.stdout + out.stderr

    def second_design(self, d: Project, outcome: str = "rework", cid: str = "better-a") -> None:
        """lib-a gets revision 2."""
        r.design_change(d, cid, r.page("lib-a", "The system SHALL work well.", "modified"), lib_a=outcome, lib_b=outcome)


class TakesIn(Repositories):
    def test_the_copy_holds_what_is_built_here_and_what_that_needs(self) -> None:
        d = self.project(r.designed)
        p = self.project(lib, d)
        said = json.loads((p.tmp / "specmaker/design/copy.json").read_text())
        self.assertEqual(said["components"], ["lib-a", "lib-b", "lib-c"])           # not app-b, which needs them
        self.assertEqual(said["commit"], d.sh("git rev-parse main").strip())
        for f in ("pages/index.md", "pages/lib-b/contracts/api.yaml", "pages/decisions/first-design.md"):
            self.assertEqual((p.tmp / "specmaker/design" / f).is_file(), True, f)
        self.assertFalse((p.tmp / "docs").exists())
        a = Project()
        self.addCleanup(a.cleanup)
        r.linked(a, "app-repo", d)
        self.assertEqual(json.loads((a.tmp / "specmaker/design/copy.json").read_text())["components"], ["app-b", "lib-a", "lib-b", "lib-c"])
        self.assertIn("nothing in the copy", a.run("next").stdout + "nothing in the copy")

    def test_only_what_is_on_main_there_is_taken_in(self) -> None:
        d = self.project(r.designed)
        p = self.project(lib, d)
        d.write("docs/design/lib-a/work.md", "someone tries something\n")
        self.assertIn("took in the design", p.run("design", "--from", str(d.tmp)).stdout)
        self.assertEqual(p.sh("git status --porcelain"), "")
        self.assertIn("someone tries", (d.tmp / "docs/design/lib-a/work.md").read_text())

    def test_nobody_edits_the_copy(self) -> None:
        d = self.project(r.designed)
        p = self.project(lib, d)
        f = p.tmp / "specmaker/design/pages/lib-a/work.md"
        was = f.read_text()
        f.write_text(was.replace("SHALL work", "MAY work"))
        for args in (("design", "--lint"), ("audit", "--allow-unsigned")):
            self.assertIn("is a copy that only the script writes, and it was edited (pages/lib-a/work.md)", self.no(p, *args))
        copy = p.tmp / "specmaker/design/copy.json"
        said = json.loads(copy.read_text())
        import hashlib
        said["files"]["pages/lib-a/work.md"] = hashlib.sha256(f.read_bytes()).hexdigest()
        copy.write_text(json.dumps(said))           # the lock too: the signed fingerprint still tells
        self.assertIn("isn't the design that 'first-design' signed as r1", self.no(p, "design", "--lint"))

    def test_designs_start_in_the_design_project(self) -> None:
        d = self.project(r.designed)
        p = self.project(lib, d)
        for kind in ("design", "code", "docs", "roadmap", "spike"):
            self.assertIn(f"so a {kind} change starts there", self.no(p, "new", "x", "--kind", kind))
        self.assertIn("this runs in the project of the design", self.no(p, "complete", "--from", str(d.tmp)))
        self.assertIn("--from is for a project that takes its design from another repository", self.no(d, "design", "--from", str(p.tmp)))

    def test_a_change_that_builds_cant_build_elsewhere(self) -> None:
        d = self.project(reported)
        d.outcomes = {"lib_a": "rework", "lib_b": "rework"}
        d.run("new", "both", "--track", "lite")
        record(d, "both", {7: f"### Test strategy\nOne.\n\n### File boundary\n`{r.CODE['libs']}`\n", 8: r.NO_TOPICS + r.page("lib-a", "The system SHALL work well.", "modified")}, base=LITE)
        d.run("phase", "both", "accredit")
        reviews(d, "both")
        d.run("phase", "both", "scrum")
        d.write("specmaker/changes/both/backlog.md", r.backlog(r.story(1, "libs", "LA-01.1")))
        self.assertIn("'lib-a' is also built in lib-repo, and a `code` change builds only here: `set both kind design`", self.no(d, "phase", "both", "sprint", "--agreed", "yes"))
        self.assertIn("Implementations in app-repo, lib-repo are built there", self.no(d, "new", "x", "--kind", "build"))

    def test_a_design_change_removes_what_another_project_built(self) -> None:
        d = self.project(reported)
        gone = "- **Reason**: nobody uses it\n- **Migration**: none\n\n"
        blocks = (("app-b/index.md", "Component", "Component: app-b"), ("app-b/work.md", "Overview", "Purpose"), ("app-b/work.md", "Requirements", "Requirement: [AB-01] Works"),
                  ("implementations.md", "Implementations", "Implementation: app"))
        text = "".join(f"## Page: {page}\n\n## {part}\n\n### {key}\nChange: removed\n\n{gone}" for page, part, key in blocks)
        topics = "".join(f"- {x}: N/A: a part goes away\n" for x in ("Structure", "Data", "Interfaces", "Flows and errors", "Cross-cutting", "Technology and deployment")) + "\n"
        d.run("new", CID, "--kind", "design")
        design(d, {3: FULL[3].replace("| Kept |", "| Kept: no requirement, because a part goes away |"),
                   7: "### Migration and rollout\nNone: nobody uses it.\n\n### Contracts\nnone\n", 8: topics + text})
        d.run("phase", CID, "accredit")
        reviews(d)
        r.decide(d, CID, "design")
        r.finish(d, CID)
        self.assertEqual(list(self.states(d)), ["lib-a", "lib-b", "lib-c"])
        self.assertFalse((d.tmp / "docs/design/app-b").exists())
        d.run("audit", "--allow-unsigned")

    def test_init_needs_both_names_and_a_project_without_a_design(self) -> None:
        p = Project()
        self.addCleanup(p.cleanup)
        self.assertIn("go together", self.no(p, "init", "--project", "lib-repo"))
        self.assertIn("kebab-case", self.no(p, "init", "--project", "here", "--design-project", "x"))
        self.assertIn("two names", self.no(p, "init", "--project", "x", "--design-project", "x"))
        self.assertFalse((p.tmp / "specmaker").exists())
        d = self.project(r.designed)
        self.assertIn("holds a design of its own", self.no(d, "init", "--project", "x", "--design-project", "y"))
        p.write("docs/design/notes.md", "ours\n")               # its docs/ stays its own
        p.run("init", "--project", "lib-repo", "--design-project", "system-design", "--design-repository", r.url("system-design"))
        self.assertEqual(sorted(f.name for f in p.tmp.glob("*") if f.name != ".git"), ["docs", "specmaker"])
        self.assertEqual(p.run("next").stdout.count("design --from"), 1)
        self.assertIn("doesn't change", self.no(p, "init", "--project", "other", "--design-project", "system-design"))
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- This project: lib-repo\n", ""))
        self.assertIn("and not this one", self.no(p, "next"))

    def test_a_project_that_the_design_doesnt_name_gets_nothing(self) -> None:
        d, p = self.project(r.designed), Project()
        self.addCleanup(p.cleanup)
        p.run("init", "--project", "other-repo", "--design-project", "system-design", "--design-repository", r.url("system-design"))
        commit(p)
        self.assertIn("names the project 'other-repo': a change there adds it", self.no(p, "design", "--from", str(d.tmp)))
        self.assertFalse((p.tmp / "specmaker/design").exists())

    def test_another_repository_cant_take_its_place(self) -> None:
        other = Project()
        self.addCleanup(other.cleanup)
        r.designed(other)
        other.sh("git commit -q --allow-empty -m more")
        p = self.project(lib, self.project(r.designed))
        self.assertIn("is another repository than the one", self.no(p, "design", "--from", str(other.tmp)))


class Current(Repositories):
    """L12: without a checkout of the design, or with an old copy, no sprint starts, and CI fails."""

    def test_no_sprint_starts_without_a_checkout_or_with_an_old_copy(self) -> None:
        d = self.project(r.designed)
        p = self.project(lib, d)
        r.start_build(p, "build-libs", "libs", "py")
        p.variables = {}
        self.assertIn("set SPECMAKER_DESIGN to its folder", self.no(p, "sprint-start", "build-libs", "1"))
        self.assertIn("set SPECMAKER_DESIGN", self.no(p, "audit", "--allow-unsigned", "--base", "main"))
        self.assertIn("set SPECMAKER_DESIGN", p.run("audit", "--allow-unsigned").stdout)        # alone, it only says so
        r.at(p, d)
        self.second_design(d)
        for args in (("sprint-start", "build-libs", "1"), ("audit", "--allow-unsigned", "--base", "main")):
            out = self.no(p, *args)
            self.assertIn(f"the design moved on since the copy was made (main of 'system-design', {d.sh('git log -1 --format=%cs').strip()}): {OLD}", out)
        self.assertIn(OLD, self.no(p, "audit", "--allow-unsigned", "--with", str(d.tmp)))
        self.assertIn(OLD, p.run("doctor", ok=None).stdout)
        r.take(p, d)
        self.no(p, "sprint-start", "build-libs", "1")                                           # the plan is for r1
        self.assertIn("the row of 'lib-a' isn't its latest signed design", p.run("next", "build-libs", "--brief").stdout)

    def test_a_sprint_says_which_state_of_the_design_it_saw(self) -> None:
        d = self.project(r.designed)
        p = self.project(lib, d)
        r.start_build(p, "build-libs", "libs", "py")
        out = p.run("sprint-start", "build-libs", "1").stdout
        self.assertIn(f"the design: system-design, commit {d.sh('git rev-parse --short=12 main').strip()} of ", out)

    def test_what_another_project_reports_is_no_change_of_the_design(self) -> None:
        d = self.project(reported)
        p = self.project(lib_built, d)
        p.run("audit", "--allow-unsigned", "--with", str(d.tmp))
        self.assertNotIn("moved on", p.run("next").stdout)

    def test_a_component_waits_for_what_it_needs_in_another_project(self) -> None:
        d = self.project(r.designed)
        a = Project()
        self.addCleanup(a.cleanup)
        r.linked(a, "app-repo", d)
        r.start_build(a, "build-app", "js", "app")
        self.assertIn("lib-b", self.no(a, "sprint-start", "build-app", "1"))
        r.report(d, ready(lib_built))
        r.take(a, d)
        a.run("sprint-start", "build-app", "1")


class Reports(Repositories):
    def test_three_repositories_end_as_one_does(self) -> None:
        """L1."""
        one, d = self.project(one_repository), self.project(reported)
        r.report(d, self.project(app_built))
        self.assertEqual(self.states(d), self.states(one))
        self.assertEqual({x["complete"] for x in self.states(d).values()}, {True})
        for f in sorted((one.tmp / "docs/design").rglob("*.*")):
            name = f.relative_to(one.tmp)
            if name.as_posix().startswith("docs/design/decisions"):
                continue
            theirs, ours = (re.sub(r"(Project: |\| )(?:lib|app)-repo\b", r"\1here", x).replace(x.split("\n")[0], "") for x in ((d.tmp / name).read_text(), f.read_text()))
            self.assertEqual(theirs, ours, name)

    def test_a_component_in_two_projects_is_complete_when_both_are(self) -> None:
        """L8."""
        d = self.project(reported)
        self.assertEqual(self.states(d)["lib-c"], {"revision": 1, "built": 0, "complete": False})
        self.assertIn("isn't built in js", d.run("design", "--map").stdout)
        r.report(d, self.project(app_built))
        self.assertEqual(self.states(d)["lib-c"], {"revision": 1, "built": 1, "complete": True})

    def test_work_on_an_old_revision_is_no_completion(self) -> None:
        """L11."""
        d, p = self.project(r.designed), self.project(lib_built)
        self.second_design(d)
        out = self.no(d, "complete", "--from", str(p.tmp))
        self.assertIn("lib-repo has built r1 in 'libs', and r2 is signed, with work left there from better-a: build that there first", out)
        self.assertFalse((d.tmp / "specmaker/completions").exists())
        r.at(p, d)
        r.take(p, d)
        self.assertIn("to build here: lib-a r2 in libs", p.run("next").stdout)
        r.build(p, "build-better", "libs", covers="LA-01.1")
        self.assertIn("build-better: lib-a r2 in libs", r.report(d, p))
        self.assertEqual(self.states(d)["lib-a"], {"revision": 2, "built": 2, "complete": True})

    def test_an_unlisted_project_cant_report(self) -> None:
        """L11."""
        d, p = self.project(r.designed), self.project(lib_built)
        f = d.tmp / "docs/design/implementations.md"
        f.write_text(f.read_text().replace("Project: lib-repo", "Project: here"))
        self.assertIn("implementations.md names no implementation in this project", self.no(d, "complete", "--from", str(p.tmp)))
        self.assertIn("names no design project", self.no(d, "complete", "--from", str(self.project(one_repository).tmp)))

    def test_it_is_reported_once_and_only_from_main(self) -> None:
        d, p = self.project(r.designed), self.project(lib)
        r.at(p, d)
        self.assertIn("nothing new to report", d.run("complete", "--from", str(p.tmp)).stdout)
        r.start_build(p, "build-libs", "libs", "py")
        r.sprint(p, "build-libs", "libs", "py")
        p.run("phase", "build-libs", "retro")
        p.write("specmaker/changes/build-libs/retro.md", r.RETRO)
        commit(p)
        p.run("archive", "build-libs")
        commit(p, "archived")
        self.assertIn("nothing new to report", d.run("complete", "--from", str(p.tmp)).stdout)      # a branch doesn't count
        r.to_main(p)
        r.report(d, p)
        self.assertIn("nothing new to report", d.run("complete", "--from", str(p.tmp)).stdout)
        self.assertNotIn("not known to be reported", p.run("next").stdout if r.take(p, d) else "")

    def test_code_that_changed_when_it_was_merged_isnt_reported(self) -> None:
        d, p = self.project(r.designed), self.project(lib_built)
        before = p.sh("git log --format=%H -1 --diff-filter=A -- specmaker/design/copy.json").strip()
        p.sh(f"git checkout -q main && git reset -q --hard {before} && git merge -q --no-ff --no-commit feat")
        p.write(r.CODE["libs"], "x = 'nobody signed this'\n")
        commit(p, "merged by hand")
        out = self.no(d, "complete", "--from", str(p.tmp))
        self.assertIn(f"{r.CODE['libs']}: was changed when it was merged", out)
        self.assertIn("nothing was recorded", out)

    def test_code_in_another_project_proves_that_nothing_is_affected(self) -> None:
        d, p = self.project(reported), self.project(lib_built)
        self.assertIn("lib-repo: UNKNOWN, no checkout of it is known here", d.run("design", "--projects").stdout)

        def begin(cid: str) -> str:
            try:
                self.second_design(d, "not affected", cid)
            except AssertionError as e:
                return str(e)
            return ""
        self.assertIn("the code of the project 'lib-repo' can't be read: no checkout of it is known here. So that is unknown, and no guess", begin("one"))
        d.sh("git checkout -q . && git clean -qfd")
        d.variables = {"SPECMAKER_PROJECTS": f"lib-repo={p.tmp}"}
        self.assertIn(f"lib-repo: {p.tmp} (main, ", d.run("design", "--projects").stdout)
        self.assertIn("name the place in the code that shows it, as code:lib-repo:<path>:<line>", begin("two"))
        d.sh("git checkout -q . && git clean -qfd")
        d.evidence = "code:lib-repo:src/libs/a.py:1"
        self.assertEqual(begin("three"), "")
        self.assertEqual(self.states(d)["lib-b"]["complete"], True)
        self.assertIn("lib-b in libs: code:lib-repo:src/libs/a.py:1 shows it", d.run("audit", "--allow-unsigned").stdout)


class Signed(Repositories):
    def test_a_signer_who_isnt_on_the_list_of_the_design_cant_report(self) -> None:
        """L11."""
        d, p = Project(), Project()
        self.addCleanup(d.cleanup)
        self.addCleanup(p.cleanup)
        r.designed(d, signed=True)
        r.linked(p, "lib-repo", d, signed="sam")
        r.build(p, "build-libs", "libs", "py")
        p.run("audit", "--with", str(d.tmp))
        self.assertIn("its signature doesn't verify", self.no(d, "complete", "--from", str(p.tmp)))
        listed = d.tmp / ".git/keys/allowed"
        alone = listed.read_text()
        listed.write_text(alone + (p.tmp / ".git/keys/allowed").read_text().splitlines()[0] + "\n")
        self.assertIn("signed by Sam", r.report(d, p))
        d.run("audit", "--with", str(p.tmp))
        listed.write_text(alone)
        self.assertIn("its signature doesn't verify", self.no(d, "audit"))


class Carried(Repositories):
    """The signed contract counts, and the code has a copy of it, or something that is made from it (design 4.9)."""

    def begin(self, line: str) -> Project:
        d, p = Project(), Project()
        self.addCleanup(d.cleanup)
        self.addCleanup(p.cleanup)
        r.designed(d, libs=line)
        r.linked(p, "lib-repo", d)
        r.start_build(p, "build-libs", "libs", "py")
        p.run("sprint-start", "build-libs", "1")
        return p

    def test_a_copy_must_be_the_same(self) -> None:
        p = self.begin(f"- Contracts: lib-b/api: `{r.API}`\n")
        code = {**{r.CODE[x]: "x = 1\n" for x in ("libs", "py")}, r.TESTS: "# LA-01.1 LB-01.1 LC-01.1\n", r.API: "openapi: 3.0.0\n"}
        plan = (p.change("build-libs") / "backlog.md").read_text().replace("- [ ]", "- [x]")
        r.built(p, cid="build-libs", backlog=plan, code=code)
        out = self.no(p, "ask", "build-libs", "sprint", "1")
        self.assertIn(f"{r.API} isn't the signed contract 'lib-b/api': copy specmaker/design/pages/lib-b/contracts/api.yaml there", out)
        r.built(p, cid="build-libs", backlog=plan, code={**code, r.API: r.SIGNED.replace("\n", "\r\n")})      # line endings don't count
        p.run("ask", "build-libs", "sprint", "1")

    def test_the_verifier_compares_what_is_generated(self) -> None:
        p = self.begin(f"- Contracts: lib-b/api: `{r.API}` (generated)\n")
        code = {**{r.CODE[x]: "x = 1\n" for x in ("libs", "py")}, r.TESTS: "# LA-01.1 LB-01.1 LC-01.1\n", r.API: "made: from it\n"}
        r.built(p, cid="build-libs", backlog=(p.change("build-libs") / "backlog.md").read_text().replace("- [ ]", "- [x]"), code=code)
        told = next((p.change("build-libs") / "reviews/instructions").glob("sprint-*")).read_text()
        self.assertIn(f"The signed contract specmaker/design/pages/lib-b/contracts/api.yaml against {r.API}: must they say the same?", told)
        p.run("ask", "build-libs", "sprint", "1")

    def test_what_the_line_can_hold(self) -> None:
        from ayuna_specmaker.system.places import _carried
        from ayuna_specmaker.util import Report
        rep = Report()
        self.assertEqual(_carried("lib-a/api: `src/a.yaml`, lib-a/events: src/e.py (generated)", "x", "line 1", rep), {"lib-a/api": ("src/a.yaml", True), "lib-a/events": ("src/e.py", False)})
        self.assertEqual(rep.errors, [])
        for said, why in (("src/a.yaml", "can't read 'src/a.yaml' in Contracts"), ("lib-a/api: a.yaml, lib-a/api: b.yaml", "twice"), ("lib-a/api: ../a.yaml", "the file of 'lib-a/api'")):
            _carried(said, "x", "line 1", rep := Report())
            self.assertIn(why, rep.errors[0])

    def test_gates_stand_where_the_code_is(self) -> None:
        d = self.project(r.designed)
        p = self.project(lib, d)
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("\n## Shared Paths\n", "\n### js\n\n- test: `true`\n\n## Shared Paths\n"))
        self.assertIn("has gates of 'js', which is built in the project 'app-repo'", self.no(p, "design", "--lint"))


class Audits(Repositories):
    def test_what_was_reported_stays_as_it_is(self) -> None:
        d = self.project(reported)
        at = "specmaker/completions/lib-repo/build-libs"
        d.run("audit", "--allow-unsigned", "--base", "main~1")
        f = d.tmp / at / "completion.json"
        was = f.read_text()
        f.write_text(was.replace('"lib-a":', '"app-b":', 1))
        commit(d)
        out = self.no(d, "audit", "--allow-unsigned", "--base", "main")
        self.assertIn("its record doesn't say what the statements say", out)
        self.assertIn("what another project reported stays as it is", out)
        d.sh(f"git rm -rq {at} && git commit -qm gone && git checkout -q main && git merge -q feat")
        self.assertIn(f"{at}/approvals/001-sprint.json: was on main, and it was changed or lost", self.no(d, "audit", "--allow-unsigned"))

    def test_a_checkout_shows_whether_the_code_is_still_what_was_signed(self) -> None:
        d, p = self.project(reported), self.project(lib_built)
        alone = d.run("audit", "--allow-unsigned").stdout
        self.assertIn("the code of app-repo, lib-repo: it isn't in this repository", alone)
        self.assertIn("- lib-repo: build-libs, lib-a in libs", alone)
        self.assertIn("- lib-c: signed r1, built not yet, not complete", alone)
        self.assertIn("lib-repo, commit", d.run("audit", "--allow-unsigned", "--with", str(p.tmp)).stdout)
        p.sh("git checkout -q main")
        f = next(p.tmp.glob("specmaker/archive/*/approvals/001-sprint.json"))
        f.write_text(f.read_text().replace("Ravi", "Someone"))
        commit(p)
        self.assertIn("the statements that were reported aren't those that main there has", self.no(d, "audit", "--allow-unsigned", "--with", str(p.tmp)))
        self.assertIn("can't be compared", self.no(d, "audit", "--allow-unsigned", "--with", str(d.tmp / "docs")))

    def test_each_project_passes_alone(self) -> None:
        for p in (self.project(lib_built), self.project(app_built), self.project(reported)):
            self.assertIn("PASS", p.run("audit", "--allow-unsigned").stdout)

    def test_the_first_pull_request_of_a_linked_project_passes(self) -> None:
        d = self.project(r.designed)
        p = self.project(lib, d)
        p.sh("git checkout -q main")
        self.assertIn("PASS", p.run("audit", "--allow-unsigned", "--base", "main~1").stdout)

    def test_without_specmaker_the_design_and_the_code_stay(self) -> None:
        """L13."""
        d, p = self.project(reported), self.project(lib_built)
        code = p.sh("git ls-files -s src tests")
        for x in (d, p):
            shutil.rmtree(x.tmp / "specmaker")
            commit(x)
        self.assertEqual(p.sh("git ls-files -s src tests"), code)
        index = (d.tmp / "docs/design/index.md").read_text()
        self.assertLess(index.index("lib-a/index.md"), index.index("lib-b/index.md"))           # the order to build them
        self.assertTrue((d.tmp / "docs/design/lib-b/contracts/api.yaml").is_file())


if __name__ == "__main__":
    unittest.main()

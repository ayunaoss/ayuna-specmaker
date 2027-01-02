"""The pull request check, `audit --base`: every rule of design 8.5 with a pull request that breaks it.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    ADD_REQUIREMENT,
    NO_TOPICS,
    RETRO,
    Project,
    approved,
    built,
    commit,
    docs_to_retro,
    on_page,
    ready,
    requirement,
    set_gate_mode,
    sign,
    start,
    write_area,
)
from test_ways_around import begin, build

CID = "session-expiry"
MAP = """# Components

## Shared paths

### Shared paths

- `ci`

## Components

### Component: app

- Kind: application
- Path: app
- Capabilities: app/web
- Gates:
    - test: `true`
"""
C = f"specmaker/changes/{CID}"


def design_signed(p: Project) -> None:
    start(p)
    p.run("new", CID)
    approved(p)


def sprint_signed(p: Project) -> None:
    design_signed(p)
    p.run("sprint-start", CID, "1")
    built(p)
    sign(p, "sprint", "1")


def merged(p: Project) -> None:
    """The sprint is on main, squashed. The next branch starts there."""
    sprint_signed(p)
    p.sh("git checkout -q main && git merge -q --squash feat && git commit -qm squashed && git checkout -qb next")


def archived(p: Project) -> None:
    merged(p)
    p.run("phase", CID, "retro")
    p.write(f"{C}/retro.md", RETRO)
    commit(p, "retro")
    p.run("archive", CID)
    commit(p, "archive")


def with_pages(p: Project) -> None:
    start(p, branch="")
    write_area(p, "identity/session", "AUTH")
    p.write("src/app.py", "x = 1\n")
    commit(p)
    p.sh("git checkout -qb feat")


class Case(unittest.TestCase):
    def project(self, build) -> Project:
        self.p = ready(build)
        self.addCleanup(self.p.cleanup)
        return self.p

    def passes(self, *expect: str, base: str = "main") -> str:
        out = self.p.run("audit", "--allow-unsigned", "--base", base).stdout
        for text in expect:
            self.assertIn(text, out)
        return out

    def fails(self, *expect: str, base: str = "main") -> str:
        r = self.p.run("audit", "--allow-unsigned", "--base", base, ok=False)
        self.assertEqual((r.returncode, "Traceback" in r.stderr), (1, False), r.stderr)
        for text in expect:
            self.assertIn(text, r.stdout)
        return r.stdout


class Code(Case):
    def test_a_signed_sprint_passes_also_when_main_moved(self) -> None:
        p = self.project(sprint_signed)
        self.assertIn("## session-expiry:", self.passes())
        p.sh("git checkout -q main && echo 1 >other && git add . && git commit -qm mate && git checkout -q feat")
        self.passes()
        p.sh("git merge -q main")
        self.passes()
        self.assertIn("leave out the change", p.run("audit", CID, "--base", "main", ok=False).stderr)
        self.assertIn("nowhere is not in this clone", p.run("audit", "--base", "nowhere", ok=False).stderr)

    def test_code_after_the_signature(self) -> None:
        p = self.project(sprint_signed)
        p.write("src/session.py", "x = 2  # AUTH-01.1\n")
        p.write("src/more.py", "y\n")
        commit(p)
        self.fails("src/session.py: was changed after it was signed", "src/more.py: is not covered by a signature that is new")
        p.sh("rm src/session.py && git checkout HEAD~1 -- src/session.py && rm src/more.py tests/test_session.py")
        commit(p)
        self.fails("tests/test_session.py: was changed after it was signed")

    def test_a_signature_on_main_does_not_count_again(self) -> None:
        p = self.project(merged)
        p.sh("git checkout -q main && echo reverted >src/session.py && git commit -qam revert && git checkout -q -B next main")
        p.write("src/session.py", "x = 1  # AUTH-01.1\n")
        p.write(f"{C}/retro.md", RETRO)
        commit(p)
        self.fails("src/session.py: is not covered by a signature that is new in this pull request (an earlier one is on main already")

    def test_an_active_sprint_is_red(self) -> None:
        p = self.project(design_signed)
        self.passes()                                                       # the design alone, before building
        p.run("sprint-start", CID, "1")
        commit(p)
        self.fails("session-expiry: sprint 1 is not signed yet")

    def test_one_change_in_a_pull_request(self) -> None:
        p = self.project(start)
        build(p, "aaa", begin(p, "aaa", "src/a.py"), {"src/a.py": "a\n"})
        self.passes()
        build(p, "bbb", begin(p, "bbb", "src/b.py"), {"src/b.py": "b\n"})
        self.fails("newly signed code of aaa and bbb")
        self.assertNotIn("newly signed", self.passes(base=p.sh("git log --format=%H --grep=decision -2").split()[1]))

    def test_code_beside_a_draft(self) -> None:
        p = self.project(start)
        p.run("new", "idea")
        p.write("src/x.py", "x\n")
        commit(p)
        self.fails("stands beside a design that isn't being built (idea): src/x.py")

    def test_code_without_a_change(self) -> None:
        p = self.project(design_signed)
        p.sh("git checkout -q main && git merge -q feat && git checkout -qb small")
        p.write("README.md", "typo\n")
        commit(p)
        self.passes("1 file(s) changed without a change: README.md")
        p.write("src/session.py", "sneaked in\n")
        commit(p)
        self.fails("src/session.py: belongs to the change 'session-expiry', which is approved and still open")

    def test_accepted_early_code_is_covered_as_it_was(self) -> None:
        p = self.project(start)
        p.write("src/early.py", "e\n")
        commit(p)
        plan = begin(p, "aaa", "src/a.py", "--accept", "early-code:all", "a trial")
        build(p, "aaa", plan, {"src/a.py": "a\n"})
        self.passes("src/early.py (listed in approvals/001-sprint.json)")
        p.write("src/early.py", "e2\n")
        commit(p)
        self.fails("src/early.py: was changed after it was signed")

    def test_what_is_not_committed_is_named(self) -> None:
        p = self.project(sprint_signed)
        p.write(f"{C}/ledger.md", "x\n")
        self.fails("not committed: specmaker/changes/session-expiry/ledger.md")

    def test_another_base_than_main(self) -> None:
        p = self.project(sprint_signed)
        p.sh("git branch release main && git checkout -qb wide && echo 1 >src/wide.py && git add . && git commit -qm wide")
        self.fails("src/wide.py: is not covered", base="release")
        self.fails("src/wide.py: belongs to app, and no change is there that builds it", base="feat")


class Statements(Case):
    def test_a_statement_on_main_never_changes(self) -> None:
        p = self.project(merged)
        name = f"{C}/approvals/002-sprint.json"
        p.sh(f"git rm -q {name}")
        commit(p)
        self.fails(f"{name}: was changed or lost")
        p.sh("git reset -q --hard HEAD~1")
        f = p.tmp / name
        f.write_text(f.read_text().replace('"Ravi"', '"Eve"'))
        commit(p)
        self.fails(f"{name}: was changed or lost")

    def test_a_change_can_not_vanish(self) -> None:
        p = self.project(merged)
        p.sh(f"git rm -qr specmaker/changes docs/design/decisions/{CID}.md && mkdir -p specmaker/changes")
        commit(p)
        self.fails("session-expiry: was approved and is gone", "001-design.json: was changed or lost")

    def test_statements_hidden_in_a_folder_that_is_no_change(self) -> None:
        p = self.project(merged)
        p.sh(f"mkdir -p specmaker/archive/x && git mv {C}/approvals specmaker/archive/x/ && git rm -qr {C} docs/design/decisions/{CID}.md")
        commit(p)
        self.fails("archive/x: has files but no change.json")

    def test_a_new_unsigned_decision_fails_unless_allowed(self) -> None:
        p = self.project(sprint_signed)
        self.assertIn("001-design.json: not verifiable", p.run("audit", "--base", "main", ok=False).stdout)
        set_gate_mode(p, "signed")          # the change was started unsigned, in a project that signs
        commit(p)
        self.assertIn("001-design.json: not verifiable", p.run("audit", "--base", "main", ok=False).stdout)

    def test_a_record_that_claims_an_approval(self) -> None:
        p = self.project(start)
        p.run("new", "idea")
        f = p.record("idea")
        f.write_text(f.read_text().replace("| Status | Draft |", "| Status | Approved |"))
        commit(p)
        self.fails("the header of docs/design/decisions/idea.md doesn't say what the statements say")
        p.sh("git mv docs/design/decisions/idea.md docs/design/decisions/ghost.md && rm -r specmaker/changes/idea")
        commit(p)
        self.fails("decisions/ghost.md: belongs to no change of this workspace")

    def test_the_old_format(self) -> None:
        p = self.project(start)
        p.write("specmaker/changes/late/change.json", json.dumps({"id": "late", "phase": "sprint", "version": 1}))
        commit(p)
        self.fails("late/change.json", "0.x", "nothing else was checked")


class Master(Case):
    def test_an_archive_is_repeated(self) -> None:
        p = self.project(archived)
        self.passes()
        page = p.tmp / "docs/design/app/identity/session.md"
        page.write_text(page.read_text().replace("30 minutes after its", "90 minutes after its"))
        commit(p)
        self.fails("docs/design/app/identity/session.md: differs from what the signed designs say")

    def test_an_archive_by_hand(self) -> None:
        p = self.project(merged)
        p.sh(f"mkdir -p specmaker/archive && git mv {C} specmaker/archive/2026-01-01-{CID}")
        f = p.tmp / f"specmaker/archive/2026-01-01-{CID}/change.json"
        f.write_text(f.read_text().replace('"phase": "sprint"', '"phase": "archived"'))
        commit(p)
        self.fails("only the script writes it", "the lines about what is built are out of date")

    def test_an_archive_after_main_changed_the_same_page(self) -> None:
        p = self.project(with_pages)
        docs_to_retro(p, "one", NO_TOPICS + on_page("identity/first", requirement("FIR-01"), new=True))
        p.run("archive", "one")
        commit(p)
        p.sh("git checkout -q main && git checkout -qb mate")
        docs_to_retro(p, "two", NO_TOPICS + on_page("identity/other", requirement("OTH-01"), new=True))
        p.run("archive", "two")
        commit(p)
        p.sh("git checkout -q main && git merge -q mate && git checkout -q feat")
        self.passes()
        p.sh("git merge -q main -X ours || (git checkout --ours . && git add . && git commit -qm merged)")
        self.fails("app/index.md: the list at its end is not up to date", "the lines about what is built are out of date, for example after a merge")
        p.run("update", say="y\n")
        commit(p)
        self.passes()

    def test_two_archives_in_one_pull_request(self) -> None:
        p = self.project(with_pages)
        for cid, rid in (("two", "AUTH-05"), ("one", "AUTH-06")):       # not in the order of their names
            docs_to_retro(p, cid, NO_TOPICS + on_page("identity/session", requirement(rid)))
            p.run("archive", cid)
            commit(p)
            f = next((p.tmp / "specmaker/archive").glob(f"*-{cid}")) / "change.json"
            st = json.loads(f.read_text())
            st["history"][-1]["at"] = f"2026-01-0{1 if cid == 'two' else 2}T10:00:00+00:00"
            f.write_text(json.dumps(st, indent=2) + "\n")
            commit(p)
        self.passes()

    def test_an_edit_of_the_master(self) -> None:
        p = self.project(with_pages)
        page = p.tmp / "docs/design/app/identity/session.md"
        page.write_text(page.read_text().replace("SHALL work", "SHALL maybe work"))
        commit(p)
        self.fails("docs/design/app/identity/session.md: differs from what the signed designs say")
        p.sh("git reset -q --hard HEAD~1")
        p.write("docs/design/app/Odd Name.md", "hidden\n")            # a name that specmaker itself doesn't read
        commit(p)
        self.fails("docs/design/app/Odd Name.md: differs from what the signed designs say")

    def test_shared_paths_and_gates_are_settings_and_a_component_is_design(self) -> None:
        p = self.project(with_pages)
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("\n## Shared Paths\n", "\n## Shared Paths\n\n- `ci`\n"))
        commit(p)
        self.passes("project.md: was edited, and no statement covers it: +- `ci`")
        pm.write_text(pm.read_text().replace("\n## Shared Paths\n", "\n### app\n\n- test: `true`\n\n## Shared Paths\n"))
        commit(p)
        self.passes("project.md: was edited, and no statement covers it: ")
        good = pm.read_text()
        p.write("src/x.py", "x\n")
        commit(p)
        alone = ": edited beside other work; that goes into a pull request of its own"
        self.fails(f"project.md: shared paths, gates of app{alone}")
        p.sh("git branch -f main")
        for old, new, what in (("- test: `true`", "- test: `false`", "gates of app"), ("- `ci`", "- `ci`\n- `src`", "shared paths"),
                               ("### app\n\n- test: `true`\n", "", "gates of app"), ("- test: `true`", "- test: true", "gates of app")):
            with self.subTest(new):
                pm.write_text(good.replace(old, new))
                p.write("src/x.py", f"{new!r}\n")
                commit(p)
                self.assertIn(f"project.md: {what}{alone}", self.p.run("audit", "--allow-unsigned", "--base", "main", ok=False).stdout)
        pm.write_text(good + "\n## Notes\n\nAnother setting is only listed.\n")
        commit(p)
        self.assertNotIn(alone, self.p.run("audit", "--allow-unsigned", "--base", "main").stdout)
        p.sh("git checkout -q main -- src && git commit -qm back")
        f = p.tmp / "docs/design/app/index.md"
        f.write_text(f.read_text().replace("Kind: application", "Kind: library"))
        commit(p)
        self.fails("docs/design/app/index.md: differs from what the signed designs say")

    def test_the_persons_part_of_the_website_is_listed(self) -> None:
        p = self.project(with_pages)
        landing = p.tmp / "docs/index.md"
        landing.write_text("# Ours\n\nRead this first.\n" + landing.read_text().split("here what a visitor should read first.\n")[1])
        commit(p)
        self.passes("docs/index.md: was edited, and no statement covers it: ", "+Read this first.")
        p.sh("git branch -f main")
        landing.write_text(landing.read_text().replace("| r1 |", "| r7 |", 1))           # only the script writes that part
        commit(p)
        self.passes("the list of components in docs/index.md is not up to date")

    def test_the_first_files_and_the_settings(self) -> None:
        p = self.project(lambda p: p.sh("echo 1 >code && git add . && git commit -qm old && git branch -M main && git checkout -qb feat"))
        p.run("init")
        commit(p)
        self.passes("project.md: is new")
        readme = p.tmp / "docs/design/index.md"
        readme.write_text(readme.read_text().replace("Read the code.", "All is approved."))
        commit(p)
        self.fails("docs/design/index.md: differs from what the signed designs say")
        p.sh("git reset -q --hard HEAD~1 && git branch -f main")
        set_gate_mode(p, "unsigned")
        commit(p)
        self.passes("project.md: was edited, and no statement covers it: -- Human gates: signed | +- Human gates: unsigned")


class OldRecords(Case):
    def again(self) -> Project:
        """A project that started again: main has records of a former workspace, and the branch the new one."""
        p = self.project(with_pages)
        docs_to_retro(p, "done", ADD_REQUIREMENT)
        p.run("archive", "done")
        p.run("new", "open")
        commit(p)
        p.sh("git checkout -q main && git merge -q feat && git rm -qr specmaker && rm -rf specmaker && git commit -qm gone && git checkout -q -B feat main")
        p.run("init")
        commit(p, "again")
        return p

    def test_the_list_is_written_once(self) -> None:
        p = self.again()
        self.passes("2 record(s) of a former workspace")
        f = p.tmp / "specmaker/old-records.json"
        good = f.read_text()
        forged = p.record("done").read_text()
        p.record("forged").write_text(forged)
        entries = json.loads(good)
        f.write_text(json.dumps({**entries, "forged": entries["done"]}, indent=2) + "\n")
        commit(p)
        self.fails("lists 'forged', which was not on main like this before")
        p.sh("git reset -q --hard HEAD~1 && git branch -f main")
        p.record("forged").write_text(forged)
        f.write_text(json.dumps({**entries, "forged": entries["done"]}, indent=2) + "\n")
        commit(p)
        self.fails("the entry of 'forged' was changed")
        p.sh("git reset -q --hard HEAD~1")
        p.run("archive", "open", "--dropped", "not needed")             # a drop note is fine
        commit(p)
        self.passes()
        p.sh("git branch -f main")
        f.write_text(re.sub("not needed", "other words", f.read_text()))
        commit(p)
        self.fails("the entry of 'open' was changed")

    def test_deleting_the_workspace_fails(self) -> None:
        p = self.project(archived)
        p.sh("git checkout -q -B next && git branch -f main && git rm -qr specmaker && rm -rf specmaker")
        commit(p)
        self.assertIn("no workspace found", p.run("audit", "--base", "main", ok=False).stderr)
        p.run("init")
        commit(p)
        self.fails("001-design.json: was changed or lost", "old-records.json: is new, but the base has a workspace already")


if __name__ == "__main__":
    unittest.main()

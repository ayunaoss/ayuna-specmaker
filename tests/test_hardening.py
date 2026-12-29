"""Hardening: gate evidence, git edge cases, and state that was edited by hand.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import re
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    BACKLOG,
    FULL,
    NO_TOPICS,
    Project,
    approved,
    built,
    commit,
    docs_to_retro,
    on_page,
    requirement,
    set_gate_mode,
    set_gates,
    sign,
    start,
    unsigned,
    write_area,
)

from ayuna_specmaker import files, phases
from ayuna_specmaker.approvals.mode import mode_of, project_mode
from ayuna_specmaker.evidence import gates
from ayuna_specmaker.git.states import Repo
from ayuna_specmaker.model import backlog, workspace


class Modes(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project()
        self.p.run("init")
        self.pm = self.p.tmp / "specmaker/project.md"

    def tearDown(self) -> None:
        self.p.cleanup()

    def test_mode_parsing_fails_closed(self) -> None:
        base, ws = self.pm.read_text(), workspace.Workspace(self.p.tmp / "specmaker")
        for line, expected in [("- **Human gates**: unsigned", "unsigned"), ("- Human gates: `unsigned`", "unsigned"),
                               ("- Human gates: **signed**", "signed"), ("- Human gates: maybe", "signed"), ("- Human gates: chat", "signed"),
                               ("- Human gates: terminal", "signed"), ("- Human gates: unsigned maybe", "signed"), ("", "signed")]:
            self.pm.write_text(base.replace("- Human gates: signed", line))
            self.assertEqual(project_mode(ws), expected, line)

    def test_editing_project_md_does_not_loosen_an_existing_change(self) -> None:
        p = self.p
        p.run("new", "x")                                   # started signed
        unsigned(p)
        self.assertEqual(json.loads(p.run("status", "x", "--json").stdout)["mode"], "signed")
        self.assertIn("ask x mode unsigned", p.run("set", "x", "mode", "unsigned", ok=False).stderr)    # a decision of a person


class GitRobustness(unittest.TestCase):
    def tearDown(self) -> None:
        self.p.cleanup()

    def drive_to_sprint(self, sub: str = "") -> Path:
        """Workspace at <repo>/<sub>/specmaker; returns the project dir. `self.p` works in it."""
        self.p = p = Project()
        self.top = top = p.tmp
        self.addCleanup(shutil.rmtree, top, True)
        p.tmp = proj = top / sub if sub else top
        proj.mkdir(parents=True, exist_ok=True)
        start(p)
        p.run("new", "session-expiry")
        approved(p, {7: FULL[7].replace("`src/session.py`", "`src/session.py`, `src/café.py`, `tests/test_sessión.py`")},
                 BACKLOG.replace("files: src/session.py", "files: src/session.py, src/café.py")
                 .replace("files: tests/test_session.py", "files: tests/test_session.py, tests/test_sessión.py"))
        p.write(".gitignore", "results.xml\n__pycache__/\n")
        commit(p)
        p.run("sprint-start", "session-expiry", "1", "--accept", "early-code:all", "the ignore file")
        return proj

    def build_and_evidence(self, **more: str) -> None:
        p = self.p
        p.write("src/__pycache__/session.cpython-313.pyc", "x")
        built(p, backlog=(p.change() / "backlog.md").read_text().replace("- [ ]", "- [x]"),
              code={"src/session.py": "x = 1\n", "src/café.py": "y = 1\n", "tests/test_sessión.py": "# AUTH-01.1 AUTH-01.2\n", **more})
        commit(p, "evidence")                                     # after gates: only the workspace, so it changes nothing

    def test_unicode_paths_pycache_and_specmaker_commit(self) -> None:
        self.drive_to_sprint()
        self.build_and_evidence()
        self.assertIn("2 proven by a test", self.p.run("trace", "session-expiry").stdout)
        sign(self.p, "sprint", "1")
        said = json.loads((self.p.change() / "approvals/002-sprint.json").read_text())
        self.assertEqual(sorted(said["code"]), ["src/café.py", "src/session.py", "tests/test_sessión.py"])
        self.p.run("audit", "--allow-unsigned")

    def test_monorepo_subdirectory(self) -> None:
        proj = self.drive_to_sprint("apps/web")
        (self.top / "apps/other").mkdir()
        (self.top / "apps/other/x.py").write_text("x = 1\n")       # another project of the monorepo isn't this one's business
        self.build_and_evidence()
        sign(self.p, "sprint", "1")
        self.assertEqual(json.loads((proj / "specmaker/changes/session-expiry/approvals/002-sprint.json").read_text())["code"].keys(),
                         {"src/café.py", "src/session.py", "tests/test_sessión.py"})
        self.p.run("audit", "--allow-unsigned")
        self.p.run("phase", "session-expiry", "retro")

    def test_rewind_unicode_quotes_and_monorepo(self) -> None:
        proj = self.drive_to_sprint("apps/web")
        self.p.write("src/café.py", "y = 1\n")
        self.p.write('src/q"uote.py', "z = 1\n")
        self.p.write("src/session.py", "x = 1\n")
        (self.top / "apps/other").mkdir()
        (self.top / "apps/other/x.py").write_text("x = 1\n")
        commit(self.p, "build")
        self.p.write("src/wip.py", "wip\n")                         # untracked work in progress
        out = sign_rewind(self.p, "sprint:1")
        for name in ("café.py", 'q"uote.py', "session.py", "wip.py"):
            self.assertFalse((proj / "src" / name).exists(), name)
        self.assertTrue((self.top / "apps/other/x.py").is_file())
        branch = re.search(r"backup branch: (\S+)", out)[1]
        self.assertEqual(self.p.sh(f"git show '{branch}:apps/web/src/wip.py'"), "wip\n")
        self.assertTrue((proj / "specmaker/changes/session-expiry/change.json").is_file())
        self.p.run("audit", "--allow-unsigned")

    def test_deviation_paths_match_exactly(self) -> None:
        self.drive_to_sprint()
        self.build_and_evidence(**{"a.py": "1\n"})
        sp = self.p.change() / "sprints/sprint-01.md"
        sp.write_text(sp.read_text().replace("## Deviations\n", "## Deviations\n- [x] src/data.py - shared helper\n"))
        self.assertIn("a.py changed but is outside", self.p.run("ask", "session-expiry", "sprint", "1", ok=False).stdout)

    def test_bad_sprint_check_argument(self) -> None:
        self.drive_to_sprint()
        r = self.p.run("check", "session-expiry", "sprint:abc", ok=False)
        self.assertIn("sprint:<number>", r.stderr)
        self.assertNotIn("Traceback", r.stderr)


def sign_rewind(p: Project, to: str, *more: str) -> str:
    p.run("ask", "session-expiry", "rewind", "--to", to, *more)
    return p.run("sign", "session-expiry", "--approve", "--by", "Ravi").stdout


class IntegrityGuards(unittest.TestCase):
    """Checks that must hold even when state files are edited by hand or a step fails part-way."""

    def setUp(self) -> None:
        self.p = Project()
        start(self.p, branch="")

    def tearDown(self) -> None:
        self.p.cleanup()

    def change(self, cid: str):
        return workspace.Workspace(self.p.tmp / "specmaker").change(cid)

    def test_a_project_that_starts_to_sign_keeps_its_unsigned_history(self) -> None:
        p = self.p
        docs_to_retro(p, "x", NO_TOPICS + on_page("docs/one", requirement("ONE-01"), new=True))
        p.run("archive", "x")
        commit(p)
        p.run("new", "y", "--track", "lite")
        set_gate_mode(p, "signed")
        p.run("audit", "--allow-unsigned")                                   # what was unsigned then stays valid
        self.assertEqual(mode_of(self.change("y")), "signed")                # and what is open is signed from now on
        self.assertIn("it reached main before the project switched", p.run("audit").stdout)

    def test_retro_gate_needs_a_readable_plan(self) -> None:
        p = self.p
        p.run("new", "y", "--track", "lite")
        p.edit(lambda st: st.update(phase="sprint"), "y")
        self.assertIn("no readable sprint plan", "\n".join(phases.gate(self.change("y"), "retro").errors))
        p.write("specmaker/changes/y/backlog.md", BACKLOG)
        run = {"status": "active", "run": 1, "started": "x", "stories": ["S1"], "base_sha": "x", "began": {"commit": "x", "on_main": True}}
        p.edit(lambda st: st.update(sprints={"1": {**run, "status": "signed-off"}, "2": run}), "y")
        self.assertIn("sprint 2 is active but no longer in the sprint plan",
                      "\n".join(phases.gate(self.change("y"), "retro").errors))

    def test_a_master_page_with_text_outside_its_groups_is_refused_not_lost(self) -> None:
        p = self.p
        write_area(p, "docs/one", "ONE")
        docs_to_retro(p, "more", NO_TOPICS + on_page("docs/one", requirement("ONE-02")))
        page = p.tmp / "docs/design/areas/docs/one.md"
        page.write_text(page.read_text() + "\n# Appendix: compliance notes\n\nRetention is 30 days.\n")
        before = page.read_text()
        self.assertIn("'Retention is 30 days.' is in no block", p.run("archive", "more", ok=False).stdout)
        self.assertEqual(page.read_text(), before)

    def test_a_repository_without_a_commit_is_named(self) -> None:
        p = Project()
        self.addCleanup(p.cleanup)
        p.run("init")
        unsigned(p)
        p.run("new", "z", "--track", "lite")
        p.write("src/a.py", "x = 1\n")
        self.assertIn("there is no commit yet", p.run("ask", "z", "rewind", "--to", "head", ok=False).stderr)
        self.assertFalse((p.change("z") / "approvals").exists())

    def test_unreadable_gate_record_is_a_gate_error(self) -> None:
        p = self.p
        set_gates(p)
        p.run("new", "g", "--track", "lite")
        p.sh("git add -A && git commit -qm base")
        p.write("specmaker/changes/g/reviews/sprint-01-gates.json", '{"run":')
        errors = "\n".join(gates.check_gates_evidence(self.change("g"), 1, Repo(self.change("g").ws)).errors)
        self.assertIn("no gate run that can be read", errors)

    def test_task_paths_keep_spaces_and_drop_dot_slash(self) -> None:
        b, _ = backlog.parse_backlog(BACKLOG.replace("files: src/session.py",
                                                     "files: `docs/user guide.md`, ./src/session.py"))
        story = b.stories["S1"]
        allowed = files.task_paths(story)
        self.assertIn("docs/user guide.md", allowed)
        self.assertIn("src/session.py", allowed)
        self.assertTrue(files.path_named("docs/user guide.md", allowed))
        self.assertTrue(files.path_named("src/session.py", allowed))

    def test_a_hand_edited_state_is_refused_by_name(self) -> None:
        p = self.p
        p.run("new", "h", "--track", "lite")
        good = p.state("h")
        for change, named in (({"rewinds": [None]}, "rewinds.0"), ({"requests": {"CR-001": None}}, "requests.CR-001"), ({"sprints": {"1": "done"}}, "sprints.1"),
                              ({"sprints": {"01": {}}}, "sprints.01"), ({"extra": 1}, "extra"), ({"appetite": "3"}, "appetite"), ({"mode": "chat"}, "mode")):
            (p.change("h") / "change.json").write_text(json.dumps({**good, **change}))
            r = p.run("status", "h", ok=False)
            self.assertIn(named, r.stderr)
            self.assertNotIn("Traceback", r.stderr)
        (p.change("h") / "change.json").write_text("{not json")
        self.assertIn("is not valid JSON", p.run("status", "h", ok=False).stderr)


if __name__ == "__main__":
    unittest.main()

"""Hardening: gate evidence, git edge cases, and state that was edited by hand.

Run: python3 -m unittest discover -s tests -v   (or: python3 -m unittest tests.<module>)
"""

import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (  # noqa: E402
    SCRIPT, REPORT_PASS, HLD, lld, SPEC, ADR, BACKLOG, SPRINT, VERIFIED, Project, set_gate_mode, chat_gates, set_gates,
    docs_only_to_retro, living_spec,
)
from specmaker_core import approvals, backlog, files, gates, phases, workspace  # noqa: E402


class GateHardening(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project()
        self.p.run("init")
        self.pm = self.p.tmp / "specmaker/project.md"

    def tearDown(self) -> None:
        self.p.cleanup()

    def mode(self) -> str:
        self.p.run("new", "probe")
        m = json.loads(self.p.run("status", "probe", "--json").stdout)["human_gates"]
        shutil.rmtree(self.p.change("probe"))
        return m

    def test_mode_parsing_fails_closed(self) -> None:
        base = self.pm.read_text()
        for line, expected in [("- **Human gates**: chat", "chat"), ("- Human gates: `chat`", "chat"),
                               ("- Human gates: **terminal**", "terminal"), ("- Human gates: maybe", "signed"),
                               ("- Human gates: signed", "signed"), ("", "signed")]:
            self.pm.write_text(base.replace("- Human gates: signed", line))
            self.assertEqual(self.mode(), expected, line)

    def test_editing_project_md_does_not_loosen_existing_change(self) -> None:
        p = self.p
        set_gate_mode(p, "terminal")
        p.run("new", "x")                                   # recorded as terminal
        set_gate_mode(p, "chat")
        self.assertEqual(json.loads(p.run("status", "x", "--json").stdout)["human_gates"], "terminal")
        r = p.run("set", "x", "human_gates", "chat", ok=False)   # loosening is itself a human gate
        self.assertEqual(r.returncode, 3)

    def test_terminal_decision_inside_agent_is_flagged(self) -> None:
        import pty
        p = self.p
        set_gate_mode(p, "terminal")
        p.run("new", "x")
        p.run("cr", "add", "x", "--title", "t", "--by", "someone")
        master, slave = pty.openpty()
        os.write(master, b"Alex Chen\n")
        env = {**os.environ, "CLAUDECODE": "1"}
        r = subprocess.run([sys.executable, str(SCRIPT), "cr", "decide", "x", "CR-001", "--outcome", "reject",
                            "--reason", "r"], cwd=p.tmp, stdin=slave, capture_output=True, text=True, env=env, timeout=30)
        os.close(slave)
        os.close(master)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WARNING", r.stdout)
        self.assertIn("recorded from inside an agent process", p.run("status", "x").stdout)


class GitRobustness(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project()

    def tearDown(self) -> None:
        self.p.cleanup()

    def drive_to_sprint(self, sub: str = "") -> Path:
        """Workspace at <repo>/<sub>/specmaker; returns the project dir."""
        p = self.p
        proj = p.tmp / sub if sub else p.tmp
        proj.mkdir(parents=True, exist_ok=True)

        def run(*args: str, ok: bool = True) -> subprocess.CompletedProcess:
            r = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=proj, capture_output=True, text=True)
            self.assertEqual(r.returncode == 0, ok, f"{args}\n{r.stdout}\n{r.stderr}")
            return r
        self.run_s = run
        run("init")
        pm = proj / "specmaker/project.md"
        pm.write_text(re.sub(r"(?m)^- Human gates: \w+$", "- Human gates: chat", pm.read_text())
                      .replace('- test: `echo "replace with your test command" && exit 1`', "- test: `python3 -c 'pass'`"))
        run("new", "session-expiry")
        c = "specmaker/changes/session-expiry/"
        lld_accents = lld().replace("Content for file boundary: ", "Content for file boundary: src/café.py, tests/test_sessión.py, ")
        for rel, text in ((c + "hld.md", HLD), (c + "lld.md", lld_accents), (c + "specs/identity/session/spec.md", SPEC),
                          (c + "adrs/0001-cookie-last-seen.md", ADR)):
            (proj / rel).parent.mkdir(parents=True, exist_ok=True)
            (proj / rel).write_text(text)
        run("phase", "session-expiry", "propose")
        run("phase", "session-expiry", "accredit")
        for lens in ("consistency", "readiness"):
            (proj / c / f"reviews/accredit-r1-{lens}.md").write_text(REPORT_PASS)
        (proj / c / "accreditation.md").write_text("# A\n")
        run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi")
        run("phase", "session-expiry", "scrum")
        (proj / c / "backlog.md").write_text(BACKLOG.replace("files: src/session.py", "files: src/session.py, src/café.py")
                                         .replace("files: tests/test_session.py", "files: tests/test_session.py, tests/test_sessión.py"))
        run("approve-plan", "session-expiry", "--by", "Ravi")
        run("phase", "session-expiry", "sprint")
        (proj / ".gitignore").write_text("")
        p.sh("git add -A && git commit -qm base")
        run("sprint-start", "session-expiry", "1")
        (proj / c / "sprints/sprint-01.md").write_text(SPRINT)
        return proj

    def build_and_evidence(self, proj: Path) -> None:
        c = proj / "specmaker/changes/session-expiry"
        (proj / "src").mkdir(exist_ok=True)
        (proj / "src/session.py").write_text("x = 1\n")
        (proj / "src/café.py").write_text("y = 1\n")
        (proj / "tests").mkdir(exist_ok=True)
        (proj / "tests/test_sessión.py").write_text("# covers: AUTH-01.1\n# covers: AUTH-01.2\n")
        (proj / "src/__pycache__").mkdir(exist_ok=True)
        (proj / "src/__pycache__/session.cpython-313.pyc").write_bytes(b"\0\1")
        bl = c / "backlog.md"
        bl.write_text(bl.read_text().replace("- [ ] T1.1", "- [x] T1.1").replace("- [ ] T1.2", "- [x] T1.2"))
        self.p.sh("git add -A && git commit -qm build")
        self.run_s("gates", "session-expiry", "1")
        (c / "reviews/sprint-01-verification.md").write_text(VERIFIED)
        self.p.sh("git add -A && git commit -qm 'evidence (specmaker only)'")   # after gates: must not break sign-off

    def test_unicode_paths_pycache_and_specmaker_commit(self) -> None:
        proj = self.drive_to_sprint()
        self.build_and_evidence(proj)
        self.assertIn("2 with tests", self.run_s("trace", "session-expiry").stdout)
        self.run_s("signoff", "session-expiry", "1", "--by", "Ravi")

    def test_monorepo_subdirectory(self) -> None:
        proj = self.drive_to_sprint("apps/web")
        self.build_and_evidence(proj)
        self.run_s("signoff", "session-expiry", "1", "--by", "Ravi")

    def test_rewind_unicode_quotes_and_monorepo(self) -> None:
        proj = self.drive_to_sprint("apps/web")
        (proj / "src").mkdir(exist_ok=True)
        (proj / "src/café.py").write_text("y = 1\n")
        (proj / 'src/q"uote.py').write_text("z = 1\n")
        (proj / "src/session.py").write_text("x = 1\n")
        self.p.sh("git add -A && git commit -qm build")
        (proj / "src/wip.py").write_text("wip\n")              # untracked work in progress
        out = self.run_s("rewind", "session-expiry", "--to", "sprint", "--by", "Ravi").stdout
        for name in ("café.py", 'q"uote.py', "session.py", "wip.py"):
            self.assertFalse((proj / "src" / name).exists(), name)
        self.assertIn(":(exclude)specmaker", out)
        self.assertIn("git stash pop", out)
        self.assertTrue((proj / "specmaker/changes/session-expiry/change.json").is_file())

    def test_deviation_paths_match_exactly(self) -> None:
        proj = self.drive_to_sprint()
        c = proj / "specmaker/changes/session-expiry"
        sp = c / "sprints/sprint-01.md"
        sp.write_text(sp.read_text().replace("## Deviations\n", "## Deviations\n- [x] src/data.py - shared helper\n"))
        (proj / "src").mkdir(exist_ok=True)
        (proj / "a.py").write_text("1\n")
        self.build_and_evidence(proj)
        self.run_s("gates", "session-expiry", "1")
        r = self.run_s("signoff", "session-expiry", "1", "--by", "Ravi", ok=False)
        self.assertIn("a.py changed but is outside", r.stdout)

    def test_bad_sprint_check_argument(self) -> None:
        self.drive_to_sprint()
        r = self.run_s("check", "session-expiry", "sprint:abc", ok=False)
        self.assertIn("sprint:<number>", r.stderr)
        self.assertNotIn("Traceback", r.stderr)


class IntegrityGuards(unittest.TestCase):
    """Checks that must hold even when state files are edited by hand or a step fails part-way."""

    def setUp(self) -> None:
        self.p = Project()
        self.p.run("init")
        chat_gates(self.p)

    def tearDown(self) -> None:
        self.p.cleanup()

    def change(self, cid: str):
        return workspace.Workspace(self.p.tmp / "specmaker").change(cid)

    def test_gate_mode_is_the_change_s_own_with_a_fail_closed_fallback(self) -> None:
        p = self.p
        docs_only_to_retro(p, "x", living_spec("docs/one", "ONE").replace("## Requirements", "## ADDED Requirements"),
                           "docs/one")                                       # accredited in chat mode, unsigned
        self.assertEqual(approvals.check_approvals(self.change("x")).errors, [])
        # a project that adopts signed mode later does not fail what it recorded legitimately before
        set_gate_mode(p, "signed")
        self.assertEqual(approvals.check_approvals(self.change("x")).errors, [])
        p.run("verify")
        p.run("archive", "x")
        p.run("verify")                                                      # archived history too
        arch = next((p.tmp / "specmaker/archive").iterdir()) / "change.json"
        st = json.loads(arch.read_text())
        st.pop("human_gates", None)                                          # history from before the record existed
        arch.write_text(json.dumps(st))
        p.run("verify")
        # a record that is missing or invalid falls back to the project's mode: deleting it is no bypass
        p.run("new", "y", "--track", "lite")
        st = p.state("y")
        st["accreditation"] = {"verdict": "approved", "by": "Alex", "via": "chat", "context": {}}
        for bad in (None, "nonsense"):
            if bad is None:
                st.pop("human_gates", None)
            else:
                st["human_gates"] = bad
            (p.change("y") / "change.json").write_text(json.dumps(st))
            self.assertIn("is not signed", "\n".join(approvals.check_approvals(self.change("y")).errors))
        # and the caller (CI: verify --require-signed) can always demand signatures
        st["human_gates"] = "chat"
        (p.change("y") / "change.json").write_text(json.dumps(st))
        self.assertEqual(approvals.check_approvals(self.change("y")).errors, [])
        self.assertIn("is not signed", "\n".join(approvals.check_approvals(self.change("y"), require_signed=True).errors))

    def test_retro_gate_needs_a_readable_plan(self) -> None:
        p = self.p
        p.run("new", "y", "--track", "lite")
        st = p.state("y")
        st["phase"] = "sprint"
        (p.change("y") / "change.json").write_text(json.dumps(st))
        errors = "\n".join(phases.gate(self.change("y"), "retro").errors)
        self.assertIn("no readable sprint plan", errors)
        p.write("specmaker/changes/y/backlog.md", BACKLOG)
        st = p.state("y")
        st["sprints"] = {"1": {"status": "signed-off"}, "2": {"status": "active"}}
        st["phase"] = "sprint"
        (p.change("y") / "change.json").write_text(json.dumps(st))
        self.assertIn("sprint 2 is active but no longer in the sprint plan",
                      "\n".join(phases.gate(self.change("y"), "retro").errors))

    def test_archive_keeps_an_h1_section_after_the_requirements(self) -> None:
        p = self.p
        living = p.write("specmaker/specs/docs/one/spec.md", living_spec("docs/one", "ONE")
                         + "\n# Appendix: compliance notes\n\nRetention is 30 days.\n")
        docs_only_to_retro(p, "more", "# docs/one\n\n## ADDED Requirements\n\n### Requirement: [ONE-02] More\n"
                           "The system SHALL do more.\n\n#### Scenario: [ONE-02.1] More\n- **WHEN** asked\n"
                           "- **THEN** it does more\n", "docs/one")
        p.run("archive", "more")
        text = living.read_text()
        self.assertIn("[ONE-02] More", text)
        self.assertIn("# Appendix: compliance notes\n\nRetention is 30 days.", text)
        self.assertLess(text.index("[ONE-02]"), text.index("# Appendix"))

    def test_rewind_checks_before_asking(self) -> None:
        p = Project()                                                        # a repository with no commits
        try:
            p.run("init")
            chat_gates(p)
            p.run("new", "z", "--track", "lite")
            p.write("src/a.py", "x = 1\n")
            r = p.run("rewind", "z", "--to", "head", "--by", "Alex", ok=False)
            self.assertIn("needs at least one commit", r.stderr)
            self.assertNotIn("rewinds", p.state("z"))
            self.assertFalse((p.change("z") / "approvals").exists())
        finally:
            p.cleanup()

    def test_unreadable_gate_record_is_a_gate_error(self) -> None:
        p = self.p
        set_gates(p)
        p.run("new", "g", "--track", "lite")
        p.sh("git add -A && git commit -qm base")
        p.write("specmaker/changes/g/reviews/sprint-01-gates.json", '{"run":')
        errors = "\n".join(gates.check_gates_evidence(self.change("g"), 1).errors)
        self.assertIn("unreadable", errors)

    def test_task_paths_keep_spaces_and_drop_dot_slash(self) -> None:
        b, _ = backlog.parse_backlog(BACKLOG.replace("files: src/session.py",
                                                     "files: `docs/user guide.md`, ./src/session.py"))
        story = b.stories["S1"]
        allowed = files.task_paths(story)
        self.assertIn("docs/user guide.md", allowed)
        self.assertIn("src/session.py", allowed)
        self.assertTrue(files.path_allowed("docs/user guide.md", allowed))
        self.assertTrue(files.path_allowed("./src/session.py", allowed))

    def test_hand_edited_history_is_reported_not_crashed_on(self) -> None:
        p = self.p
        p.run("new", "h", "--track", "lite")
        st = p.state("h")
        st["rewinds"] = [None]
        st["superseded_accreditations"] = [None]
        st["requests"] = {"CR-001": None}
        (p.change("h") / "change.json").write_text(json.dumps(st))
        errors = "\n".join(approvals.check_approvals(self.change("h")).errors)
        self.assertIn("'rewinds' must be a list of records", errors)
        self.assertIn("CR-001 is not a request record", errors)
        p.run("status", "h")
        st["sprints"] = {"1": "done"}                                        # a broken sprint record stops cleanly
        (p.change("h") / "change.json").write_text(json.dumps(st))
        self.assertIn("'sprints' must map sprint numbers to records", p.run("status", "h", ok=False).stderr)
        (p.change("h") / "change.json").write_text("{not json")
        self.assertIn("is not valid JSON", p.run("status", "h", ok=False).stderr)


if __name__ == "__main__":
    unittest.main()

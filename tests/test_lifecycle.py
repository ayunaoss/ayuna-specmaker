"""The lifecycle end to end: every phase, artifact lint, and the worked example.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    BACKLOG,
    NO_TOPICS,
    REPO,
    REPORT_PASS,
    SPECMAKER,
    SPRINT,
    VERIFIED,
    Project,
    area_page,
    chat_gates,
    design,
    on_page,
    record,
    requirement,
    reviews,
    set_gates,
    write_area,
)


class EndToEnd(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project()

    def tearDown(self) -> None:
        self.p.cleanup()

    def test_full_lifecycle(self) -> None:
        p = self.p
        p.run("init")
        chat_gates(p)
        set_gates(p)
        p.run("new", "session-expiry", "--title", "Session expiry")
        self.assertEqual(p.state()["phase"], "ideate")

        # cannot skip phases
        p.run("phase", "session-expiry", "accredit", ok=False)
        p.run("phase", "session-expiry", "propose", ok=False)  # sections 1 to 5 are empty
        design(p)
        p.run("check", "session-expiry", "design")
        p.run("phase", "session-expiry", "accredit")

        # verdict needs reviews + record
        p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi", ok=False)
        reviews(p)
        p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi")
        self.assertIn("lock", p.state()["accreditation"])

        # lock detects edits
        rec = p.record()
        original = rec.read_text()
        rec.write_text(original + "\nsneaky edit\n")
        p.run("phase", "session-expiry", "scrum", ok=False)
        rec.write_text(original)
        p.run("phase", "session-expiry", "scrum")

        # backlog
        p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG)
        p.run("check", "session-expiry", "backlog")
        p.run("approve-plan", "session-expiry", "--by", "Ravi")
        p.run("phase", "session-expiry", "sprint")

        # sprint
        p.write("src/app.py", "print('hi')\n")
        p.sh("git add -A && git commit -qm base")
        p.run("sprint-start", "session-expiry", "1")
        self.assertTrue(p.state()["sprints"]["1"]["base_sha"])
        p.write("specmaker/changes/session-expiry/sprints/sprint-01.md", SPRINT)
        p.write("src/session.py", "def idle_ok(m):\n    return m < 30\n")
        p.write("tests/test_session.py",
                "# covers: AUTH-01.1\ndef test_expired():\n    pass\n")
        bl = p.change() / "backlog.md"
        bl.write_text(bl.read_text().replace("- [ ] T1.1", "- [x] T1.1").replace("- [ ] T1.2", "- [x] T1.2"))
        p.sh("git add -A && git commit -qm build")
        p.run("gates", "session-expiry", "1")
        p.write("specmaker/changes/session-expiry/reviews/sprint-01-verification.md", VERIFIED)

        # AUTH-01.2 has no test -> sign-off refused
        r = p.run("signoff", "session-expiry", "1", "--by", "Ravi", ok=False)
        self.assertIn("AUTH-01.2", r.stdout)

        # add the test, but gates are now stale (HEAD moved)
        p.write("tests/test_session.py",
                "# covers: AUTH-01.1\ndef test_expired():\n    pass\n# covers: AUTH-01.2\ndef test_active():\n    pass\n")
        p.sh("git add -A && git commit -qm tests")
        r = p.run("signoff", "session-expiry", "1", "--by", "Ravi", ok=False)
        self.assertIn("re-run gates", r.stdout)
        p.run("gates", "session-expiry", "1")

        # out-of-boundary file -> refused until declared
        p.write("src/unplanned.py", "x = 1\n")
        p.sh("git add -A && git commit -qm unplanned")
        p.run("gates", "session-expiry", "1")
        r = p.run("signoff", "session-expiry", "1", "--by", "Ravi", ok=False)
        self.assertIn("src/unplanned.py", r.stdout)
        sp = p.change() / "sprints" / "sprint-01.md"
        sp.write_text(sp.read_text().replace(
            "## Deviations\n", "## Deviations\n- [x] src/unplanned.py - shared helper needed (L-001)\n"))
        p.run("signoff", "session-expiry", "1", "--by", "Ravi")
        self.assertEqual(p.state()["sprints"]["1"]["status"], "signed-off")

        # trace + export
        t = p.run("trace", "session-expiry").stdout
        self.assertIn("tests/test_session.py", t)
        csv = p.run("export", "session-expiry").stdout
        self.assertIn("S1,Story", csv)

        # retro + archive
        p.run("archive", "session-expiry", ok=False)  # wrong phase
        p.run("phase", "session-expiry", "retro")
        p.run("archive", "session-expiry", ok=False)  # no retro.md
        p.write("specmaker/changes/session-expiry/retro.md", "# Retro\n")
        p.run("archive", "session-expiry", "--dry-run")
        p.run("archive", "session-expiry")
        living = (p.tmp / "docs/design/areas/identity/session.md").read_text()
        self.assertIn("[AUTH-01] Idle expiry", living)
        self.assertIn("## Requirements", living)
        self.assertNotIn("Change:", living)
        self.assertNotIn("AUTH-99", p.run("spec").stdout)
        self.assertIn("| Status | Built |", p.record().read_text())
        self.assertFalse(p.change().exists())
        self.assertEqual(len([d for d in (p.tmp / "specmaker/archive").iterdir() if d.is_dir()]), 1)
        cov = p.run("coverage").stdout
        self.assertIn("2 with tests", cov)

    def test_modify_remove_and_base_drift(self) -> None:
        p = self.p
        p.run("init")
        chat_gates(p)
        page = write_area(p, "identity/session", text=area_page("identity/session", "AUTH") + "\n#### Scenario: [AUTH-01.2] Again\n"
                          "- **WHEN** called again\n- **THEN** it works\n\n" + requirement("AUTH-02", "Legacy remember-me", ""))
        # two changes touching AUTH-01
        for cid in ("tighten-expiry", "other-change"):
            p.run("new", cid, "--track", "lite")
        renamed = requirement("AUTH-01", "Works (renamed)", "modified")
        removed = ("### Requirement: [AUTH-02] Legacy remember-me\nChange: removed\n\n**Reason**: security policy.\n"
                   "**Migration**: users sign in again.\n")
        other = NO_TOPICS + on_page("identity/session", renamed.replace("idle sessions", "old sessions"))
        record(p, "tighten-expiry", {8: NO_TOPICS + on_page("identity/session", renamed, removed)})
        record(p, "other-change", {8: other})
        r = p.run("check", "tighten-expiry", "record")
        self.assertIn("other-change", r.stdout)  # overlap warning
        self.assertIn("loses scenario(s) AUTH-01.2", r.stdout)

        # an ID that exists can't be added, one that doesn't can't be modified, and a removal says why
        record(p, "other-change", {8: other.replace("modified", "added")})
        self.assertIn("is in areas/identity/session.md already", p.run("check", "other-change", "record", ok=False).stdout)
        record(p, "other-change", {8: other.replace("AUTH-01", "AUTH-07")})
        self.assertIn("so it can't be modified", p.run("check", "other-change", "record", ok=False).stdout)
        record(p, "other-change", {8: NO_TOPICS + on_page("identity/session", removed.replace("users sign in again.", ""))})
        self.assertIn("needs the line 'Migration: ...'", p.run("check", "other-change", "record", ok=False).stdout)
        record(p, "other-change", {8: other})

        def to_retro(cid: str) -> None:
            p.run("set", cid, "docs_only", "true")
            p.run("phase", cid, "accredit")
            p.write(f"specmaker/changes/{cid}/reviews/accredit-r1-readiness.md", REPORT_PASS)
            p.write(f"specmaker/changes/{cid}/accreditation.md", "# A\n")
            p.run("accredit", cid, "--verdict", "approved", "--by", "Ravi")
            p.run("phase", cid, "retro")
            p.write(f"specmaker/changes/{cid}/retro.md", "# R\n")

        to_retro("tighten-expiry")
        to_retro("other-change")
        p.run("set", "other-change", "depends_on", "tighten-expiry")
        p.run("archive", "other-change", ok=False)  # dependency still open
        p.run("archive", "tighten-expiry")
        spec = page.read_text()
        self.assertIn("(renamed)", spec)
        self.assertNotIn("AUTH-02", spec)
        self.assertNotIn("AUTH-01.2", spec)  # MODIFIED replaced the whole block
        # other-change was accredited against the old AUTH-01 -> base drift
        r = p.run("archive", "other-change", ok=False)
        self.assertIn("base drift", r.stdout)

    def test_amend_and_ledger(self) -> None:
        p = self.p
        p.run("init")
        chat_gates(p)
        p.run("new", "session-expiry")
        design(p)
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        p.run("accredit", "session-expiry", "--verdict", "conditional", "--by", "Ravi", ok=False)  # no condition
        p.run("accredit", "session-expiry", "--verdict", "conditional", "--by", "Ravi", "--condition", "add audit log")
        p.run("ledger", "session-expiry", "--kind", "declined", "--ref", "accredit-r1-critic#G2", "Redis is out of scope")
        p.run("ledger", "session-expiry", "second", "entry")
        ledger = (p.change() / "ledger.md").read_text()
        self.assertIn("L-001", ledger)
        self.assertIn("L-002", ledger)
        self.assertIn("DECLINED", ledger)
        p.run("amend", "session-expiry", "--reason", "scope change")
        st = p.state()
        self.assertEqual(st["phase"], "propose")
        self.assertIsNone(st["accreditation"])
        self.assertEqual(len(st["superseded_accreditations"]), 1)
        status = json.loads(p.run("status", "session-expiry", "--json").stdout)
        self.assertIn("propose", status["next"].lower())


class Lint(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project(git=False)
        self.p.run("init")
        chat_gates(self.p)
        self.p.run("new", "x", "--track", "lite")

    def tearDown(self) -> None:
        self.p.cleanup()

    def record_errors(self, *requirements: str, new: bool = True) -> str:
        record(self.p, "x", {8: NO_TOPICS + on_page("area", *requirements, new=new)})
        return self.p.run("check", "x", "record", ok=False).stdout

    def test_spec_rules(self) -> None:
        out = self.record_errors(requirement("AR-01").replace("[AR-01] ", ""))
        self.assertIn("needs an ID", out)
        out = self.record_errors("### Requirement: [AR-01] Thing\nChange: added\n\nThe system does x.\n\n"
                                 "#### Scenario: [AR-01.1] s\n- **THEN** y\n")
        self.assertIn("SHALL or MUST", out)
        self.assertIn("WHEN", out)
        out = self.record_errors(requirement("AR-01").replace("[AR-01.1]", "[AR-02.1]"), new=False)
        self.assertIn("Purpose", out)
        self.assertIn("is under requirement", out)

    def test_backlog_rules(self) -> None:
        p = self.p
        record(p, "x", {8: NO_TOPICS + on_page("area", requirement("AR-01")
                                               + "\n#### Scenario: [AR-01.2] t\n- **WHEN** a\n- **THEN** c\n", new=True)})
        p.write("specmaker/changes/x/backlog.md", textwrap.dedent("""\
            # Backlog
            #### S1 - story one
            - **Covers**: AR-01.1, AR-09.9
            - **Points**: 4
            - **Depends**: S2
            - [ ] T1.1 do it - files: a.py
            #### S2 - story two
            - **Covers**: AR-01.1
            - **Points**: 2
            - **Depends**: S1
            - [ ] T3.1 wrong number - files: b.py
            ## Sprint Plan
            | Sprint | Goal | Stories |
            |---|---|---|
            | 1 | g | S1 |
            | 3 | h | S2 |
            """))
        out = p.run("check", "x", "backlog", ok=False).stdout
        for needle in ("AR-09.9", "points '4'", "AR-01.2", "cycle", "T3.1", "without gaps"):
            self.assertIn(needle, out, needle)


class Example(unittest.TestCase):
    """The worked example in examples/acme-notes must stay valid; the docs point at it."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="specmaker-example-"))
        shutil.copytree(REPO / "examples" / "acme-notes", self.tmp / "acme-notes")
        self.dir = self.tmp / "acme-notes"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_s(self, *args: str) -> subprocess.CompletedProcess:
        r = subprocess.run([SPECMAKER, *args], cwd=self.dir, capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, f"{args}: {r.stdout}\n{r.stderr}")
        return r

    def test_example_instruction_block_is_current(self) -> None:
        rows = json.loads(subprocess.run([SPECMAKER, "doctor", "--json"], cwd=self.dir,
                                         capture_output=True, text=True, check=False).stdout)
        self.assertIn("AGENTS.md has the current specmaker block",
                      [r["message"] for r in rows if r["area"] == "instructions"])

    def test_example_is_valid_and_archives(self) -> None:
        out = self.run_s("check", "idle-session-timeout").stdout
        self.assertNotIn("FAIL", out)
        self.assertNotIn("LOCK BROKEN", self.run_s("status").stdout)
        trace = self.run_s("trace", "idle-session-timeout").stdout
        self.assertIn("4 with tests, 0 without", trace)
        tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=self.dir,
                               env={**os.environ, "PYTHONPATH": "src"}, capture_output=True, text=True, check=False)
        self.assertEqual(tests.returncode, 0, tests.stderr)
        self.run_s("archive", "idle-session-timeout")
        spec = (self.dir / "docs/design/areas/identity/session.md").read_text()
        self.assertIn("[SESS-03] Absolute session lifetime", spec)
        self.assertIn("idle for 30 minutes", spec)
        self.assertIn("[SESS-02.2] Sign-out invalidates the token", spec)
        self.assertIn("(idle-session-timeout/D1)", (self.dir / "docs/design/README.md").read_text())
        self.assertIn("master design: PASS", self.run_s("spec", "--lint").stdout)
        self.assertIn("5 with tests", self.run_s("coverage").stdout)


if __name__ == "__main__":
    unittest.main()

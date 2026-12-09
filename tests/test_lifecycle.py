"""The lifecycle end to end: every phase, artifact lint, and the worked example.

Run: python3 -m unittest discover -s tests -v   (or: python3 -m unittest tests.<module>)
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
from support import (  # noqa: E402
    REPO, SCRIPT, REPORT_PASS, SPEC, BACKLOG, SPRINT, Project, chat_gates, set_gates, design, reviews,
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
        p.run("phase", "session-expiry", "propose", ok=False)  # no HLD yet
        design(p)
        p.run("check", "session-expiry", "hld")
        p.run("phase", "session-expiry", "propose")
        p.run("check", "session-expiry", "design")
        p.run("phase", "session-expiry", "accredit")

        # verdict needs reviews + record
        p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi", ok=False)
        reviews(p)
        p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi")
        self.assertIn("lock", p.state()["accreditation"])

        # lock detects edits
        lldp = p.change() / "lld.md"
        original = lldp.read_text()
        lldp.write_text(original + "\nsneaky edit\n")
        p.run("phase", "session-expiry", "scrum", ok=False)
        lldp.write_text(original)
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
        p.write("specmaker/changes/session-expiry/reviews/sprint-01-verification.md", "# v\n\nVerdict: PASS\n")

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
        out = p.run("archive", "session-expiry").stdout
        self.assertIn("verified", out)
        living = (p.tmp / "specmaker/specs/identity/session/spec.md").read_text()
        self.assertIn("[AUTH-01] Idle expiry", living)
        self.assertIn("## Requirements", living)
        self.assertNotIn("ADDED", living)
        self.assertNotIn("AUTH-99", p.run("spec").stdout)
        self.assertTrue((p.tmp / "specmaker/adrs/0001-cookie-last-seen.md").is_file())
        self.assertFalse(p.change().exists())
        self.assertEqual(len([d for d in (p.tmp / "specmaker/archive").iterdir() if d.is_dir()]), 1)
        cov = p.run("coverage").stdout
        self.assertIn("2 with tests", cov)

    def test_modify_remove_and_base_drift(self) -> None:
        p = self.p
        p.run("init")
        chat_gates(p)
        living = SPEC.replace("## ADDED Requirements", "## Requirements").split("<!--")[0]
        living = living.replace("## Purpose\n\nKeeps", "## Purpose\n\nKeeps")
        p.write("specmaker/specs/identity/session/spec.md", living + """
### Requirement: [AUTH-02] Legacy remember-me
The system SHALL keep remember-me sessions for 90 days.

#### Scenario: [AUTH-02.1] Remember me
- **WHEN** the user ticks remember-me
- **THEN** the session lasts 90 days
""")
        # two changes touching AUTH-01
        for cid in ("tighten-expiry", "other-change"):
            p.run("new", cid, "--track", "lite")
            p.write(f"specmaker/changes/{cid}/lld.md",
                    "# LLD\n\n> **TL;DR** x\n\n## Architecture\nx\n## Interfaces\nx\n## Test Strategy\nx\n## File Boundary\nsrc/session.py\n")
        delta = """\
# identity/session

## MODIFIED Requirements

### Requirement: [AUTH-01] Idle expiry (renamed)
The system SHALL end a session 15 minutes after its last authenticated request.

#### Scenario: [AUTH-01.1] Idle session expires
- **WHEN** a request arrives after 16 idle minutes
- **THEN** it is rejected with 401 `session_expired`

## REMOVED Requirements

### Requirement: [AUTH-02] Legacy remember-me
**Reason**: security policy.
**Migration**: users sign in again.
"""
        p.write("specmaker/changes/tighten-expiry/specs/identity/session/spec.md", delta)
        p.write("specmaker/changes/other-change/specs/identity/session/spec.md",
                delta.split("## REMOVED")[0].replace("15 minutes", "20 minutes"))
        r = p.run("check", "tighten-expiry", "specs")
        self.assertIn("other-change", r.stdout)  # overlap warning

        # bad delta: ADDED existing id, MODIFIED unknown id
        bad = "# identity/session\n\n## ADDED Requirements\n\n" + delta.split("## MODIFIED Requirements\n\n")[1].split("## REMOVED")[0]
        p.write("specmaker/changes/other-change/specs/identity/session/spec.md", bad)
        r = p.run("check", "other-change", "specs", ok=False)
        self.assertIn("already exists", r.stdout)
        p.write("specmaker/changes/other-change/specs/identity/session/spec.md",
                delta.split("## REMOVED")[0].replace("15 minutes", "20 minutes"))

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
        spec = (p.tmp / "specmaker/specs/identity/session/spec.md").read_text()
        self.assertIn("15 minutes", spec)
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
        p.run("phase", "session-expiry", "propose")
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

    def spec_errors(self, text: str) -> str:
        self.p.write("specmaker/changes/x/specs/area/spec.md", text)
        r = self.p.run("check", "x", "specs", ok=False)
        return r.stdout

    def test_spec_rules(self) -> None:
        out = self.spec_errors("# area\n\n## Purpose\n\nThis capability does an important thing for users.\n\n"
                               "## ADDED Requirements\n\n### Requirement: No id here\nThe system SHALL x.\n")
        self.assertIn("needs an ID", out)
        out = self.spec_errors("# area\n\n## Purpose\n\nThis capability does an important thing for users.\n\n"
                               "## ADDED Requirements\n\n### Requirement: [AR-01] Thing\nThe system does x.\n\n"
                               "#### Scenario: [AR-01.1] s\n- **THEN** y\n")
        self.assertIn("SHALL or MUST", out)
        self.assertIn("WHEN", out)
        out = self.spec_errors("# area\n\n## ADDED Requirements\n\n### Requirement: [AR-01] Thing\nThe system SHALL x.\n\n"
                               "#### Scenario: [AR-02.1] s\n- **WHEN** a\n- **THEN** b\n")
        self.assertIn("Purpose", out)
        self.assertIn("is under requirement", out)

    def test_backlog_rules(self) -> None:
        p = self.p
        p.write("specmaker/changes/x/specs/area/spec.md",
                "# area\n\n## Purpose\n\nThis capability does an important thing for users.\n\n"
                "## ADDED Requirements\n\n### Requirement: [AR-01] Thing\nThe system SHALL x.\n\n"
                "#### Scenario: [AR-01.1] s\n- **WHEN** a\n- **THEN** b\n\n"
                "#### Scenario: [AR-01.2] t\n- **WHEN** a\n- **THEN** c\n")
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
        r = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.dir, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, f"{args}: {r.stdout}\n{r.stderr}")
        return r

    def test_example_instruction_block_is_current(self) -> None:
        rows = json.loads(subprocess.run([sys.executable, str(SCRIPT), "doctor", "--json"], cwd=self.dir,
                                         capture_output=True, text=True).stdout)
        self.assertIn("AGENTS.md has the current specmaker block",
                      [r["message"] for r in rows if r["area"] == "instructions"])

    def test_example_is_valid_and_archives(self) -> None:
        out = self.run_s("check", "idle-session-timeout").stdout
        self.assertNotIn("FAIL", out)
        self.assertNotIn("LOCK BROKEN", self.run_s("status").stdout)
        trace = self.run_s("trace", "idle-session-timeout").stdout
        self.assertIn("4 with tests, 0 without", trace)
        tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=self.dir,
                               env={**os.environ, "PYTHONPATH": "src"}, capture_output=True, text=True)
        self.assertEqual(tests.returncode, 0, tests.stderr)
        self.run_s("archive", "idle-session-timeout")
        spec = (self.dir / "specmaker/specs/identity/session/spec.md").read_text()
        self.assertIn("[SESS-03] Absolute session lifetime", spec)
        self.assertIn("idle for 30 minutes", spec)
        self.assertIn("[SESS-02.2] Sign-out invalidates the token", spec)
        self.assertEqual(len(list((self.dir / "specmaker/adrs").glob("*.md"))), 2)
        self.assertIn("5 with tests", self.run_s("coverage").stdout)


if __name__ == "__main__":
    unittest.main()

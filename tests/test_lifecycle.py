"""The lifecycle end to end: every phase, artifact lint, and the worked example.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    ADD_REQUIREMENT,
    APP,
    BACKLOG,
    NO_TOPICS,
    REPO,
    RETRO,
    SPECMAKER,
    Project,
    area_page,
    built,
    commit,
    design,
    docs_to_retro,
    on_page,
    record,
    requirement,
    reviews,
    sign,
    start,
    verify_sprint,
    write_area,
)


class EndToEnd(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project()
        start(self.p)

    def tearDown(self) -> None:
        self.p.cleanup()

    def refused(self, *args: str) -> str:
        r = self.p.run(*args, ok=False)
        return r.stdout + r.stderr

    def test_full_lifecycle(self) -> None:
        p = self.p
        p.run("new", "session-expiry", "--title", "Session expiry")
        self.assertEqual(p.state()["phase"], "ideate")

        # cannot skip phases
        p.run("phase", "session-expiry", "accredit", ok=False)
        p.run("phase", "session-expiry", "propose", ok=False)  # sections 1 to 5 are empty
        design(p)
        p.run("check", "session-expiry", "design")
        p.run("phase", "session-expiry", "accredit")

        # the plan needs reviews, and the decision needs reviews of what is decided
        self.assertIn("edited after its last review (round 1)", self.refused("phase", "session-expiry", "scrum"))
        reviews(p)
        p.run("phase", "session-expiry", "scrum")
        p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG)
        p.run("check", "session-expiry", "backlog")
        rec = p.record()
        original = rec.read_text()
        rec.write_text(original + "\nsneaky edit\n")
        self.assertIn("edited after its last review", self.refused("ask", "session-expiry", "design"))
        rec.write_text(original)
        sign(p, "design")
        self.assertIn("lock", p.state()["approval"])
        rec.write_text(original + "\nsneaky edit\n")
        self.refused("phase", "session-expiry", "sprint")
        p.sh("git checkout -q -- docs")
        p.run("phase", "session-expiry", "sprint")
        commit(p)

        # sprint
        p.run("sprint-start", "session-expiry", "1")
        self.assertTrue(p.state()["sprints"]["1"]["base_sha"])
        built(p, code={"src/session.py": "x = 1\n", "tests/test_session.py": "# AUTH-01.1\n"})
        self.assertIn("AUTH-01.2: its test is missing", self.refused("ask", "session-expiry", "sprint", "1"))
        # add the test, but gates and verifier saw other code
        p.write("tests/test_session.py", "# AUTH-01.1 AUTH-01.2\n")
        commit(p, "tests")
        out = self.refused("ask", "session-expiry", "sprint", "1")
        self.assertIn("the code changed since the gates ran", out)
        self.assertIn("run a new verifier round", out)
        # a file outside the boundary is refused until it is declared
        p.write("src/unplanned.py", "x = 1\n")
        commit(p, "unplanned")
        verify_sprint(p)
        self.assertIn("src/unplanned.py", self.refused("ask", "session-expiry", "sprint", "1"))
        sp = p.change() / "sprints" / "sprint-01.md"
        sp.write_text(sp.read_text().replace("## Deviations\n", "## Deviations\n- [x] src/unplanned.py - shared helper needed (L-001)\n"))
        verify_sprint(p)                                                  # `gates` hands over only what the check accepts
        sign(p, "sprint", "1")
        self.assertEqual(p.state()["sprints"]["1"]["status"], "signed-off")

        # trace + export
        t = p.run("trace", "session-expiry").stdout
        self.assertIn("tests/test_session.py", t)
        self.assertIn("2 proven by a test, 0 not", t)
        self.assertIn("S1,Story", p.run("export", "session-expiry").stdout)

        # retro + archive
        p.run("archive", "session-expiry", ok=False)  # wrong phase
        p.run("phase", "session-expiry", "retro")
        p.run("archive", "session-expiry", ok=False)  # no retro.md
        p.write("specmaker/changes/session-expiry/retro.md", RETRO)
        commit(p)
        p.run("archive", "session-expiry", "--dry-run")
        p.run("archive", "session-expiry")
        living = (p.tmp / "docs/design/app/identity/session.md").read_text()
        self.assertIn("[AUTH-01] Idle expiry", living)
        self.assertIn("## Requirements", living)
        self.assertNotIn("Change:", living)
        self.assertNotIn("AUTH-99", p.run("design").stdout)
        self.assertIn("| Status | Built |", p.record().read_text())
        self.assertFalse(p.change().exists())
        self.assertEqual(len([d for d in (p.tmp / "specmaker/archive").iterdir() if d.is_dir()]), 1)
        self.assertIn("2 with tests", p.run("trace").stdout)
        p.run("audit", "--allow-unsigned")

    def test_modify_remove_and_base_drift(self) -> None:
        p = self.p
        page = write_area(p, "identity/session", text=area_page("identity/session", "AUTH") + "\n#### Scenario: [AUTH-01.2] Again\n"
                          "- **WHEN** called again\n- **THEN** it works\n\n" + requirement("AUTH-02", "Legacy remember-me", ""))
        commit(p)
        # two changes touching AUTH-01
        for cid in ("tighten-expiry", "other-change"):
            p.run("new", cid, "--track", "lite", "--kind", "docs")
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
        self.assertIn("is in app/identity/session.md already", p.run("check", "other-change", "record", ok=False).stdout)
        record(p, "other-change", {8: other.replace("AUTH-01", "AUTH-07")})
        self.assertIn("so it can't be modified", p.run("check", "other-change", "record", ok=False).stdout)
        record(p, "other-change", {8: NO_TOPICS + on_page("identity/session", removed.replace("users sign in again.", ""))})
        self.assertIn("needs the line 'Migration: ...'", p.run("check", "other-change", "record", ok=False).stdout)
        record(p, "other-change", {8: other})

        for cid in ("tighten-expiry", "other-change"):
            if cid == "other-change":       # its table now needs the row of the first one, which is signed
                self.assertIn("| app | change tighten-expiry |", p.run("phase", cid, "accredit", ok=False).stdout)
                record(p, cid, {8: other})
            p.run("phase", cid, "accredit")
            reviews(p, cid)
            sign(p, "design", cid=cid)
            p.run("phase", cid, "retro")
            p.write(f"specmaker/changes/{cid}/retro.md", RETRO)
            commit(p)
        # the second one was signed on top of the first, so the first has to take that in
        self.assertIn("base drift", p.run("archive", "tighten-expiry", ok=False).stdout)
        spec = page.read_text()
        self.assertIn("old sessions", spec)
        self.assertIn("(renamed)", spec)
        self.assertNotIn("AUTH-02", spec)
        self.assertNotIn("AUTH-01.2", spec)  # MODIFIED replaced the whole block
        p.run("archive", "other-change")

    def test_a_docs_change_with_code_is_refused(self) -> None:
        p = self.p
        docs_to_retro(p, "words", ADD_REQUIREMENT.replace("## Page: app/identity/session.md\n", APP + "## Page: app/identity/session.md\n\n"
                      "## Overview\n\n### Purpose\nChange: added\n\nKeeps sessions valid only while users are active, on every node.\n"))
        p.write("src/x.py", "x = 1\n")
        self.assertIn("isn't committed: src/x.py", self.refused("archive", "words"))
        commit(p)
        self.assertIn("a docs change builds nothing, but src/x.py changed", self.refused("archive", "words"))

    def test_ledger(self) -> None:
        p = self.p
        p.run("new", "session-expiry")
        p.run("ledger", "session-expiry", "--kind", "declined", "--ref", "accredit-r1-critic#G2", "Redis is out of scope")
        p.run("ledger", "session-expiry", "second", "entry")
        ledger = (p.change() / "ledger.md").read_text()
        for text in ("L-001", "L-002", "DECLINED"):
            self.assertIn(text, ledger)
        self.assertIn("impact session-expiry --confirm", json.loads(p.run("status", "session-expiry", "--json").stdout)["next"])


class Lint(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project(git=False)
        self.p.run("init")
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
            - **Design**: Build
            - **Priority**: Must
            - **Points**: 4
            - **Depends**: S2
            - [ ] T1.1 do it - files: a.py
            #### S2 - story two
            - **Covers**: AR-01.1
            - **Design**: Build
            - **Priority**: Must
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
        self.assertIn("the skill, the blocks and the command rules are up to date for OpenCode",
                      [r["message"] for r in rows if r["area"] == "tools"])

    def test_example_works_as_its_readme_says(self) -> None:
        self.assertIn("2 archived", self.run_s("status").stdout)
        self.assertIn("idle for 30 minutes", self.run_s("design", "SESS-02").stdout)
        self.assertIn("5 with tests", self.run_s("trace").stdout)
        self.assertIn("master design: PASS", self.run_s("design", "--lint").stdout)
        tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:xdist"], cwd=self.dir,
                               env={**os.environ, "PYTHONPATH": "src"}, capture_output=True, text=True, check=False)
        self.assertEqual(tests.returncode, 0, tests.stdout)

    def test_example_is_what_the_commands_write_today(self) -> None:
        """Runs both changes of the example again. Commit IDs and fingerprints differ, everything else must not."""
        r = subprocess.run([sys.executable, str(REPO / "tests/make_example.py"), str(self.tmp / "again")],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        def files(folder: Path) -> dict[str, str]:
            plain = lambda t: re.sub(r"\b[0-9a-f]{12,64}\b", "ID", re.sub(r" in \d+\.\d+s", "", t))
            names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "."], cwd=REPO / "examples/acme-notes",
                                   capture_output=True, text=True, check=True).stdout.split() if folder == self.dir else \
                [f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file()]
            return {n: plain((folder / n).read_text()) for n in names if (folder / n).is_file()}
        self.assertEqual(files(self.dir), files(self.tmp / "again"), "run `uv run python tests/make_example.py` and read the diff")


if __name__ == "__main__":
    unittest.main()

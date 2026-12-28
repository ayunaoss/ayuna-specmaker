"""What a sprint's signature rests on: test results, the verifier, departures from the design, and code nobody signed.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    BACKLOG,
    TICKED,
    VERIFIED,
    Project,
    approved,
    built,
    commit,
    ready,
    set_gates,
    sign,
    start,
    verify_sprint,
)

CID = "session-expiry"
C = f"specmaker/changes/{CID}"
TWO = BACKLOG.replace("| 1 | Idle sessions expire | S1 | 3 |", "| 1 | Idle sessions expire | S1 | 3 |\n| 2 | More | S2 | 2 |").replace(
    "\n## Sprint Plan", "\n#### S2 - As a user, I want it logged\n- **Points**: 2\n- **Type**: chore\n- [ ] T2.1 x - files: src/session.py\n\n## Sprint Plan")
DEPARTS = VERIFIED.replace("| match |", "| differs |").replace(
    "None above a Nit.", "### G1 [Major] Sessions end after 40 minutes\n- Block: areas/identity/session.md#AUTH-01\n").replace("PASS", "PASS-WITH-NOTES")


def active(p: Project, backlog: str = BACKLOG) -> None:
    start(p)
    p.run("new", CID)
    approved(p, backlog=backlog)
    p.run("sprint-start", CID, "1")


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.p = ready(active, *getattr(self, "backlog", ()))

    def tearDown(self) -> None:
        self.p.cleanup()

    def refused(self, *more: str, n: int = 1) -> str:
        r = self.p.run("ask", CID, "sprint", str(n), *more, ok=False)
        self.assertNotIn("Traceback", r.stderr)
        return r.stdout + r.stderr

    def said(self, seq: int, kind: str = "sprint") -> dict:
        return json.loads((self.p.change() / f"approvals/{seq:03d}-{kind}.json").read_text())


class Tests(Base):
    def build_with(self, text: str) -> None:
        built(self.p, code={"src/session.py": "x = 1\n", "tests/test_session.py": text})

    def test_a_missing_or_skipped_test_is_accepted_by_name(self) -> None:
        self.build_with("# AUTH-01.1 SKIP AUTH-01.2\n")
        out = self.refused()
        self.assertIn('AUTH-01.2: its test was skipped. Correct it, or the user accepts it: --accept gap:AUTH-01.2', out)
        self.assertNotIn("AUTH-01.1:", out)
        self.assertIn("gap:AUTH-01.1 is nothing that is open", self.refused("--accept", "gap:AUTH-01.1", "x", "--accept", "gap:AUTH-01.2", "x"))
        self.assertIn("takes", self.refused("--accept", "nonsense", "x"))
        accept = ("--accept", "gap:AUTH-01.2", "needs a browser")
        self.assertIn("accepted without a passing test: AUTH-01.2 - needs a browser", self.p.run("ask", CID, "sprint", "1", *accept).stdout)
        sign(self.p, "sprint", "1", *accept)
        self.assertEqual(self.said(2)["sprint"]["scenarios"], {"AUTH-01.1": "passed", "AUTH-01.2": "skipped"})
        self.assertIn("1 proven by a test, 1 not", self.p.run("trace", CID).stdout)
        self.p.run("audit", "--allow-unsigned")

    def test_a_failing_test_is_never_accepted(self) -> None:
        self.p.write("src/session.py", "x = 1\n")
        self.p.write("tests/test_session.py", "# AUTH-01.1 FAIL AUTH-01.2\n")
        self.p.write(f"{C}/backlog.md", TICKED)
        commit(self.p)
        self.assertIn("AUTH-01.2: a test with this ID failed", self.p.run("gates", CID, "1").stdout)
        self.assertIn("AUTH-01.2 has a failing test; that can't be accepted", self.refused("--accept", "gap:AUTH-01.2", "x"))

    def test_only_a_run_counts_not_a_word_in_a_file(self) -> None:
        set_gates(self.p, "true")                                              # no results at all
        self.build_with("# covers: AUTH-01.1 AUTH-01.2\n")
        self.assertIn("AUTH-01.1: its test is missing", self.refused())

    def test_code_changed_after_the_gates_and_the_verifier(self) -> None:
        self.build_with("# AUTH-01.1 AUTH-01.2\n")
        self.p.run("ask", CID, "sprint", "1")
        self.p.write("README.md", "# other work\n")                            # any code file counts for the gates
        commit(self.p)
        self.assertIn("the code changed since the gates ran", self.refused())
        self.p.sh("git rm -q README.md && git commit -qm x")
        self.p.run("ask", CID, "sprint", "1")                                  # the content counts, not the commit
        (self.p.change() / "reviews/sprint-01-verification.md").write_text(VERIFIED)
        self.assertIn("needs the line '- Code: ", self.refused())

    def test_nothing_happened_between_ask_and_sign(self) -> None:
        self.build_with("# AUTH-01.1 AUTH-01.2\n")
        self.p.run("ask", CID, "sprint", "1")
        self.p.write("src/session.py", "x = 2\n")
        r = self.p.run("sign", CID, "--approve", "--code-read", "--by", "Ravi", ok=False)
        self.assertRegex(r.stdout + r.stderr, "src/session.py|code changed")
        self.assertEqual(len(list((self.p.change() / "approvals").iterdir())), 1)

    def test_a_story_whose_files_did_not_change_is_accepted_by_name(self) -> None:
        self.p.write("tests/test_other.py", "# AUTH-01.1 AUTH-01.2\n")
        built(self.p, code={})
        self.p.write(f"{C}/sprints/sprint-01.md", (self.p.change() / "sprints/sprint-01.md").read_text().replace(
            "## Deviations\n", "## Deviations\n- [x] tests/test_other.py - a file of its own\n"))
        self.assertIn("S1: none of its files changed", self.refused())
        self.p.run("ask", CID, "sprint", "1", "--accept", "unchanged:S1", "it was there")

    def test_a_new_ignore_line_is_shown(self) -> None:
        built(self.p, code={"src/session.py": "x = 1\n", "tests/test_session.py": "# AUTH-01.1 AUTH-01.2\n", ".trivyignore": "# why\nCVE-2025-0001\n"})
        sp = self.p.change() / "sprints/sprint-01.md"
        sp.write_text(sp.read_text().replace("## Deviations\n", "## Deviations\n- [x] .trivyignore - no fix yet\n"))
        self.assertIn("new line in .trivyignore: CVE-2025-0001", self.p.run("ask", CID, "sprint", "1").stdout)


class Departures(Base):
    backlog = (TWO,)

    def build(self, n: int, report: str) -> None:
        text = TWO.replace("- [ ] T1", "- [x] T1")
        built(self.p, n, backlog=text if n == 1 else text.replace("- [ ]", "- [x]"),
              code={"src/session.py": f"x = {n}\n", "tests/test_session.py": "# AUTH-01.1 AUTH-01.2\n"})
        verify_sprint(self.p, n, text=report)

    def test_a_departure_stays_open_until_a_verifier_says_resolved(self) -> None:
        p = self.p
        self.build(1, DEPARTS.replace("#AUTH-01\n", "#AUTH-77\n"))
        self.assertIn("names the block areas/identity/session.md#AUTH-77, which section 8 of the record doesn't change",
                      self.refused("--accept", "finding:G1", "x"))
        self.build(1, DEPARTS)
        out = p.run("ask", CID, "sprint", "1", "--accept", "finding:G1", "agreed").stdout
        self.assertIn("differs from the design: areas/identity/session.md AUTH-01: Sessions end after 40 minutes", out)
        sign(p, "sprint", "1", "--accept", "finding:G1", "agreed")
        self.assertEqual(len(self.said(2)["sprint"]["departures"]), 1)

        p.run("sprint-start", CID, "2")
        self.build(2, VERIFIED)
        self.assertIn("must say under '## Earlier departures' whether each is open or resolved: areas/identity/session.md#AUTH-01", self.refused(n=2))
        table = "\n## Earlier departures\n\n| Block | Now |\n|---|---|\n| areas/identity/session.md#AUTH-01 | {} |\n"
        for state, left in (("resolved", 0), ("open", 1)):
            verify_sprint(p, 2, text=VERIFIED.replace("\nVerdict: PASS", table.format(state) + "\nVerdict: PASS"))
            self.assertEqual("differs from the design" in p.run("ask", CID, "sprint", "2").stdout, bool(left), state)
        sign(p, "sprint", "2")                                                # still open: the master says so
        p.run("phase", CID, "retro")
        p.write(f"{C}/retro.md", "# R\n")
        commit(p)
        p.run("archive", CID)
        page = (p.tmp / "docs/design/areas/identity/session.md").read_text()
        self.assertIn("Sessions end after 40 minutes", page)
        p.run("spec", "--lint")
        p.run("audit", "--allow-unsigned")


class Unsigned(Base):
    """Code that changes after the last signature is found before retro and archive (design 8.1)."""

    def done(self) -> None:
        built(self.p)
        sign(self.p, "sprint", "1")

    def test_changed_code_makes_the_sprint_run_again(self) -> None:
        p = self.p
        self.done()
        p.write("src/session.py", "x = 9\n")
        self.assertIn("isn't committed: src/session.py", p.run("phase", CID, "retro", ok=False).stdout)
        commit(p)
        self.assertIn(f"nobody signed the content of src/session.py: put it back, or run the last sprint again (`sprint-start {CID} 1`)",
                      p.run("phase", CID, "retro", ok=False).stdout)
        self.assertIn("sprint 1 is reopened: nobody signed what is in src/session.py now", p.run("sprint-start", CID, "1").stdout)
        built(p, code={"src/session.py": "x = 9\n"})
        sign(p, "sprint", "1")
        self.assertEqual(sorted(self.said(3)["code"]), ["src/session.py"])
        p.run("phase", CID, "retro")

    def test_a_signed_sprint_runs_again_only_for_a_reason(self) -> None:
        self.done()
        self.assertIn("nothing to run again", self.p.run("sprint-start", CID, "1", ok=False).stderr)

    def test_a_merge_with_work_of_others_changes_nothing(self) -> None:
        p = self.p
        self.done()
        p.sh("git checkout -q main")
        p.write("src/mate.py", "m = 1\n")
        commit(p, "mate")
        p.sh("git checkout -q feat && git merge -q --no-edit main && git checkout -q main && git merge -q --no-edit feat && git checkout -q feat")
        p.run("phase", CID, "retro")

    def test_after_a_move_to_main_the_user_accepts_what_git_cannot_tell(self) -> None:
        p = self.p
        self.done()
        p.sh("git checkout -q main && git merge -q --squash feat && git commit -qm merged")
        p.write("src/mate.py", "m = 1\n")
        commit(p, "mate")
        out = p.run("phase", CID, "retro", ok=False).stdout
        self.assertIn("the work moved between a branch and main", out)
        self.assertIn("src/mate.py", out)
        p.run("phase", CID, "retro", "--accept", "early-code:all", "Kim's work")
        self.assertIn("Kim's work", (p.change() / "ledger.md").read_text())
        p.write(f"{C}/retro.md", "# R\n")
        commit(p)
        p.run("archive", CID)                                                 # accepted once
        p.run("audit", "--allow-unsigned")


if __name__ == "__main__":
    unittest.main()

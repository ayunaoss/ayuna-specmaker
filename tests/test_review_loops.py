"""Reviews end: how many rounds there are, which findings count, who decides on a fix, and when the verifier stops (design 5.1, 5.2).

The names R1 to R10 are those of the proposal that these rules come from.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    BACKLOG,
    CHANGES,
    FULL,
    VERIFIED,
    Project,
    approved,
    commit,
    design,
    ready,
    record,
    report,
    reviews,
    sign,
    start,
)

CID = "session-expiry"
C = f"specmaker/changes/{CID}"


def finding(n: int = 1, severity: str = "Blocker", evidence: str = "doc:record#8", breaks: str = "AUTH-01", origin: str = "") -> str:
    lines = [f"- {k}: {x}" for k, x in (("Evidence", evidence), ("Breaks", breaks), ("Origin", origin)) if x]
    return "\n".join([f"### G{n} [{severity}] Defect {n}", *lines, ""])


def to_accredit(p: Project) -> None:
    start(p)
    p.run("new", CID)
    design(p)
    p.run("phase", CID, "accredit")
    commit(p)


def to_sprint(p: Project) -> None:
    start(p)
    p.run("new", CID)
    approved(p)
    p.run("sprint-start", CID, "1")


class Base(unittest.TestCase):
    first = staticmethod(to_accredit)

    def setUp(self) -> None:
        self.p = ready(self.first)

    def tearDown(self) -> None:
        self.p.cleanup()

    def prepare(self, *args: str, ok: bool | None = True) -> str:
        r = self.p.run("check", CID, "--prepare-review", *args, ok=ok)
        return r.stdout + r.stderr

    def gate(self, ok: bool = False) -> str:
        out = self.p.run("phase", CID, "scrum", ok=ok).stdout
        if ok:
            self.p.edit(lambda st: st.update(phase="accredit"))
        return out

    def ask(self) -> str:
        self.p.run("phase", CID, "scrum")
        self.p.write(f"{C}/backlog.md", BACKLOG)
        return self.p.run("ask", CID, "design").stdout

    def write(self, n: int, lens: str, *findings: str) -> Path:
        v = json.loads((self.p.change() / f"reviews/design-r{n}.json").read_text())
        text = "\n".join(findings)
        return self.p.write(f"{C}/reviews/accredit-r{n}-{lens}.md", report(
            v["fingerprint"], tuple(v["changed"]), findings=text or "None above a Nit.", verdict="FAIL" if "[Blocker]" in text else "PASS", name=f"accredit-r{n}-{lens}", folder=self.p.change() / "reviews"))

    def solution(self, words: str) -> None:
        """A clear fix: the approach promises nothing by itself."""
        record(self.p, sections={5: FULL[5].replace("on every request", words)})

    def decide(self, kind: str, ref: str, words: str = "Dana said so") -> None:
        self.p.run("ledger", CID, "--kind", kind, "--ref", ref, words)


class Rounds(Base):
    def test_r1_new_blockers_in_each_round_end_at_the_third(self) -> None:
        for k in range(3):
            n = reviews(self.p)
            self.write(n, "consistency", finding(1, origin="late" if k else ""))
            self.solution(f"on request {k}")
        out = self.prepare(ok=False)
        self.assertIn("STOP: this review used its 3 rounds", out)
        for n in (3, 4):
            self.assertIn(f"accredit-r{n}-consistency#G1: Blocker: Defect 1 (found late)", out)
        self.assertNotIn("accredit-r2-consistency#G1", out)

    def test_r2_a_late_blocker_waits_for_the_user(self) -> None:
        p = self.p
        reviews(p)
        self.solution("for each request")
        reviews(p)
        self.write(3, "consistency", finding(1, origin="late"), finding(2, "Major", origin="late"))
        out = self.prepare()
        self.assertIn("the user decides: fix it now, carry it into the plan, or leave it", out)
        for x in ("Blocker accredit-r3-consistency.md#G1 was found late", "Major accredit-r3-consistency.md#G2 was found late"):
            self.assertIn(x, self.gate())
        self.decide("declined", "r3-consistency#G1")                     # a Blocker can't be left
        self.decide("declined", "r3-consistency#G2")
        out = self.gate()
        self.assertIn("turns down Blocker accredit-r3-consistency.md#G1", out)
        self.assertNotIn("#G2", out)
        self.decide("condition", "r3-consistency#G1")
        self.gate(ok=True)

    def test_a_late_one_that_is_to_be_fixed_comes_back_to_its_reviewer(self) -> None:
        p = self.p
        reviews(p)
        self.solution("for each request")
        reviews(p)
        self.write(3, "zoom-out", finding(1, "Major", origin="late"))
        self.decide("fix", "r3-zoom-out#G1")
        self.assertIn("is to be fixed now (L-", self.gate())
        self.solution("for every single request")
        self.assertIn("accredit-r4-zoom-out.md", self.prepare())
        reviews(p)
        self.gate(ok=True)

    def test_r6_a_nit_starts_no_round(self) -> None:
        n = reviews(self.p)
        self.write(n, "critic", "### G1 [Nit] A comma\n")
        out = self.prepare()
        self.assertIn("no other round is due", out)
        self.assertIn("a Nit starts no round", out)
        self.gate(ok=True)

    def test_a_wording_edit_needs_one_reviewer_and_no_round(self) -> None:
        p = self.p
        self.assertIn("is for a design whose text was edited", self.prepare("--wording-only", ok=False))
        reviews(p)
        record(p, sections={8: CHANGES.replace("The system SHALL end a session", "The system SHALL end any session")})
        self.assertIn("only the user changes", self.prepare(ok=False))
        out = self.prepare("--wording-only")
        self.assertEqual(re.findall(r"-> reviews/accredit-r3-(\S+)\.md", out), ["consistency"])
        self.assertIn("this is round 1 of 3", out)
        reviews(p, wording=True)
        self.gate(ok=True)
        f = p.change() / "reviews/accredit-r3-consistency.md"
        f.write_text(f.read_text().replace("| AUTH-01 | same |", "| AUTH-01 | stronger |"))
        self.assertIn("isn't about the wording alone, because AUTH-01", self.gate())
        self.assertIn("only the user changes", self.prepare(ok=False))
        self.decide("fix", "AUTH-01")
        self.assertIn("this is round 2 of 3", self.prepare())

    def test_a_design_that_was_sent_back_starts_a_new_count(self) -> None:
        p = self.p
        for k in range(3):
            reviews(p)
            self.solution(f"on request {k}")
        self.assertIn("STOP", self.prepare(ok=False))
        self.assertIn("needs the user's words", p.run("phase", CID, "propose", "--back", " ", ok=False).stderr)
        self.assertIn("back in propose", p.run("phase", CID, "propose", "--back", "another approach").stdout)
        p.run("phase", CID, "accredit")
        out = self.prepare()
        self.assertIn("this is round 1 of 3", out)
        self.assertEqual(len(re.findall(r"  reviewer ", out)), 5)             # everyone again
        reviews(p)
        self.assertIn("the design was sent back to propose: L-", self.ask())

    def test_r9_round_one_is_as_deep_as_before(self) -> None:
        self.assertEqual(re.findall(r"-> reviews/accredit-r2-([\w-]+)\.md", self.prepare()), ["zoom-out", "comprehension", "critic", "consistency", "readiness"])
        for lens in ("zoom-out", "critic", "consistency", "readiness"):
            text = (self.p.change() / f"reviews/instructions/design-r2-{lens}.md").read_text()
            read = text[text.index("## Read"):text.index("## Your review")]
            for f in ("decisions/session-expiry.md", "project.md", "ledger.md", "design-r2-changes.md"):
                self.assertIn(f, read, lens)
            self.assertNotIn("Earlier findings", read)
            self.assertNotIn("This is a re-review", text)

    def test_a_re_review_gets_the_findings_to_check(self) -> None:
        reviews(self.p)
        self.write(2, "critic", finding())
        self.solution("for each request")
        self.prepare()
        for lens, there in (("critic", True), ("consistency", True), ("zoom-out", False)):
            text = (self.p.change() / f"reviews/instructions/design-r3-{lens}.md").read_text()
            self.assertEqual("accredit-r2-critic.md. First do your whole review on your own" in text, there, lens)
            self.assertIn("This is a re-review", text)
        self.assertIn("Since the last round changed: 5/solution", (self.p.change() / "reviews/design-r3-changes.md").read_text())


class Signatures(unittest.TestCase):
    def test_r10_the_example_needs_no_more_signatures(self) -> None:
        """The design with its plan, and each of the two sprints."""
        folder = Path(__file__).resolve().parent.parent / "examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/approvals"
        self.assertEqual([f.name for f in sorted(folder.glob("*.json"))], ["001-design.json", "002-sprint.json", "003-sprint.json"])


class WhatCounts(Base):
    def test_r3_a_finding_names_what_it_breaks(self) -> None:
        reviews(self.p)
        for bad, says in ((finding(evidence=""), "needs its evidence"), (finding(evidence="question: which cache?"), "needs its evidence"),
                          (finding(breaks=""), "has no line `Breaks:`"), (finding(breaks="AUTH-77"), "breaks 'auth-77', and nothing has that name"),
                          (finding(breaks="rule:readiness-3"), "nothing has that name"), (finding(breaks="5/solution"), "nothing has that name"),
                          (finding(evidence="absent: a dashboard", breaks="G1"), "names no requirement or rule")):
            with self.subTest(says):
                self.write(2, "critic", bad)
                self.assertIn(says, self.gate())
        out = self.prepare()
        self.assertIn("goes back to its reviewer", out)
        self.assertIn("still to come: critic", out)
        self.assertIn("is incomplete: G1", self.gate())                      # the same text again is no correction
        self.write(2, "critic", finding(breaks="a nicer design"))
        out = self.prepare()
        self.assertIn("still unclear after its correction, the user decides: accredit-r2-critic.md#G1", out)
        self.assertEqual((self.p.change() / "ledger.md").read_text().count("`RETURNED`"), 1)
        self.assertIn("G1 still says too little about what it breaks, and the user decides", self.gate())
        self.p.run("ledger", CID, "--kind", "declined", "--ref", "accredit-r2-critic.md#G1", "that is taste")
        self.gate(ok=True)

    def test_a_corrected_finding_blocks(self) -> None:
        reviews(self.p)
        self.write(2, "critic", finding(breaks=""))
        self.prepare()
        self.write(2, "critic", finding())
        self.assertIn("Blocker accredit-r2-critic.md#G1 is unresolved", self.gate())

    def test_everything_that_can_be_broken_has_a_name(self) -> None:
        reviews(self.p)
        for name in ("AUTH-01", "AUTH-01.2", "auth-01, D1", "G1", "NG1", "D1 - it says the store", "1/constraints and assumptions",
                     "app/index.md#Component: app", "`rule:critic-4`", "project.md#Quality Gates"):
            with self.subTest(name):
                self.write(2, "critic", finding(breaks=name))
                self.assertIn("Blocker accredit-r2-critic.md#G1 is unresolved", self.gate())

    def test_r4_an_origin_is_checked(self) -> None:
        reviews(self.p)
        self.write(2, "critic", finding())
        self.solution("for each request")
        reviews(self.p)
        for origin, says in (("", "has no line `Origin:`"), ("edit AUTH-01", "which didn't change since the last round"),
                             ("earlier accredit-r2-critic#G7", "no earlier round of this review has"), ("earlier r1-critic#G1", "no earlier round"),
                             ("edit 5/solution", "is unresolved"), ("earlier accredit-r2-critic#G1", "is unresolved")):
            with self.subTest(origin):
                self.write(3, "critic", finding(origin=origin))
                self.assertIn(says, self.gate())

    def test_the_script_finds_the_origin_for_the_reader_who_knows_nothing(self) -> None:
        reviews(self.p)
        self.write(2, "comprehension", finding(breaks="rule:comprehension-2"))
        self.solution("for each request")
        reviews(self.p)
        self.write(3, "comprehension", finding(breaks="rule:comprehension-2"))
        self.assertIn("#G1 is unresolved", self.gate())                      # the same as before: not fixed
        self.write(3, "comprehension", finding(breaks="D1"))
        self.assertIn("#G1 was found late", self.gate())
        self.assertNotIn("Origin` (see", (self.p.change() / "reviews/instructions/design-r3-comprehension.md").read_text())

    def test_rounds_from_before_these_rules_are_taken_as_they_are(self) -> None:
        reviews(self.p)
        f = self.p.change() / "reviews/design-r2.json"
        v = json.loads(f.read_text())
        for k in ("rules", "before", "recent", "guarded", "ledger", "restarts"):
            del v[k]
        f.write_text(json.dumps(v))
        self.write(2, "critic", finding(evidence="record#8", breaks=""))
        self.assertIn("Blocker accredit-r2-critic.md#G1 is unresolved", self.gate())


class Fixes(Base):
    def test_r5_a_promise_changes_only_with_the_users_decision(self) -> None:
        p = self.p
        reviews(p)
        record(p, sections={8: CHANGES.replace("30 minutes after", "20 minutes after"), 7: FULL[7].replace("`src/session.py` and", "`src/session.py`, `src/x.py` and")})
        out = self.prepare(ok=False)
        self.assertIn("only the user changes what the design promises", out)
        for x in ("  AUTH-01\n", "  7/file boundary\n"):
            self.assertIn(x, out)
        self.decide("fix", "accredit-r2-critic#G1, AUTH-01")
        out = self.prepare(ok=False)
        self.assertNotIn("  AUTH-01\n", out)
        self.decide("decision", "7/file boundary")
        reviews(p)
        out = self.ask()
        self.assertRegex(out, r"corrected after a review, as you decided \(L-\d+\): AUTH-01\n.*before: .*30 minutes after.*\n.*after: .*20 minutes after")

    def test_an_old_decision_covers_no_new_edit(self) -> None:
        self.decide("fix", "AUTH-01")
        reviews(self.p)
        record(self.p, sections={8: CHANGES.replace("30 minutes after", "20 minutes after")})
        self.assertIn("AUTH-01", self.prepare(ok=False))

    def test_a_clear_fix_is_made_and_shown(self) -> None:
        reviews(self.p)
        self.solution("for each request")
        reviews(self.p)
        self.assertIn("show the user these corrections together", self.prepare())
        out = self.ask()
        self.assertRegex(out, r"corrected after a review: 5/solution\n.*before: .*on every request.*\n.*after: .*for each request")
        sign(self.p, "design")
        text = (self.p.change() / "reviews/design-r3-accreditation.md").read_text()
        self.assertIn("### 5/solution\n\nCorrected by the agent.", text)


class Verifier(Base):
    first = staticmethod(to_sprint)

    def build(self, n: int) -> None:
        self.p.write("src/session.py", f"x = {n}  # AUTH-01.1\n")
        self.p.write("tests/test_session.py", "# AUTH-01.1 AUTH-01.2\n")
        from support import SPRINT, TICKED
        self.p.write(f"{C}/backlog.md", TICKED)
        self.p.write(f"{C}/sprints/sprint-01.md", SPRINT)
        commit(self.p, "build")

    def gates(self, ok: bool | None = True) -> str:
        r = self.p.run("gates", CID, "1", ok=ok)
        return r.stdout + r.stderr

    def verdict(self, out: str, text: str) -> Path:
        name = re.search(r"verifier: .*?reviews/(sprint-\S+\.md)", out)[1]
        return self.p.write(f"{C}/reviews/{name}", text + "\n- Code: " + re.search(r"^Code: (\w+)", out, re.MULTILINE)[1] + "\n")

    FAILED = VERIFIED.replace("None above a Nit.", "### G1 [Blocker] Wrong\n- Evidence: code:src/session.py:1").replace("PASS", "FAIL")
    EARLIER = "## Earlier findings\n\n| Finding | State |\n|---|---|\n| G1 | {} |\n\n## Findings"

    def failed(self) -> list:
        return self.p.state()["sprints"]["1"]["work"].get("verifier", {}).get("failed", [])

    def test_r7_three_failed_reports_stop_the_sprint(self) -> None:
        for n in range(3):
            self.build(n)
            self.verdict(self.gates(), self.FAILED)
        self.assertEqual(len(self.failed()), 2)
        self.build(3)
        self.assertIn("STOP: verifier", self.gates(ok=False))
        self.assertFalse((self.p.change() / "reviews/instructions/sprint-01-verification-r4.md").exists())
        self.p.run("attempt", CID, "verifier", "--resume", "use the other clock")
        self.assertIn("sprint-01-verification-r4.md", self.gates())
        self.assertEqual(self.failed(), [])                                  # the last report counted once, before the user decided

    def test_r8_a_report_counts_once_and_a_pass_never(self) -> None:
        self.build(0)
        self.verdict(self.gates(), VERIFIED)
        self.build(1)
        out = self.gates()
        self.assertEqual(self.failed(), [])
        self.verdict(out, self.FAILED)
        self.gates()
        self.assertEqual(self.failed(), [])                                  # nothing was changed yet
        self.build(2)
        self.gates()
        self.build(3)
        self.gates()
        self.assertEqual(len(self.failed()), 1)

    def test_an_attempt_that_the_agent_noted_counts_once(self) -> None:
        self.build(0)
        self.verdict(self.gates(), self.FAILED)
        self.p.run("attempt", CID, "verifier", "--failed", "wrong clock")
        self.build(1)
        self.gates()
        self.assertEqual(len(self.failed()), 1)

    def test_the_next_verifier_says_what_became_of_each_finding(self) -> None:
        self.build(0)
        self.verdict(self.gates(), self.FAILED)
        self.build(1)
        out = self.gates()
        text = (self.p.change() / "reviews/instructions/sprint-01-verification-r2.md").read_text()
        self.assertIn("sprint-01-verification.md. First do your whole review on your own", text)
        for more, says in (("## Findings", "whether each is fixed or open: G1"), (self.EARLIER.format("open"), "marks G1 of the report before as open")):
            self.verdict(out, VERIFIED.replace("## Findings", more))
            self.assertIn(says, self.p.run("ask", CID, "sprint", "1", ok=False).stdout)
        self.verdict(out, VERIFIED.replace("## Findings", self.EARLIER.format("fixed")))
        self.p.run("ask", CID, "sprint", "1", ok=None)
        self.assertNotIn("Earlier findings", self.p.run("check", CID, "sprint:1", ok=None).stdout)


if __name__ == "__main__":
    unittest.main()

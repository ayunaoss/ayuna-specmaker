"""What a review says can't be lost: reports that are edited, deleted, misread, empty or copied (design 5.1).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import CHANGES, FULL, forget, record, report, reviews
from test_review_loops import CID, Base, finding, to_sprint


class Kept(Base):
    def report(self, n: int = 2, lens: str = "critic") -> Path:
        return self.p.change() / f"reviews/accredit-r{n}-{lens}.md"

    def test_a_finding_is_not_edited_away(self) -> None:
        reviews(self.p)
        f = self.write(2, "critic", finding())
        self.prepare()
        bad = f.read_text()
        for now in (bad.replace("[Blocker]", "[Nit]").replace("FAIL", "PASS"), report("x", name="accredit-r2-critic")):
            f.write_text(now)
            self.assertIn("accredit-r2-critic.md said FAIL; G1 [Blocker] Defect 1: put the report back", self.gate())
            self.assertIn("no new round", self.prepare(ok=False))
        f.write_text(bad)
        self.assertIn("is unresolved", self.gate())

    def test_a_report_is_not_taken_away_for_a_better_one(self) -> None:
        reviews(self.p)
        self.prepare()                                                  # from here on the script knows what they say
        good = self.report().read_text()
        self.report().unlink()
        self.assertIn("accredit-r2-critic.md is gone", self.prepare(ok=False))
        self.assertIn("accredit-r2-critic.md is gone", self.gate())
        self.report().write_text(good)
        self.gate(ok=True)

    def test_a_round_is_not_taken_away(self) -> None:
        """Neither the limit of three rounds nor the user's decision on a changed promise can be avoided so."""
        reviews(self.p)
        self.prepare()
        for f in [*(self.p.change() / "reviews").glob("*-r2-*"), self.p.change() / "reviews/design-r2.json"]:
            f.unlink()
        out = self.prepare(ok=False)
        self.assertIn("accredit-r2-critic.md is gone", out)
        self.assertIn("design-r2.json was taken away", out)
        self.gate()

    def test_what_a_round_compares_is_not_edited(self) -> None:
        reviews(self.p)
        f = self.p.change() / "reviews/design-r2.json"
        f.write_text(f.read_text().replace('"AUTH-01"', '"AUTH-09"'))
        self.assertIn("design-r2.json was edited", self.gate())

    def test_the_challenge_stays(self) -> None:
        reviews(self.p)
        for f in (self.p.change() / "reviews").glob("accredit-r1-*"):
            f.unlink()
        self.assertIn("accredit-r1-challenger.md is gone", self.gate())


class Readable(Base):
    def test_a_finding_in_another_form_is_named(self) -> None:
        reviews(self.p)
        body = "\n- Evidence: doc:record#8\n- Breaks: AUTH-01\n"
        for head in ("#### G1 [Blocker] x", "### G1: [Blocker] x", "### G1 **[Blocker]** x", "### [Blocker] x", "### G1 (Blocker) x", "### F1 [Blocker] x", "### G1 [Critical] x",
                     "- **Blocker**: x", "| G1 | Blocker | x |"):
            with self.subTest(head):
                forget(self.p)
                self.write(2, "critic", head + body)
                self.assertIn("cannot read the finding", self.gate())
                self.assertIn("can't be read in accredit-r2-critic.md", self.prepare())

    def test_two_findings_have_two_numbers(self) -> None:
        reviews(self.p)
        self.write(2, "critic", finding(1, "Major"), finding(1, "Major"))
        self.assertIn("G1, which is there twice", self.gate())

    def test_a_report_says_something_and_is_of_this_reviewer(self) -> None:
        reviews(self.p)
        f = self.p.change() / "reviews/accredit-r2-critic.md"
        good = f.read_text()
        for bad, says in ((good.replace("None above a Nit.", ""), "says nothing under '## Findings'"), (good.replace("| compared |", "| |"), "without a reason"),
                          ((f.parent / "accredit-r2-zoom-out.md").read_text(), "is it the report of another reviewer?"),
                          (good.replace("round 2", "round 1"), "is it the report of another reviewer?")):
            with self.subTest(says):
                forget(self.p)
                f.write_text(bad)
                self.assertIn(says, self.gate())

    def test_the_comprehension_report_is_about_this_version(self) -> None:
        reviews(self.p)
        f = self.p.change() / "reviews/accredit-r2-comprehension.md"
        f.write_text(f.read_text().replace("- Version: ", "- Version: 0"))
        self.assertIn("accredit-r2-comprehension.md must say which version it reviewed", self.gate())


class Settled(Base):
    def test_an_empty_line_corrects_nothing(self) -> None:
        reviews(self.p)
        f = self.write(2, "critic", finding(breaks="the login page"))
        self.prepare()
        f.write_text(f.read_text() + "\n\n")
        self.assertIn("is incomplete: G1 breaks 'the login page'", self.gate())

    def test_a_major_is_decided(self) -> None:
        reviews(self.p)
        self.write(2, "critic", finding(1, "Major"))
        self.assertIn("Major accredit-r2-critic.md#G1 is open", self.gate())
        self.decide("declined", "accredit-r2-critic#G1", "we accept that")
        self.gate(ok=True)
        self.assertIn("settled as declined", self.ask())

    def test_a_reviewer_says_whether_its_finding_is_fixed(self) -> None:
        reviews(self.p)
        self.write(2, "critic", finding())
        self.solution("for each request")
        reviews(self.p)
        f = self.p.change() / "reviews/accredit-r3-critic.md"
        good = f.read_text()
        self.assertIn("| G1 | fixed |", good)
        self.gate(ok=True)
        f.write_text(good.replace("| G1 | fixed |\n", ""))
        self.assertIn("must say under '## Earlier findings' whether each is fixed or open: G1", self.gate())
        f.write_text(good.replace("| G1 | fixed |", "| G1 | open |"))
        self.assertIn("marks G1 of the report before as open, but no Blocker or Major finding reports it", self.gate())

    def test_a_weaker_item_stays_whatever_is_edited(self) -> None:
        reviews(self.p)
        self.solution("on some requests")
        reviews(self.p, mark="weaker")
        self.solution("on some requests,")
        reviews(self.p)
        self.assertIn("'5/solution' as weaker", self.gate(ok=True))
        self.p.run("phase", CID, "scrum")
        self.assertIn('--accept "weaker:5/solution"', self.p.run("ask", CID, "design", ok=False).stdout)

    def test_a_second_row_takes_no_mark_back(self) -> None:
        reviews(self.p)
        self.solution("on some requests")
        reviews(self.p)
        f = self.p.change() / "reviews/accredit-r3-zoom-out.md"
        f.write_text(f.read_text().replace("| 5/solution | same | compared |", "| 5/solution | weaker | less |\n| 5/solution | same | compared |"))
        self.assertIn("'5/solution' as weaker", self.gate(ok=True))

    def test_new_behaviour_between_rounds_is_the_users(self) -> None:
        reviews(self.p)
        record(self.p, sections={8: CHANGES.replace("## Requirements", "## Data\n\n### Export\nChange: added\n\nEvery session is kept for ten years.\n\n## Requirements", 1)})
        out = self.prepare(ok=False)
        self.assertIn("only the user changes what the design promises", out)
        self.assertIn("#export", out.lower())

    def test_the_signer_sees_small_remarks(self) -> None:
        reviews(self.p)
        self.write(2, "critic", "### G1 [Nit] Login is open to everyone\n- Evidence: doc:record#8")
        self.assertIn("remark that blocks nothing (Nit): accredit-r2-critic#G1 Login is open to everyone", self.ask())

    def test_an_open_question_and_an_unnamed_rest_stop_it(self) -> None:
        for n, text, says in ((5, FULL[5] + "\nTBD\n", "leaves something open: 'TBD'"), (8, CHANGES.replace("## Requirements", "## Data\n\n### Store\nChange: added\n\nAs in `x` and specmaker/changes/a/notes.md.\n\n## Requirements", 1), "points at specmaker/changes/a/notes.md")):
            with self.subTest(says):
                record(self.p, sections={n: text})
                self.assertIn(says, self.prepare(ok=False))


class Verified(Base):
    first = staticmethod(to_sprint)

    def test_a_failed_verification_is_not_written_over(self) -> None:
        from support import VERIFIED, built
        p = self.p
        built(p)
        f = p.change() / "reviews/sprint-01-verification.md"
        good = f.read_text()
        for bad, says in ((good.replace("| yes | passed |", "| no, it asserts nothing | passed |"), "no test is named, or it isn't called meaningful"),
                          (good.replace("| yes | passed |", "| yes | missing |"), "its result is 'missing', and no Blocker or Major says so"),
                          (good.replace("| AUTH-01.2 |", "| x |"), "has no row for AUTH-01.2"), (good.replace("code:specmaker/project.md:1", "nowhere"), "must name code that is there"),
                          (good.replace("record D1", "record"), "has no row whose Source is D1"), (good.replace("Isolation: full", "Isolation: none"), "Isolation")):
            with self.subTest(says):
                f.write_text(bad)
                self.assertIn(says, p.run("ask", CID, "sprint", "1", ok=False).stdout)
        forget(p)
        f.write_text(good.replace("Verdict: PASS", "Verdict: FAIL").replace("## Findings\n", "## Findings\n\n### G1 [Blocker] Nothing ends\n- Evidence: code:src/session.py:1\n"))
        p.run("ask", CID, "sprint", "1", ok=False)
        f.write_text(good)
        self.assertIn("said FAIL; G1 [Blocker] Nothing ends", p.run("ask", CID, "sprint", "1", ok=False).stdout)
        f.unlink()
        self.assertIn("is gone, and it said FAIL", p.run("gates", CID, "1", ok=False).stderr)
        self.assertTrue(VERIFIED)


if __name__ == "__main__":
    unittest.main()

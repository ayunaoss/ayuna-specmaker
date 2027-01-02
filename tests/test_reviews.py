"""Design reviews: versions, rounds, marks, who reviews again, and how findings are settled (design 5.1).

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
    PARAPHRASE,
    Project,
    commit,
    design,
    on_page,
    ready,
    record,
    report,
    requirement,
    reviews,
    sign,
    start,
    write_area,
)

CID = "session-expiry"
C = f"specmaker/changes/{CID}"
BLOCKER = ("### G1 [Blocker] No error code\n- Evidence: doc:record#8\n- Breaks: AUTH-01.1\n- Origin: edit AUTH-01\n\n"
           "### G2 [Major] Vague timer\n- Evidence: doc:record#8\n- Breaks: AUTH-01\n- Origin: edit AUTH-01")
REDIS = ("| Dependency | Source | Known weaknesses | Maintenance | Compared with | Licence | Reach | Pinning | Checked on |\n|---|---|---|---|---|---|---|---|---|\n"
         "| redis | redis.io, official | none | 2025-12-01 | valkey: no gain | BSD-3-Clause | one package | 8.0.1 | 2026-01-02 with osv-scanner |\n")


def to_accredit(p: Project) -> None:
    start(p)
    p.run("new", CID)
    design(p)
    p.run("phase", CID, "accredit")
    commit(p)


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.p = ready(to_accredit)

    def tearDown(self) -> None:
        self.p.cleanup()

    def gate(self, ok: bool = False) -> str:
        """The checks before the plan: the same as those before the approval, except that marks are only named."""
        out = self.p.run("phase", CID, "scrum", ok=ok).stdout
        if ok:
            self.p.edit(lambda st: st.update(phase="accredit"))
        return out

    def round(self, wording: bool = False) -> tuple[int, list[str]]:
        """Prepare a round: its number, and who takes part."""
        out = self.p.run("check", CID, "design", "--prepare-review", *(["--wording-only"] if wording else [])).stdout
        return int(re.search(r"^round (\d+)", out, re.MULTILINE)[1]), re.findall(r"-> reviews/accredit-r\d+-([\w-]+)\.md", out)

    def version(self, n: int) -> dict:
        return json.loads((self.p.change() / f"reviews/design-r{n}.json").read_text())

    def write(self, n: int, lens: str, findings: str = "None above a Nit.", verdict: str = "", mark: str = "same") -> Path:
        v = self.version(n)
        return self.p.write(f"{C}/reviews/accredit-r{n}-{lens}.md", report(
            v["fingerprint"], tuple(v["changed"]), mark, findings, verdict or ("FAIL" if "[Blocker]" in findings else "PASS"), name=f"accredit-r{n}-{lens}", folder=self.p.change() / "reviews"))

    def edit(self, minutes: int) -> None:
        """The user decides on another limit."""
        record(self.p, sections={8: CHANGES.replace("30 minutes after", f"{minutes} minutes after")})
        self.p.run("ledger", CID, "--kind", "fix", "--ref", "AUTH-01", f"{minutes} minutes")


class Reports(Base):
    def test_every_reviewer_reports_about_the_version(self) -> None:
        self.assertIn("the design was edited after its last review (round 1)", self.gate())
        n, lenses = self.round()
        self.assertEqual((n, lenses), (2, ["zoom-out", "comprehension", "critic", "consistency", "readiness"]))
        for lens in lenses[1:]:
            self.write(2, lens)
        self.assertIn("whether the paraphrase in accredit-r2-comprehension.md is what they meant", self.gate())
        self.p.run("ledger", CID, "--kind", "answer", "--ref", "accredit-r2-comprehension#paraphrase", "yes")
        self.assertIn("accredit-r2-zoom-out.md is missing", self.gate())
        f = self.write(2, "zoom-out")
        good = f.read_text()
        self.gate(ok=True)
        f.write_text(re.sub(r"- Version: \w+", "- Version: 0", good))
        self.assertIn("must say which version it reviewed", self.gate())
        f.write_text(good.replace("## Findings", "## Notes"))
        self.assertIn("is incomplete", self.gate())
        f.write_text(good)
        blind = self.p.change() / "reviews/accredit-r2-comprehension.md"
        blind.write_text(f"# Comprehension review - round 2\n- Version: {self.version(2)['fingerprint']}\n- Isolation: partial\n- Verdict: PASS\n\n{PARAPHRASE}## Findings\n\nNone.\n")       # it gets only the design
        self.gate(ok=True)
        blind.write_text(f"# Comprehension review - round 2\n- Version: {self.version(2)['fingerprint']}\n- Isolation: partial\n- Verdict: PASS\n\n## Findings\n\nNone.\n")
        self.assertIn("doesn't say in its own words: what this proposes, existing system works", self.gate())

    def test_every_change_is_listed_and_marked(self) -> None:
        reviews(self.p)
        text = (self.p.change() / "reviews/design-r2-changes.md").read_text()
        self.assertIn("| 3/challenge | | |", text)                          # of what ideate had: the rest is new, and read whole
        self.assertNotIn("| AUTH-01 | | |", text)
        self.edit(20)
        reviews(self.p)
        text = (self.p.change() / "reviews/design-r3-changes.md").read_text()
        for said in ("| AUTH-01 | | |", "**Round 2, first reviewed:**", "30 minutes after", "**This version:**", "20 minutes after"):
            self.assertIn(said, text)
        f = self.p.change() / "reviews/accredit-r3-consistency.md"
        good = f.read_text()
        for bad in (re.sub(r"(?m)^\| AUTH-01.*\n", "", good), good.replace("| same |", "| maybe |")):
            f.write_text(bad)
            self.assertRegex(self.gate(), r"doesn't mark .*AUTH-01")
        # going back to the first text is compared with it, not with the round before
        f.write_text(good)
        self.edit(30)
        self.round()
        self.assertEqual(self.version(4)["changed"], {"3/challenge": "changed"})

    def test_a_modified_block_is_compared_with_the_master(self) -> None:
        p = self.p
        write_area(p, "identity/session", "AUTH")
        record(p, sections={8: CHANGES.split("## Page: app/")[0] + on_page("identity/session", requirement("AUTH-01", "Works", "modified"))})
        self.round()
        self.assertIn("AUTH-01", self.version(2)["changed"])
        self.assertIn("**The master now:**", (p.change() / "reviews/design-r2-changes.md").read_text())

    def test_security_reviews_what_brings_something_new(self) -> None:
        for line in ("New dependencies or services: redis 8.0", "Touches login, secrets, personal data or payments: yes"):
            label = line.split(":")[0]
            changes = CHANGES.replace("- Technology and deployment: N/A: nothing new\n", "").replace(
                "## Page: app/", "## Page: index.md\n\n## Technology and deployment\n\n### Redis\nChange: added\n\nRedis 8.0.\n\n## Page: app/", 1)
            record(self.p, sections={6: re.sub(rf"(?m)^(\W*){re.escape(label)}:.*$", rf"\g<1>{line}", FULL[6]) + "\n" + REDIS * ("redis" in line), 8: changes})
            self.assertIn("security", self.round()[1], line)

    def test_the_preset_decides_who_reviews(self) -> None:
        self.p.run("set", CID, "preset", "deep")
        self.assertEqual(set(self.round()[1]), {"zoom-out", "comprehension", "critic", "consistency", "readiness", "security", "codebase"})


class Rounds(Base):
    def test_an_unchanged_design_keeps_its_round(self) -> None:
        self.assertEqual((self.round()[0], self.round()[0]), (2, 2))
        self.edit(20)
        self.assertEqual(self.round()[0], 2)                                 # nobody reported on it yet
        reviews(self.p)
        self.assertEqual(self.round()[0], 2)
        self.edit(21)
        self.assertEqual(self.round()[0], 3)

    def test_after_a_fix_only_those_concerned_review_again(self) -> None:
        reviews(self.p)
        self.write(2, "critic", BLOCKER)
        self.assertIn("Blocker accredit-r2-critic.md#G1 is unresolved", self.gate())
        self.edit(20)
        self.assertIn("edited after its last review (round 2)", self.gate())
        self.assertEqual(self.round(), (3, ["consistency", "zoom-out", "critic"]))
        for lens in ("consistency", "zoom-out"):
            self.write(3, lens)
        self.assertIn("accredit-r3-critic.md is missing", self.gate())
        self.write(3, "critic")
        self.gate(ok=True)
        text = self.p.run("status", CID).stdout
        self.assertNotIn("unresolved", text)

    def test_the_fourth_round_needs_the_user(self) -> None:
        p = self.p
        for minutes in (20, 21, 22):
            reviews(p)
            self.edit(minutes)
        before = sorted(x.name for x in (p.change() / "reviews").iterdir())
        out = p.run("check", CID, "design", "--prepare-review", ok=False).stdout
        for said in ("STOP: this review used its 3 rounds", "one more round", "without an edit", "--back", "drop the change", "AUTH-01"):
            self.assertIn(said, out)
        self.assertEqual(sorted(x.name for x in (p.change() / "reviews").iterdir()), before)       # nothing was prepared
        self.assertIn("needs the user's words", p.run("check", CID, "--prepare-review", "--one-more", " ", ok=False).stderr)
        self.assertIn("one more round, as the user decided: L-", p.run("check", CID, "--prepare-review", "--one-more", "go on, Dana").stdout)
        reviews(p)
        self.assertIn("one more round of review, as you decided: L-", self.asked())
        self.edit(23)                                                        # it was valid for one round
        self.assertIn("STOP", p.run("check", CID, "--prepare-review", ok=False).stdout)

    def test_an_amendment_starts_a_new_count(self) -> None:
        p = self.p
        reviews(p)
        p.run("phase", CID, "scrum")
        p.write(f"{C}/backlog.md", BACKLOG)
        sign(p, "design")
        p.run("cr", "add", CID, "--title", "t", "--by", "PM")
        sign(p, "request", "CR-001", "--outcome", "amend", "--reason", "r")
        p.run("amend", CID, "--reason", "20", "--cr", "CR-001")
        self.edit(20)
        p.run("phase", CID, "accredit")
        n, lenses = self.round()
        self.assertEqual((n, len(lenses)), (3, 5))                           # everyone, and only what changed is marked
        self.assertEqual(self.version(3)["changed"].keys(), {"AUTH-01"})


    def asked(self) -> str:
        """What a person reads before they sign."""
        self.p.run("phase", CID, "scrum")
        self.p.write(f"{C}/backlog.md", BACKLOG)
        out = self.p.run("ask", CID, "design").stdout
        self.p.edit(lambda st: st.update(phase="accredit"))
        return out


class Marks(Base):
    def test_a_weaker_item_is_restored_or_accepted_by_a_person(self) -> None:
        p = self.p
        reviews(p)
        self.edit(60)
        reviews(p)
        self.write(3, "consistency", mark="weaker")
        self.gate(ok=True)                                                   # named only, before the plan
        p.run("phase", CID, "scrum")
        p.write(f"{C}/backlog.md", BACKLOG)
        out = p.run("ask", CID, "design", ok=False).stdout
        names = re.findall(r'--accept "weaker:([^"]+)"', out)
        self.assertIn("AUTH-01", names)
        accept = [x for n in names for x in ("--accept", f"weaker:{n}", "fine")]
        self.assertIn("nothing to accept", p.run("ask", CID, "design", *accept, "--accept", "weaker:NOPE", "x", ok=False).stdout)
        self.assertIn("accepted as weaker: AUTH-01 - fine", p.run("ask", CID, "design", *accept).stdout)
        sign(p, "design", *accept)
        self.assertIn({"type": "weaker", "name": "AUTH-01", "reason": "fine"},
                      json.loads((p.change() / "approvals/001-design.json").read_text())["accepted"])

    def test_a_mark_of_an_earlier_round_holds_while_the_text_is_the_same(self) -> None:
        reviews(self.p)
        self.edit(60)
        reviews(self.p)
        self.write(3, "consistency", mark="weaker")
        text = self.p.record().read_text()
        self.p.record().write_text(text.replace("between nodes.", "between all nodes."))
        reviews(self.p)                                                      # the next round sees nothing wrong with it
        self.assertIn("accredit-r3-consistency.md marks 'AUTH-01' as weaker", self.gate(ok=True))
        self.edit(30)                                                        # restored: nothing is weaker any more
        reviews(self.p, more="put the 30 minutes back")
        self.assertNotIn("'AUTH-01' as weaker", self.gate(ok=True))


class Findings(Base):
    def unresolved(self) -> str:
        return self.gate()

    def ledger(self, kind: str, ref: str, text: str) -> None:
        self.p.run("ledger", CID, "--kind", kind, "--ref", ref, text)

    def test_a_blocker_is_never_declined(self) -> None:
        reviews(self.p)
        self.write(2, "critic", BLOCKER)
        out = self.gate()
        self.assertIn("Major accredit-r2-critic.md#G2 is open", out)
        self.ledger("declined", "accredit-r2-critic.md#G2", "the timer is clear to us")
        self.ledger("declined", "accredit-r2-critic.md#G1", "not worth it")
        self.assertIn("L-004 (declined) turns down Blocker accredit-r2-critic.md#G1", self.gate())
        self.ledger("condition", "accredit-r2-critic.md#G1", "add the error code in S1")
        self.gate(ok=True)                                                   # carried into the plan

    def test_a_contested_or_escalated_blocker_is_settled(self) -> None:
        for kind in ("contested", "escalated"):
            with self.subTest(kind):
                self.tearDown()
                self.setUp()
                reviews(self.p)
                self.write(2, "critic", BLOCKER)
                self.ledger("decision", "r2-critic#G1", "a decision settles no finding")
                self.gate()
                self.ledger(kind, "r2-critic#G1", "doc:record#8 names the code")
                self.ledger("declined", "r2-critic#G2", "clear enough")
                self.gate(ok=True)

    def test_an_outcome_of_one_round_does_not_settle_the_next(self) -> None:
        reviews(self.p)
        self.write(2, "critic", BLOCKER)
        self.ledger("contested", "accredit-r2-critic#G1", "doc:record#8 has it")
        self.edit(20)
        reviews(self.p)
        self.write(3, "critic", BLOCKER)
        self.assertIn("accredit-r3-critic.md#G1 is unresolved", self.gate())

    def test_the_verdict_agrees_with_the_findings(self) -> None:
        reviews(self.p)
        self.write(2, "critic", BLOCKER, verdict="PASS")
        self.assertIn("a report with any Blocker is FAIL", self.gate())
        self.write(2, "critic", verdict="FAIL")
        self.assertIn("says FAIL but lists no", self.gate())

    def test_the_accreditation_record_is_written_by_the_script(self) -> None:
        p = self.p
        reviews(p)
        self.write(2, "critic", BLOCKER)
        self.ledger("contested", "r2-critic#G1", "doc:record#8 names the code")
        self.ledger("declined", "r2-critic#G2", "clear enough")
        p.run("phase", CID, "scrum")
        p.write(f"{C}/backlog.md", BACKLOG)
        sign(p, "design")
        text = (p.change() / "reviews/design-r2-accreditation.md").read_text()
        self.assertIn("| 2 | critic | FAIL |", text)
        self.assertRegex(text, r"accredit-r2-critic#G1 \| Blocker \| No error code \| contested \(L-003\): doc:record#8 names the code")
        self.assertIn("declined (L-004): clear enough", text)
        self.assertIn("reviews/design-r2-accreditation.md", json.loads((p.change() / "approvals/001-design.json").read_text())["files"])
        (p.change() / "reviews/design-r2-accreditation.md").write_text("x\n")
        self.assertIn("was changed after", p.run("audit", "--allow-unsigned", ok=False).stdout)


if __name__ == "__main__":
    unittest.main()

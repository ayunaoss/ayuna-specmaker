"""The lite track: agreed in chat, one signature after the sprint (design 5).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from planning import milestone, plan, roadmap, row
from support import (
    BACKLOG,
    CHANGES,
    LITE,
    RETRO,
    TICKED,
    Project,
    built,
    commit,
    ready,
    record,
    reviews,
    sign,
    start,
)

CID = "session-expiry"
C = f"specmaker/changes/{CID}"
SECTIONS = {8: CHANGES}

BACKLOG, TICKED = (x.replace("Build, D1", "Build") for x in (BACKLOG, TICKED))        # a lite record without a decision

def to_scrum(p: Project) -> None:
    start(p)
    p.run("new", CID, "--track", "lite")
    record(p, sections=SECTIONS)
    p.run("phase", CID, "accredit")
    reviews(p)
    p.run("phase", CID, "scrum")
    p.write(f"{C}/backlog.md", BACKLOG)
    commit(p)


def agreed(p: Project) -> None:
    to_scrum(p)
    p.run("phase", CID, "sprint", "--agreed", "yes, go ahead")
    commit(p)


class Lite(unittest.TestCase):
    def setUp(self) -> None:
        self.p = ready(to_scrum)

    def tearDown(self) -> None:
        self.p.cleanup()

    def refused(self, *args: str) -> str:
        r = self.p.run(*args, ok=False)
        self.assertNotIn("Traceback", r.stderr)
        return r.stdout + r.stderr

    def test_one_signature_for_design_and_sprint(self) -> None:
        p = self.p
        self.assertIn("at most 1 sprint(s), 5 points each", p.run("status", CID).stdout)        # the limit of lite, not of the project
        self.assertEqual(sorted(x.name for x in p.change().glob("reviews/accredit-*")), ["accredit-r1-consistency.md", "accredit-r1-readiness.md"])
        self.assertIn("agreed in chat", self.refused("ask", CID, "design"))
        self.assertIn("hasn't agreed", self.refused("phase", CID, "sprint"))
        self.assertIn("the user's own words", self.refused("phase", CID, "sprint", "--agreed", " "))
        p.run("phase", CID, "sprint", "--agreed", "yes, go ahead")
        self.assertIn("AGREED` ", (p.change() / "ledger.md").read_text())
        self.assertIn("Agreed", p.record().read_text().split("## 1.")[0])
        self.assertEqual(p.state()["approval"]["status"], "agreed")
        self.assertFalse((p.change() / "approvals").exists())
        commit(p)
        p.run("sprint-start", CID, "1")
        built(p, backlog=TICKED)
        out = p.run("ask", CID, "sprint", "1").stdout
        for text in ("and with it the design", "agreed in chat on", "added AUTH-01", "New dependencies or services: none", "sprint 1: S1 (M",
                     "a person reads the code of S1 (M)"):
            self.assertIn(text, out)
        said = sign(p, "sprint", "1").stdout
        self.assertIn("1 design file(s) are locked", said)
        self.assertIn("docs/design/ shows this design now", said)
        s = json.loads((p.change() / "approvals/001-sprint.json").read_text())
        self.assertEqual((list(s["design"]["lock"]), s["sprint"]["n"]), (["record"], 1))
        self.assertIn("reviews/design-r1-accreditation.md", s["files"])
        self.assertEqual(p.state()["approval"]["status"], "approved")
        p.run("audit", "--allow-unsigned")
        p.run("phase", CID, "retro")
        p.write(f"{C}/retro.md", RETRO)
        commit(p)
        p.run("archive", CID)
        p.run("audit", "--allow-unsigned")

    def test_what_needs_the_full_track(self) -> None:
        p = self.p
        two = BACKLOG.replace("| 1 | Idle sessions expire | S1 | 3 |", "| 1 | Idle sessions expire | S1 | 3 |\n| 2 | More | S2 | 2 |").replace(
            "\n## Sprint Plan", "\n#### S2 - As a user, I want x\n- **Design**: Build\n- **Priority**: Must\n- **Points**: 2\n- **Type**: chore\n- [ ] T2.1 x - files: src/session.py\n\n## Sprint Plan")
        self.p.write(f"{C}/backlog.md", two)
        self.assertIn("more than one sprint", self.refused("phase", CID, "sprint", "--agreed", "yes"))
        p.write(f"{C}/backlog.md", BACKLOG)
        six = LITE[6]
        for sections, why in (({6: six.replace("payments: no", "payments: yes")}, "it touches login"),
                              ({4: "| ID | Question | Affects | Class | Answer |\n|---|---|---|---|---|\n| U1 | Fast enough? | AUTH-01 | spike | spike-speed answers it |\n"},
                               "U1 needs a spike")):
            with self.subTest(why):
                p.edit(lambda st: st.update(phase="propose"))
                record(p, sections={**SECTIONS, **sections})
                if 4 in sections:
                    self.assertIn("unknown U1: names no spike", self.refused("phase", CID, "accredit"))
                    plan(p, roadmap(milestone("m1", row("spike-speed", gives="Spike: is it fast enough?"), row(CID, "spike-speed"))))
                    self.assertIn("waits for spike-speed, which isn't archived yet", self.refused("phase", CID, "accredit"))
                    continue
                self.assertIn(why, self.refused("phase", CID, "accredit"))

    def test_the_need_for_full_is_said_before_the_review(self) -> None:
        """Said only with the go-ahead, it cost two reviews and a plan, and all of it again on full (trial T4)."""
        p, yes = self.p, {6: LITE[6].replace("payments: no", "payments: yes")}
        p.edit(lambda st: st.update(phase="propose"))
        record(p, sections={**SECTIONS, **yes})
        for args in (("check", CID, "design"), ("check", CID, "design", "--prepare-review"), ("phase", CID, "accredit")):
            r = p.run(*args, ok=False)
            self.assertIn(f"it touches login, secrets, personal data or payments: tell the user, then `set {CID} track full`", r.stdout + r.stderr)
        costly = {6: "### D1: x\n- Why: y\n- Decided by: Ravi\n- Costly to reverse: yes\n\n" + LITE[6]}
        record(p, sections={**SECTIONS, **costly})
        self.assertIn("lite isn't enough, because D1 is costly to reverse", p.run("check", CID, "design", ok=False).stdout)
        record(p, sections=SECTIONS)
        p.run("phase", CID, "accredit")
        reviews(p)
        p.run("phase", CID, "scrum")
        record(p, sections={**SECTIONS, **yes})                      # changed later: no new review round, and no go-ahead
        out = self.refused("check", CID, "design", "--prepare-review")
        self.assertEqual(out.count("lite isn't enough"), 1, out)
        self.assertIn("section 6 doesn't say", self.refused("phase", CID, "sprint", "--agreed", "yes"))

    def test_a_full_change_is_not_agreed_in_chat(self) -> None:
        self.p.edit(lambda st: st.update(track="full"))
        self.assertIn("is for lite code changes", self.refused("phase", CID, "sprint", "--agreed", "yes"))

    def test_weaker_items_and_early_code_are_accepted_by_name(self) -> None:
        p = self.p
        record(p, sections={8: CHANGES.replace("30 minutes after", "60 minutes after")})
        p.run("ledger", CID, "--kind", "fix", "--ref", "AUTH-01, AUTH-01.1", "the user wants it so")
        reviews(p, mark="weaker")
        p.write("src/session.py", "early = 1\n")
        commit(p)
        out = self.refused("phase", CID, "sprint", "--agreed", "yes")
        self.assertIn('--accept "weaker:AUTH-01"', out)
        self.assertIn("early-code:all", out)
        p.run("phase", CID, "sprint", "--agreed", "yes", "--accept", "weaker:AUTH-01", "an hour is fine", "--accept", "early-code:all", "keep it")
        said = (p.change() / "ledger.md").read_text()
        self.assertIn('[weaker "AUTH-01" because "an hour is fine"]', said)
        self.assertIn(": keep it]", said)
        commit(p)
        p.run("sprint-start", CID, "1")
        built(p, backlog=TICKED)
        self.assertIn("accepted as weaker: AUTH-01 - an hour is fine", p.run("ask", CID, "sprint", "1").stdout)

    def test_the_agreement_cannot_be_edited(self) -> None:
        p = ready(agreed)
        self.addCleanup(p.cleanup)
        p.run("audit", "--allow-unsigned")
        good = p.state()
        for change in (lambda st: st["approval"]["lock"].update(record="0"), lambda st: st["approval"].update(appetite=3),
                       lambda st: st["point"].update(on_main=True), lambda st: st["approval"].update(source="L-009")):
            p.edit(lambda st, change=change: (st.clear(), st.update(json.loads(json.dumps(good))), change(st)))
            self.assertIn("the agreement differs", p.run("audit", "--allow-unsigned", ok=False).stdout)
        p.edit(lambda st: (st.clear(), st.update(good), st.update(approval=None)))
        self.assertIn("hasn't agreed", p.run("sprint-start", CID, "1", ok=False).stdout)

    def test_a_rejected_design_is_amended_and_agreed_again(self) -> None:
        p = ready(agreed)
        self.addCleanup(p.cleanup)
        p.run("sprint-start", CID, "1")
        built(p, backlog=TICKED)
        sign(p, "sprint", "1", reject="wrong", wrong="design")
        p.run("amend", CID, "--reason", "20")
        record(p, sections={8: CHANGES.replace("30 minutes after", "20 minutes after")})
        p.run("phase", CID, "accredit")
        reviews(p)
        p.run("phase", CID, "scrum")
        p.run("phase", CID, "sprint", "--agreed", "better")
        commit(p)
        p.run("sprint-start", CID, "1")
        built(p, backlog=TICKED)
        sign(p, "sprint", "1")
        p.run("audit", "--allow-unsigned")

    def test_any_new_agreement_reopens_the_signed_sprint(self) -> None:
        p = ready(agreed)
        self.addCleanup(p.cleanup)
        p.run("sprint-start", CID, "1")
        built(p, backlog=TICKED)
        sign(p, "sprint", "1")
        p.run("cr", "add", CID, "--title", "t", "--by", "PM")
        sign(p, "request", "CR-001", "--outcome", "amend", "--reason", "r")
        p.run("amend", CID, "--reason", "x", "--cr", "CR-001")
        record(p, sections={**SECTIONS, 5: "The smallest change that works, in one file.\n"})
        p.run("phase", CID, "accredit")
        reviews(p)
        p.run("phase", CID, "scrum")
        out = p.run("phase", CID, "sprint", "--agreed", "fine").stdout
        self.assertIn("sprint 1 is REOPENED: the design changed", out)
        commit(p)
        p.run("audit", "--allow-unsigned")
        p.run("sprint-start", CID, "1")
        built(p, backlog=TICKED)
        sign(p, "sprint", "1")
        p.run("audit", "--allow-unsigned")


if __name__ == "__main__":
    unittest.main()

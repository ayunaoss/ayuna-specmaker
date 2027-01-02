"""Change control: requests, amendments and their limit, reopened sprints, tracks, the plan and early code.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    BACKLOG,
    CHANGES,
    Project,
    approved,
    built,
    commit,
    design,
    forget,
    ready,
    record,
    reviews,
    sign,
    start,
)

CID = "session-expiry"
C = f"specmaker/changes/{CID}"


def to_scrum(p: Project) -> None:
    start(p)
    p.run("new", CID)
    design(p)
    p.run("phase", CID, "accredit")
    reviews(p)
    p.run("phase", CID, "scrum")
    p.write(f"{C}/backlog.md", BACKLOG)
    commit(p)


def to_sprint(p: Project) -> None:
    start(p)
    p.run("new", CID)
    approved(p)


def one_signed(p: Project) -> None:
    to_sprint(p)
    p.run("sprint-start", CID, "1")
    built(p)
    sign(p, "sprint", "1")


def redesign(p: Project, minutes: int, **more: object) -> str:
    """Edit AUTH-01 after `amend`, have it reviewed, and approve it again."""
    record(p, sections={8: CHANGES.replace("30 minutes after", f"{minutes} minutes after")})
    p.run("phase", CID, "accredit")
    reviews(p)
    p.run("phase", CID, "scrum")
    out = sign(p, "design").stdout
    p.run("phase", CID, "sprint")
    commit(p)
    return out


def request(p: Project, title: str = "t", *more: str, outcome: str = "amend") -> str:
    p.run("cr", "add", CID, "--title", title, "--by", "PM", *more)
    cid = max(p.state()["requests"])
    sign(p, "request", cid, "--outcome", outcome, "--reason", "r")
    return cid


class Base(unittest.TestCase):
    from_here = staticmethod(to_sprint)

    def setUp(self) -> None:
        self.p = ready(type(self).from_here)

    def tearDown(self) -> None:
        self.p.cleanup()

    def refused(self, *args: str) -> str:
        r = self.p.run(*args, ok=False)
        self.assertNotIn("Traceback", r.stderr)
        return r.stdout + r.stderr


class Requests(Base):
    def test_freeze_and_blocker(self) -> None:
        p = self.p
        p.run("sprint-start", CID, "1")
        out = p.run("cr", "add", CID, "--title", "Make the timeout configurable", "--by", "Support").stdout
        self.assertIn("CR-001 recorded as PARKED", out)
        self.assertTrue((p.change() / "requests/CR-001.md").is_file())
        self.assertIn("freeze", p.run("status", CID).stdout)
        self.assertIn("can only be rejected or deferred now", self.refused("ask", CID, "request", "CR-001", "--outcome", "amend", "--reason", "x"))
        self.assertIn("--reason", self.refused("ask", CID, "request", "CR-001", "--outcome", "defer"))
        sign(p, "request", "CR-001", "--outcome", "defer", "--reason", "new scope")
        self.assertEqual(p.state()["requests"]["CR-001"]["status"], "deferred")
        self.assertIn("already 'deferred'", self.refused("ask", CID, "request", "cr-001", "--outcome", "reject", "--reason", "x"))
        self.assertIn("unknown request CR-009", self.refused("ask", CID, "request", "CR-009", "--outcome", "reject", "--reason", "x"))
        self.assertIn("names the accepted request", self.refused("amend", CID, "--reason", "x"))
        built(p)
        cid = request(p, "15 minutes, by policy", "--blocker")
        self.assertIn("S1 (S1: active)", p.run("impact", CID, "--reqs", "AUTH-01").stdout)
        p.run("amend", CID, "--reason", "policy", "--cr", cid, "--to", "ideate")
        st = p.state()
        self.assertEqual((st["phase"], st["requests"][cid]["status"], st["sprints"]["1"]["status"]), ("ideate", "applying", "interrupted"))
        self.assertEqual(st["sprints"]["1"]["carried"], ["src/session.py", "tests/test_session.py"])
        reviews(p)
        p.run("phase", CID, "propose")
        redesign(p, 15)
        self.assertEqual(p.state()["requests"][cid]["status"], "applied")
        self.assertIn("AUTH-01", p.run("impact", CID).stdout)
        # the interrupted sprint goes on: what it built is its own, not early code
        p.run("sprint-start", CID, "1")
        s = p.state()["sprints"]["1"]
        self.assertEqual((s["run"], s["early"], s["carried"]), (2, {}, ["src/session.py", "tests/test_session.py"]))
        built(p)
        sign(p, "sprint", "1")
        p.run("audit", "--allow-unsigned")

    def test_parked_requests_are_decided_before_the_next_sprint(self) -> None:
        self.p.run("cr", "add", CID, "--title", "a", "--by", "PM")
        self.p.run("cr", "add", CID, "--title", "b", "--by", "PM")
        self.assertIn("decide the parked request(s) CR-001, CR-002 first", self.refused("sprint-start", CID, "1"))
        sign(self.p, "request", "CR-001", "CR-002", "--outcome", "defer", "--reason", "later")     # both in one decision
        self.assertEqual({r["status"] for r in self.p.state()["requests"].values()}, {"deferred"})
        self.assertEqual(len(list((self.p.change() / "approvals").glob("*.json"))), 2)
        self.p.run("sprint-start", CID, "1")

    def test_an_accepted_request_must_be_applied(self) -> None:
        request(self.p)
        self.assertIn("must be applied first", self.refused("sprint-start", CID, "1"))
        self.assertIn("CR-002 is unknown", self.refused("amend", CID, "--reason", "x", "--cr", "CR-002"))

    def test_a_rejected_decision_leaves_the_request_parked(self) -> None:
        self.p.run("cr", "add", CID, "--title", "a", "--by", "PM")
        sign(self.p, "request", "CR-001", "--outcome", "defer", "--reason", "later", reject="not yet")
        self.assertEqual(self.p.state()["requests"]["CR-001"]["status"], "parked")
        self.p.run("audit", "--allow-unsigned")


class Amendments(Base):
    from_here = staticmethod(one_signed)

    def test_a_changed_requirement_reopens_the_sprint(self) -> None:
        p = self.p
        self.assertIn("not ahead of", self.refused("phase", CID, "sprint"))
        p.run("amend", CID, "--reason", "20", "--cr", request(p))
        self.assertEqual(p.state()["sprints"]["1"]["status"], "signed-off")
        self.assertIn("phase", self.refused("ask", CID, "design"))
        out = redesign(p, 20)
        self.assertIn("sprint 1 is REOPENED: AUTH-01 changed", out)
        s = p.state()["sprints"]["1"]
        self.assertEqual((s["status"], s["by"], s["reopen_scenarios"]), ("reopened", None, ["AUTH-01.1", "AUTH-01.2"]))
        self.assertIn("- [ ] T1.1", (p.change() / "backlog.md").read_text())
        self.assertIn("is not signed (it is reopened)", self.refused("phase", CID, "retro"))
        old = (p.change() / "reviews/sprint-01-gates.json").read_bytes()
        p.run("sprint-start", CID, "1")
        self.assertIn("reviews/sprint-01-run2-verification.md: missing", self.refused("ask", CID, "sprint", "1"))
        built(p)
        sign(p, "sprint", "1")
        self.assertEqual((p.change() / "reviews/sprint-01-gates.json").read_bytes(), old)      # evidence is never written over
        self.assertTrue((p.change() / "reviews/sprint-01-run2-gates.json").is_file())
        p.run("audit", "--allow-unsigned")
        p.run("phase", CID, "retro")

    def test_a_design_that_changes_no_covered_requirement_reopens_nothing(self) -> None:
        p = self.p
        p.run("amend", CID, "--reason", "risk", "--cr", request(p))
        record(p, sections={4: "### Unknowns\nNone - the code was read before writing this.\n\n### Risks\nClock skew, and daylight saving.\n"})
        p.run("phase", CID, "accredit")
        reviews(p)
        p.run("phase", CID, "scrum")
        self.assertNotIn("REOPENED", sign(p, "design").stdout)
        self.assertEqual(p.state()["sprints"]["1"]["status"], "signed-off")
        p.run("phase", CID, "sprint")
        commit(p)
        p.run("audit", "--allow-unsigned")
        p.run("phase", CID, "retro")

    def test_a_forged_state_cannot_skip_the_reopening(self) -> None:
        p = self.p
        before = p.state()["sprints"]
        p.run("amend", CID, "--reason", "20", "--cr", request(p))
        redesign(p, 20)
        p.edit(lambda st: st.update(sprints=before))
        self.assertIn("AUTH-01 changed after sprint 1", self.refused("audit", "--allow-unsigned"))
        self.assertIn("AUTH-01 changed after sprint 1", self.refused("phase", CID, "retro"))

    def test_a_wording_fix_reopens_nothing(self) -> None:
        p, f = self.p, self.p.record()
        self.assertIn("is for a design whose text was edited after it was approved", self.refused("check", CID, "design", "--prepare-review", "--wording-only"))
        f.write_text(f.read_text().replace("last authenticated request", "most recent authenticated request"))
        self.assertIn("THE DESIGN CHANGED", p.run("status", CID).stdout)
        self.assertIn("--wording-only for a pure wording fix", self.refused("ask", CID, "design"))
        reviews(p, wording=True)
        self.assertFalse(list(p.change().glob("reviews/accredit-r3-critic.md")))            # consistency alone
        out = sign(p, "design", "--wording-only").stdout
        self.assertNotIn("REOPENED", out)
        p.run("audit", "--allow-unsigned")
        p.run("phase", CID, "retro")

    def test_what_is_no_wording_fix(self) -> None:
        p, f = self.p, self.p.record()
        good = f.read_text()
        f.write_text(good.replace("[AUTH-01.2]", "[AUTH-01.3]"))
        reviews(p, wording=True)
        out = self.refused("ask", CID, "design", "--wording-only")
        self.assertIn("AUTH-01.2 (gone)", out)
        f.write_text(good.replace("30 minutes after", "40 minutes after"))
        for mark in ("weaker", "stronger"):
            for x in p.change().glob("reviews/accredit-r[34]-*"):
                x.unlink()
            forget(p)
            reviews(p, mark=mark, wording=True)
            self.assertIn(f"as {mark}, so this is no wording fix", self.refused("ask", CID, "design", "--wording-only"))

    def test_the_limit_needs_a_signed_permit(self) -> None:
        p = self.p
        self.assertIn("no permit is needed", self.refused("ask", CID, "amend", "--over-budget", "--reason", "x"))
        for minutes in (20, 25, 35):
            p.run("amend", CID, "--reason", "1", "--cr", request(p))
            redesign(p, minutes)
        cid = request(p)
        self.assertIn("3 amendments are the limit", self.refused("amend", CID, "--reason", "2", "--cr", cid))
        sign(p, "amend", "--over-budget", "--reason", "regulator")
        p.run("amend", CID, "--reason", "4", "--cr", cid)
        p.run("audit", "--allow-unsigned")
        self.assertEqual(len(p.state()["amendments"][-1]["permits"]), 1)
        p.edit(lambda st: st["amendments"][-1].update(permits=[]))
        self.assertIn("amendment 4 is over the limit of 3", self.refused("audit", "--allow-unsigned"))


class Rejections(Base):
    def test_a_sprint_rejected_for_its_design_allows_one_amendment(self) -> None:
        p = self.p
        p.run("sprint-start", CID, "1")
        built(p)
        sign(p, "sprint", "1", reject="wrong screen", wrong="code")
        self.assertIn("names the accepted request", self.refused("amend", CID, "--reason", "x"))
        built(p, code={"src/session.py": "x = 2  # AUTH-01.1\n"})                  # new code and new evidence: nothing was frozen
        p.run("audit", "--allow-unsigned")
        sign(p, "sprint", "1", reject="wrong idea", wrong="design")
        self.assertEqual(p.state()["sprints"]["1"]["status"], "active")
        p.run("amend", CID, "--reason", "x")
        p.run("audit", "--allow-unsigned")
        redesign(p, 20)
        self.assertIn("names the accepted request", self.refused("amend", CID, "--reason", "again"))


class Tracks(unittest.TestCase):
    """The phase follows the track: the full one opens with ideate, and lite has none."""

    def setUp(self) -> None:
        self.p = Project()
        start(self.p)

    def tearDown(self) -> None:
        self.p.cleanup()

    def test_phase_follows_the_track(self) -> None:
        p = self.p
        p.run("new", "x", "--track", "lite")
        self.assertIn("phase propose -> ideate", p.run("set", "x", "track", "full").stdout)
        self.assertEqual((p.state("x")["track"], p.state("x")["phase"]), ("full", "ideate"))
        self.assertIn("phase ideate -> propose", p.run("set", "x", "track", "lite").stdout)
        p.run("set", "x", "track", "full")
        record(p, "x", {6: "", 7: "", 8: ""})
        reviews(p, "x")
        p.run("phase", "x", "propose")
        p.run("set", "x", "track", "lite")
        self.assertNotIn("->", p.run("set", "x", "track", "full").stdout)      # ideate was finished once
        self.assertEqual(p.state("x")["phase"], "propose")

    def test_what_can_be_set(self) -> None:
        p = self.p
        p.run("new", "x", "--track", "lite")
        for key, value, why in (("kind", "x", "kind must be"), ("preset", "x", "preset must be"), ("appetite", "0", "whole number"),
                                ("appetite", "2 sprints", "whole number"), ("mode", "x", "mode must be"), ("epic", "x", "settable keys"),
                                ("docs_only", "true", "settable keys"), ("depends_on", "x", "settable keys")):
            self.assertIn(why, p.run("set", "x", key, value, ok=False).stderr, (key, value))
        p.run("set", "x", "preset", "deep")
        self.assertIn("a change may only get a stronger review", p.run("set", "x", "preset", "wrong", ok=False).stderr)
        p.run("new", "y")
        self.assertIn("stronger review", p.run("set", "y", "preset", "quick", ok=False).stderr)

    def test_track_and_kind_are_fixed_once_approved(self) -> None:
        p = ready(to_sprint)
        self.addCleanup(p.cleanup)
        self.assertIn("`amend` first", p.run("set", CID, "track", "lite", ok=False).stderr)
        self.assertIn("`amend` first", p.run("set", CID, "kind", "docs", ok=False).stderr)


class Plan(Base):
    """Implementation starts only with a complete plan that a person approved, and without code ahead of it."""

    from_here = staticmethod(to_scrum)

    def test_the_tree_is_complete(self) -> None:
        bl = self.p.change() / "backlog.md"
        bl.write_text(BACKLOG.replace("## Sprint Plan", "## E2 - Empty epic\n\n### F9 - Empty feature\n\n## Sprint Plan"))
        self.assertIn("feature F9 (Empty feature) has no stories", self.refused("check", CID, "backlog"))
        self.assertIn("feature F9", self.refused("ask", CID, "design"))

    def test_the_plan_is_signed_with_the_design_and_later_alone(self) -> None:
        p = self.p
        self.assertIn("the design is not approved", self.refused("phase", CID, "sprint"))
        out = p.run("ask", CID, "design").stdout
        for text in ("new or changed: design, plan, appetite", "sprint 1: S1 (M, 2 file(s))", "appetite: at most 3 sprint(s)",
                     "added AUTH-01", "New dependencies or services: none", "preset standard, 5 report(s)", "quality gate: project.md/test"):
            self.assertIn(text, out)
        sign(p, "design")
        p.run("phase", CID, "sprint")
        bl = p.change() / "backlog.md"
        bl.write_text(BACKLOG.replace("- [ ] T1.1", "- [x] T1.1"))              # progress is no change of the plan
        self.assertIn("nothing changed since it was approved", self.refused("ask", CID, "design"))
        p.run("sprint-start", CID, "1")
        bl.write_text(BACKLOG.replace("- **Points**: 3", "- **Points**: 2").replace("| 3 |", "| 2 |"))
        self.assertIn("the plan changed after it was approved", self.refused("sprint-start", CID, "1"))
        out = p.run("ask", CID, "design").stdout
        self.assertIn("new or changed: plan\n", out)
        self.assertNotIn("New dependencies", out)
        sign(p, "design")
        p.run("sprint-start", CID, "1")
        p.run("audit", "--allow-unsigned")
        p.run("set", CID, "appetite", "2")
        self.assertIn("2 sprint(s) instead of the 3", self.refused("sprint-start", CID, "1"))
        self.assertIn("new or changed: appetite\n", p.run("ask", CID, "design").stdout)
        self.assertIn("2 sprint(s) instead of the 3", self.refused("audit", "--allow-unsigned"))

    def test_a_rejected_plan_change_leaves_the_old_one_in_force(self) -> None:
        p = self.p
        sign(p, "design")
        p.run("phase", CID, "sprint")
        p.run("set", CID, "appetite", "2")
        sign(p, "design", reject="no", wrong="plan")
        self.assertIn("instead of the 3", self.refused("sprint-start", CID, "1"))
        p.run("set", CID, "appetite", "3")
        p.run("sprint-start", CID, "1")

    def test_a_moved_bar_is_shown(self) -> None:
        p = self.p
        sign(p, "design")
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- test: `", "- unit: `"))
        p.run("phase", CID, "sprint")
        p.run("set", CID, "appetite", "2")
        out = p.run("ask", CID, "design").stdout
        self.assertIn("quality gate removed or replaced: project.md/test", out)
        self.assertIn("quality gate now: project.md/unit", out)

    def test_code_from_before_the_approval_is_listed_and_covered(self) -> None:
        p = self.p
        p.write("src/session.py", "early = 1\n")
        commit(p)
        early = ("--accept", "early-code:all", "it was there, and we keep it")
        self.assertIn("`ask session-expiry design --accept early-code:all", self.refused("ask", CID, "design"))
        self.assertIn("early code, built before this approval: src/session.py", p.run("ask", CID, "design", *early).stdout)
        sign(p, "design", *early)
        self.assertEqual(list(p.state()["approval"]["early"]), ["src/session.py"])
        p.run("phase", CID, "sprint")
        commit(p)
        p.run("sprint-start", CID, "1")

    def test_code_from_between_approval_and_sprint_is_refused(self) -> None:
        p = self.p
        sign(p, "design")
        p.run("phase", CID, "sprint")
        p.write("src/session.py", "early = 1\n")
        commit(p)
        self.assertIn("src/session.py", self.refused("sprint-start", CID, "1"))
        self.assertIn("early-code:<name>", self.refused("sprint-start", CID, "1", "--accept", "gap:x", "r"))
        p.run("sprint-start", CID, "1", "--accept", "early-code:all", "a spike that we keep")
        s = p.state()["sprints"]["1"]
        self.assertEqual(list(s["early"]), ["src/session.py"])
        self.assertIn("a spike that we keep", (p.change() / "ledger.md").read_text())
        built(p)
        out = p.run("ask", CID, "sprint", "1").stdout
        self.assertIn("code that was there before this sprint: src/session.py", out)
        commit(p)
        p.run("sign", CID, "--approve", "--by", "Ravi", "--code-read")
        said = json.loads((p.change() / "approvals/002-sprint.json").read_text())
        self.assertEqual((list(said["sprint"]["early"]), sorted(said["code"])), (["src/session.py"], ["src/session.py", "tests/test_session.py"]))


if __name__ == "__main__":
    unittest.main()

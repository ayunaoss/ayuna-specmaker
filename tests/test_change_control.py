"""Change control: change requests, amendments, tracks and the plan before a sprint.

Run: python3 -m unittest discover -s tests -v   (or: python3 -m unittest tests.<module>)
"""

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (  # noqa: E402
    SCRIPT, HLD, BACKLOG, SPRINT, VERIFIED, Project, chat_gates, set_gates, design, reviews,
)
from specmaker_core import backlog, workspace  # noqa: E402


class ChangeRequests(unittest.TestCase):
    """Intake, sprint freeze, batched decisions, impact, rewind with backup, amend, reopen on re-approval."""

    def setUp(self) -> None:
        self.p = p = Project()
        p.run("init")
        chat_gates(p)
        set_gates(p)
        pm = p.tmp / "specmaker/project.md"
        text = pm.read_text()
        self.assertIn("- Sprint freeze: on", text)  # template default
        pm.write_text(text.replace("- Max amendments per change: 3", "- Max amendments per change: 2"))
        p.run("new", "session-expiry")
        design(p)
        p.run("phase", "session-expiry", "propose")
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi")
        p.run("phase", "session-expiry", "scrum")
        p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG)
        p.run("approve-plan", "session-expiry", "--by", "Ravi")
        p.run("phase", "session-expiry", "sprint")
        p.write("src/app.py", "print('hi')\n")
        p.sh("git add -A && git commit -qm base")
        p.run("sprint-start", "session-expiry", "1")
        p.write("specmaker/changes/session-expiry/sprints/sprint-01.md", SPRINT)
        p.write("src/session.py", "def idle_ok(m):\n    return m < 30\n")
        p.write("tests/test_session.py", "# covers: AUTH-01.1\n# covers: AUTH-01.2\ndef test_x():\n    pass\n")
        bl = p.change() / "backlog.md"
        bl.write_text(bl.read_text().replace("- [ ] T1.1", "- [x] T1.1").replace("- [ ] T1.2", "- [x] T1.2"))
        p.sh("git add -A && git commit -qm build")

    def tearDown(self) -> None:
        self.p.cleanup()

    def test_freeze_batching_rewind_amend_reopen(self) -> None:
        p, cid = self.p, "session-expiry"
        # intake during the sprint: parked, nothing else changes
        out = p.run("cr", "add", cid, "--title", "Make idle timeout configurable", "--by", "Support").stdout
        self.assertIn("CR-001 recorded as PARKED", out)
        self.assertTrue((p.change() / "requests/CR-001.md").is_file())
        self.assertIn("freeze", p.run("status", cid).stdout)
        # freeze: a non-blocker cannot be accepted mid-sprint, but can be rejected or deferred
        r = p.run("cr", "decide", cid, "CR-001", "--outcome", "amend", "--reason", "x", "--by", "Ravi", ok=False)
        self.assertIn("sprint freeze", r.stderr)
        p.run("cr", "add", cid, "--title", "Dark mode", "--by", "Marketing")
        p.run("cr", "decide", cid, "CR-002", "--outcome", "defer", "--reason", "new scope", "--by", "Ravi")
        # blocker: allowed through the freeze
        p.run("cr", "add", cid, "--title", "Idle limit must be 15 minutes (policy)", "--by", "Security", "--blocker")
        self.assertIn("CR-003", p.run("status", cid).stdout + p.run("cr", "list", cid).stdout)
        p.run("cr", "decide", cid, "CR-003", "--outcome", "amend", "--reason", "policy", "--by", "Ravi")
        # amend refuses the frozen non-blocker and requires --cr
        p.run("amend", cid, "--reason", "x", ok=False)
        # impact before editing: name the requirement
        imp = p.run("impact", cid, "--reqs", "AUTH-01").stdout
        self.assertIn("S1 (S1: active)", imp)
        self.assertIn("tests/test_session.py", imp)
        # uncommitted experiment, then rewind the whole sprint (backup + new commit)
        p.write("src/session.py", "def idle_ok(m):\n    return m < 15  # wip\n")
        head_before = p.sh("git rev-parse HEAD").strip()
        out = p.run("rewind", cid, "--to", "sprint", "--cr", "CR-003", "--by", "Ravi").stdout
        self.assertIn("Backup branch", out)
        self.assertFalse((p.tmp / "src/session.py").exists())          # added in sprint 1 -> removed
        self.assertTrue((p.tmp / "src/app.py").exists())                # before sprint 1 -> kept
        self.assertIn("specmaker-backup/session-expiry/", p.sh("git branch --list 'specmaker-backup/*'"))
        self.assertIn("rewind", p.sh("git log -1 --format=%s"))
        self.assertEqual(p.sh(f"git rev-parse HEAD~1").strip(), head_before)   # history not rewritten
        self.assertIn("- [ ] T1.1", (p.change() / "backlog.md").read_text())   # tasks unticked
        self.assertEqual(p.state()["sprints"]["1"]["status"], "rewound")
        self.assertTrue((p.change() / "ledger.md").read_text().count("REWIND"))
        # amend back to ideate for the blocker; budget counts it
        p.run("amend", cid, "--reason", "security policy", "--cr", "CR-003", "--to", "ideate")
        st = p.state()
        self.assertEqual(st["phase"], "ideate")
        self.assertEqual(st["requests"]["CR-003"]["status"], "applying")
        # parked CR-001 blocks retro later; decide it at the boundary
        p.run("cr", "decide", cid, "CR-001", "--outcome", "reject", "--reason", "not needed for G1", "--by", "Ravi")
        # redesign: change AUTH-01 to 15 minutes, re-approve
        spec = p.change() / "specs/identity/session/spec.md"
        spec.write_text(spec.read_text().replace("30 minutes", "15 minutes"))
        p.run("phase", cid, "propose")
        p.run("phase", cid, "accredit")
        r = p.run("accredit", cid, "--verdict", "approved", "--by", "Ravi", ok=False)
        self.assertIn("needs a new report", r.stdout)          # old reviews do not count after an amendment
        reviews(p, rnd=2)
        p.run("accredit", cid, "--verdict", "approved", "--by", "Ravi")
        st = p.state()
        self.assertEqual(st["requests"]["CR-003"]["status"], "applied")
        self.assertEqual(st["accreditation"]["changed_requirements"], ["AUTH-01"])
        self.assertIn("AUTH-01", p.run("impact", cid).stdout)  # default basis: last approved design

    def test_reopen_signed_off_sprint_and_budget(self) -> None:
        p, cid = self.p, "session-expiry"
        p.run("gates", cid, "1")
        p.write("specmaker/changes/session-expiry/reviews/sprint-01-verification.md", VERIFIED)
        p.run("signoff", cid, "1", "--by", "Ravi")
        # boundary: non-blocker requests can now be accepted
        p.run("cr", "add", cid, "--title", "Idle limit 20 minutes", "--by", "Product")
        p.run("cr", "decide", cid, "CR-001", "--outcome", "amend", "--reason", "agreed at review", "--by", "Ravi")
        p.run("amend", cid, "--reason", "idle 20", "--cr", "CR-001")
        spec = p.change() / "specs/identity/session/spec.md"
        spec.write_text(spec.read_text().replace("30 minutes", "20 minutes"))
        p.run("phase", cid, "accredit")
        reviews(p, rnd=2)
        out = p.run("accredit", cid, "--verdict", "approved", "--by", "Ravi").stdout
        self.assertIn("sprint 1 REOPENED", out)
        self.assertEqual(p.state()["sprints"]["1"]["status"], "reopened")
        # re-running the sprint needs fresh evidence
        p.run("phase", cid, "scrum")
        p.run("approve-plan", cid, "--by", "Ravi")
        p.run("phase", cid, "sprint")
        p.run("sprint-start", cid, "1")
        r = p.run("signoff", cid, "1", "--by", "Ravi", ok=False)
        self.assertIn("predates", r.stdout)
        # budget: 1 used of 2; two more amendments -> the second is refused without --over-budget
        for k in (2, 3):
            p.run("cr", "add", cid, "--title", f"tweak {k}", "--by", "Product", "--blocker")
            p.run("cr", "decide", cid, f"CR-00{k}", "--outcome", "amend", "--reason", "r", "--by", "Ravi")
        p.run("amend", cid, "--reason", "t2", "--cr", "CR-002")
        p.run("phase", cid, "accredit")
        reviews(p, rnd=3)
        p.run("accredit", cid, "--verdict", "approved", "--by", "Ravi")
        p.run("phase", cid, "scrum")
        r = p.run("amend", cid, "--reason", "t3", "--cr", "CR-003", ok=False)
        self.assertIn("budget", r.stderr)
        p.run("amend", cid, "--reason", "t3", "--cr", "CR-003", "--over-budget", "regulator deadline", "--by", "Ravi")
        self.assertEqual(p.state()["amendments"][-1]["approved"]["by"], "Ravi")


class ChangeControlGaps(unittest.TestCase):
    def setUp(self) -> None:
        self.p = p = Project()
        p.run("init")
        chat_gates(p)
        set_gates(p)
        p.run("new", "session-expiry")
        design(p)
        p.run("phase", "session-expiry", "propose")
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi")
        p.run("phase", "session-expiry", "scrum")
        p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG)
        p.run("approve-plan", "session-expiry", "--by", "Ravi")
        p.run("phase", "session-expiry", "sprint")
        p.sh("git add -A && git commit -qm base")

    def tearDown(self) -> None:
        self.p.cleanup()

    def test_parked_requests_block_next_sprint(self) -> None:
        p, cid = self.p, "session-expiry"
        p.run("cr", "add", cid, "--title", "nice to have", "--by", "PM")
        self.assertIn("must be triaged first", p.run("sprint-start", cid, "1", ok=False).stderr)
        p.run("cr", "decide", cid, "CR-001", "--outcome", "defer", "--reason", "later", "--by", "Ravi")
        p.run("sprint-start", cid, "1")

    def test_wording_only_amend(self) -> None:
        p, cid = self.p, "session-expiry"
        self.assertIn("--cr", p.run("amend", cid, "--reason", "typo", ok=False).stderr)
        p.run("amend", cid, "--reason", "typo in AUTH-01", "--wording-only", "--by", "Ravi")
        spec = p.change() / "specs/identity/session/spec.md"
        spec.write_text(spec.read_text().replace("last authenticated request", "most recent authenticated request"))
        p.run("phase", cid, "accredit")
        out = p.run("accredit", cid, "--verdict", "approved", "--by", "Ravi").stdout  # no fresh review needed
        self.assertIn("wording-only amendment", out)
        # an ID change is not wording-only
        p.run("phase", cid, "scrum")
        p.run("amend", cid, "--reason", "sneaky", "--wording-only", "--by", "Ravi")
        spec.write_text(spec.read_text().replace("[AUTH-01.2]", "[AUTH-01.3]"))
        p.run("phase", cid, "accredit")
        self.assertIn("not a wording-only", p.run("accredit", cid, "--verdict", "approved", "--by", "Ravi", ok=False).stdout)

    def test_budget_with_annotation(self) -> None:
        p, cid = self.p, "session-expiry"
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- Max amendments per change: 3", "- Max amendments per change: 1 (then start over)"))
        p.run("cr", "add", cid, "--title", "a", "--by", "PM", "--blocker")
        p.run("cr", "decide", cid, "CR-001", "--outcome", "amend", "--reason", "r", "--by", "Ravi")
        p.run("amend", cid, "--reason", "first", "--cr", "CR-001")
        p.run("phase", cid, "accredit")
        reviews(p, rnd=2)
        p.run("accredit", cid, "--verdict", "approved", "--by", "Ravi")
        p.run("phase", cid, "scrum")
        p.run("cr", "add", cid, "--title", "b", "--by", "PM", "--blocker")
        p.run("cr", "decide", cid, "CR-002", "--outcome", "amend", "--reason", "r", "--by", "Ravi")
        self.assertIn("budget", p.run("amend", cid, "--reason", "second", "--cr", "CR-002", ok=False).stderr)


class TrackChanges(unittest.TestCase):
    """A change's track can change until accreditation, and its phase follows: the full track opens with
    ideate (the HLD), and the lite track has no ideate phase."""

    def setUp(self) -> None:
        self.p = Project()
        self.p.run("init")
        chat_gates(self.p)

    def tearDown(self) -> None:
        self.p.cleanup()

    def test_phase_follows_the_track(self) -> None:
        p = self.p
        p.run("new", "x", "--track", "lite")
        self.assertIn("phase propose -> ideate", p.run("set", "x", "track", "full").stdout)
        self.assertEqual((p.state("x")["track"], p.state("x")["phase"]), ("full", "ideate"))
        self.assertIn("phase ideate -> propose", p.run("set", "x", "track", "lite").stdout)
        self.assertEqual(p.state("x")["phase"], "propose")
        # an HLD already written: the change stays in propose and the gate checks the HLD
        p.write("specmaker/changes/x/hld.md", HLD)
        self.assertNotIn("->", p.run("set", "x", "track", "full").stdout)
        self.assertEqual(p.state("x")["phase"], "propose")
        self.assertIn("phase", [h["event"] for h in p.state("x")["history"]])

    def test_track_is_fixed_after_accreditation(self) -> None:
        p = self.p
        set_gates(p)
        p.run("new", "session-expiry")
        design(p)
        p.run("phase", "session-expiry", "propose")
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi")
        self.assertIn("cannot change track after accreditation",
                      p.run("set", "session-expiry", "track", "lite", ok=False).stderr)


class PlanBeforeImplementation(unittest.TestCase):
    """Implementation starts only with a complete, human-approved plan and no code written ahead of it."""

    def setUp(self) -> None:
        self.p = p = Project()
        p.run("init")
        chat_gates(p)
        set_gates(p)
        p.write("src/app.py", "print('hi')\n")
        p.sh("git add -A && git commit -qm initial")        # a commit exists, so design approval records a checkpoint
        p.run("new", "session-expiry")
        design(p)
        p.run("phase", "session-expiry", "propose")
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi")
        p.run("phase", "session-expiry", "scrum")
        p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG)

    def tearDown(self) -> None:
        self.p.cleanup()

    def test_tree_must_be_complete(self) -> None:
        p = self.p
        bl = p.change() / "backlog.md"
        bl.write_text(BACKLOG.replace("## Sprint Plan", "## E2 - Empty epic\n\n### F9 - Empty feature\n\n## Sprint Plan"))
        out = p.run("check", "session-expiry", "backlog", ok=False).stdout
        self.assertIn("feature F9 (Empty feature) has no stories", out)
        bl.write_text(BACKLOG.replace("## Sprint Plan", "## E2 - Lonely epic\n\n## Sprint Plan"))
        self.assertIn("epic E2 (Lonely epic) has no features", p.run("check", "session-expiry", "backlog", ok=False).stdout)

    def test_plan_approval_gates_the_sprint(self) -> None:
        p, cid = self.p, "session-expiry"
        r = p.run("phase", cid, "sprint", ok=False)
        self.assertIn("not approved", r.stdout)
        self.assertIn("approve-plan", p.run("status", cid).stdout)
        p.run("approve-plan", cid, "--by", "Ravi")
        p.run("phase", cid, "sprint")
        bl = p.change() / "backlog.md"
        bl.write_text(bl.read_text().replace("- [ ] T1.1", "- [x] T1.1"))   # progress is not a plan change
        p.sh("git add -A && git commit -qm specmaker-only")
        p.run("sprint-start", cid, "1")
        p.run("signoff", cid, "1", "--by", "Ravi", ok=False)          # (incomplete sprint; irrelevant here)
        # adding a story is a plan change: the next sprint start needs a new approval
        st = p.state()
        st["sprints"]["1"]["status"] = "signed-off"                     # simulate sprint 1 done (chat mode)
        (p.change() / "change.json").write_text(json.dumps(st))
        bl.write_text(bl.read_text().replace("## Sprint Plan", "#### S2 - As a user, I want x, so that y\n- **Covers**: AUTH-01.1\n"
                      "- **Points**: 1\n- [ ] T2.1 do - files: src/session.py\n\n## Sprint Plan")
                      .replace("| 1 | Idle sessions expire | S1 | 3 |", "| 1 | Idle sessions expire | S1 | 3 |\n| 2 | more | S2 | 1 |"))
        r = subprocess.run([sys.executable, str(SCRIPT), "sprint-start", cid, "2"], cwd=p.tmp, capture_output=True, text=True)
        self.assertIn("changed since the plan was approved", r.stderr)

    def test_plan_approval_setting_and_lite_default(self) -> None:
        p = self.p
        pm = p.tmp / "specmaker/project.md"
        self.assertIn("- Plan approval: full", pm.read_text())          # template default
        p.run("new", "small", "--track", "lite")
        import importlib.util
        spec = importlib.util.spec_from_file_location("specmaker_mod", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        ws = workspace.Workspace(p.tmp / "specmaker")
        for value, full_needs, lite_needs in [("full", True, False), ("all", True, True), ("off", False, False),
                                              ("nonsense", True, False)]:
            pm.write_text(re.sub(r"(?m)^- Plan approval: .*$", f"- Plan approval: {value}", pm.read_text()))
            self.assertEqual(backlog.plan_required(ws.change("session-expiry")), full_needs, value)
            self.assertEqual(backlog.plan_required(ws.change("small")), lite_needs, value)
        pm.write_text(re.sub(r"(?m)^- Plan approval: .*$", "- Plan approval: off", pm.read_text()))
        p.run("phase", "session-expiry", "sprint")                      # off: no approval needed

    def test_code_written_before_the_sprint_is_refused(self) -> None:
        p, cid = self.p, "session-expiry"
        p.run("approve-plan", cid, "--by", "Ravi")
        p.run("phase", cid, "sprint")
        p.write("src/session.py", "early = True\n")
        p.sh("git add -A && git commit -qm early-work")
        r = subprocess.run([sys.executable, str(SCRIPT), "sprint-start", cid, "1"], cwd=p.tmp, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("src/session.py", r.stderr)
        self.assertIn("design approval", r.stderr)
        p.write("src/other.py", "uncommitted = True\n")                 # uncommitted work counts too
        r = subprocess.run([sys.executable, str(SCRIPT), "sprint-start", cid, "1"], cwd=p.tmp, capture_output=True, text=True)
        self.assertIn("src/other.py", r.stderr)
        p.run("sprint-start", cid, "1", "--accept-prior", "spike code kept on purpose", "--by", "Ravi")
        st = p.state()
        self.assertEqual(sorted(st["accepted_prior"][0]["files"]), ["src/other.py", "src/session.py"])
        self.assertIn("accepted 2 file(s)", (p.change() / "ledger.md").read_text())


if __name__ == "__main__":
    unittest.main()

"""Human gates and signed approvals: SSH signatures, forgery attempts, plan approval.

Run: python3 -m unittest discover -s tests -v   (or: python3 -m unittest tests.<module>)
"""

import json
import os
import shutil
import subprocess
import sys
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (  # noqa: E402
    SCRIPT, BACKLOG, SPRINT, VERIFIED, Project, set_gate_mode, set_gates, design, reviews,
)


class HumanGates(unittest.TestCase):
    """In terminal mode an agent (no TTY) cannot record a verdict; a person at a terminal can."""

    def setUp(self) -> None:
        self.p = Project()
        p = self.p
        p.run("init")
        set_gate_mode(p, "terminal")
        p.run("new", "session-expiry")
        design(p)
        p.run("phase", "session-expiry", "propose")
        p.run("phase", "session-expiry", "accredit")
        reviews(p)

    def tearDown(self) -> None:
        self.p.cleanup()

    def test_refused_without_terminal(self) -> None:
        r = self.p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Alex", ok=False)
        self.assertEqual(r.returncode, 3)
        self.assertIn("interactive terminal", r.stderr)
        self.assertIn("accredit session-expiry --verdict approved", r.stderr)
        self.assertIsNone(self.p.state()["accreditation"])

    def test_accepted_from_terminal(self) -> None:
        import pty
        master, slave = pty.openpty()
        os.write(master, b"Alex Chen\n")
        r = subprocess.run([sys.executable, str(SCRIPT), "accredit", "session-expiry", "--verdict", "approved"],
                           cwd=self.p.tmp, stdin=slave, capture_output=True, text=True, timeout=30)
        os.close(slave)
        os.close(master)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        acc = self.p.state()["accreditation"]
        self.assertEqual((acc["by"], acc["via"]), ("Alex Chen", "terminal"))

    def test_typed_name_must_match(self) -> None:
        import pty
        master, slave = pty.openpty()
        os.write(master, b"Someone Else\n")
        r = subprocess.run([sys.executable, str(SCRIPT), "accredit", "session-expiry", "--verdict", "approved",
                            "--by", "Alex Chen"], cwd=self.p.tmp, stdin=slave, capture_output=True, text=True, timeout=30)
        os.close(slave)
        os.close(master)
        self.assertEqual(r.returncode, 3)
        self.assertIsNone(self.p.state()["accreditation"])


class SignedGates(unittest.TestCase):
    """Signed human gates: SSH signatures bound to what was approved; forgeries are detected."""

    def setUp(self) -> None:
        self.p = p = Project()
        keys = p.tmp.parent / (p.tmp.name + "-keys")
        keys.mkdir()
        self.keys = keys
        for name in ("alex", "rogue"):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(keys / name)], check=True)
        self.signers = keys / "allowed_signers"
        self.env = {**os.environ, "SPECMAKER_ALLOWED_SIGNERS": str(self.signers),
                    "SPECMAKER_SIGNING_KEY": str(keys / "alex")}
        p.run("init")
        set_gates(p)

    def tearDown(self) -> None:
        self.p.cleanup()
        shutil.rmtree(self.keys, ignore_errors=True)

    def s(self, *args: str, ok: bool = True, env: dict = None) -> subprocess.CompletedProcess:
        r = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.p.tmp, capture_output=True, text=True,
                           env=env or self.env)
        self.assertEqual(r.returncode == 0, ok, f"{args}\n{r.stdout}\n{r.stderr}")
        return r

    def to_accredit(self) -> None:
        p = self.p
        self.s("approvers", "add", "--principal", "alex@example.com", "--key", str(self.keys / "alex.pub"))
        self.s("new", "session-expiry")
        design(p)
        self.s("phase", "session-expiry", "propose")
        self.s("phase", "session-expiry", "accredit")
        reviews(p)

    def test_accreditation_binds_base_and_requirements(self) -> None:
        self.to_accredit()
        self.s("accredit", "session-expiry", "--verdict", "approved", "--by", "alex@example.com")
        self.s("verify")
        f = self.p.change() / "change.json"
        clean = f.read_text()
        for field, signed in (("base", "base_digest"), ("req_hashes", "req_digest")):
            st = json.loads(clean)
            st["accreditation"][field] = {"AUTH-01": "0" * 64}          # e.g. to hide base drift before archive
            f.write_text(json.dumps(st))
            self.assertIn(signed, self.s("verify", ok=False).stdout)
        f.write_text(clean)
        self.s("verify")

    def test_signed_flow_and_ci_verify(self) -> None:
        self.to_accredit()
        out = self.s("approvers", "check").stdout
        self.assertIn("a person, not the agent, protects it: sudo", out)
        self.assertIn("USER-WRITABLE", out)
        self.assertIn("software key", out)
        self.s("accredit", "session-expiry", "--verdict", "approved", "--by", "alex@example.com")
        st = self.p.state()
        self.assertEqual(st["accreditation"]["via"], "signed")
        appr = self.p.change() / st["accreditation"]["context"]["approval"]["file"]
        self.assertTrue(appr.is_file() and Path(str(appr) + ".sig").is_file())
        self.s("verify", "--require-signed")
        self.assertIn("hardware", self.s("verify", "--require-hardware", ok=False).stdout)
        self.s("phase", "session-expiry", "scrum")

    def test_an_old_appetite_change_cannot_be_replayed(self) -> None:
        self.to_accredit()
        who = ("--by", "alex@example.com")
        self.s("accredit", "session-expiry", "--verdict", "approved", *who)
        self.s("set", "session-expiry", "appetite", "9", *who)
        self.s("set", "session-expiry", "appetite", "2", *who)
        self.s("verify", "--require-signed")
        f = self.p.change() / "change.json"
        st = json.loads(f.read_text())
        st["appetite_changes"].append(dict(st["appetite_changes"][0]))
        st["appetite"] = 9
        f.write_text(json.dumps(st))
        self.assertIn("appetite change #3 reuses or precedes", self.s("verify", ok=False).stdout)

    def test_unknown_principal_and_wrong_key_are_refused(self) -> None:
        self.to_accredit()
        r = self.s("accredit", "session-expiry", "--verdict", "approved", "--by", "mallory@example.com", ok=False)
        self.assertIn("not an approver", r.stderr)
        rogue = {**self.env, "SPECMAKER_SIGNING_KEY": str(self.keys / "rogue")}
        r = self.s("accredit", "session-expiry", "--verdict", "approved", "--by", "alex@example.com", ok=False, env=rogue)
        self.assertIn("does not verify", r.stderr)
        self.assertIsNone(self.p.state()["accreditation"])
        self.assertEqual(list((self.p.change() / "approvals").glob("*.json")), [])   # nothing left behind

    def test_forgeries_are_detected(self) -> None:
        p = self.p
        self.to_accredit()
        self.s("accredit", "session-expiry", "--verdict", "approved", "--by", "alex@example.com")
        cj = p.change() / "change.json"
        good = cj.read_text()
        # 1. edit the recorded verdict / lock in change.json
        st = json.loads(good)
        st["accreditation"]["lock"]["lld.md"] = "0" * 64
        cj.write_text(json.dumps(st))
        self.assertIn("differs from what was signed", self.s("verify", ok=False).stdout)
        cj.write_text(good)
        # 2. edit the signed statement itself
        stmt = p.change() / st["accreditation"]["context"]["approval"]["file"]
        original = stmt.read_text()
        stmt.write_text(original.replace('"approved"', '"conditional"', 1))
        self.assertIn("does not verify", self.s("verify", ok=False).stdout)
        self.assertIn("APPROVAL PROBLEM", self.s("status").stdout)
        self.s("phase", "session-expiry", "scrum", ok=False)
        stmt.write_text(original)
        # 3. fake a sprint sign-off with no signature
        st = json.loads(good)
        st["sprints"] = {"1": {"status": "signed-off", "by": "alex@example.com", "via": "terminal"}}
        cj.write_text(json.dumps(st))
        self.assertIn("is not signed", self.s("verify", ok=False).stdout)
        cj.write_text(good)
        self.s("verify", "--require-signed")

    def test_ci_rejects_unsigned_history_and_loosening_needs_signature(self) -> None:
        p = self.p
        set_gate_mode(p, "chat")
        self.s("new", "x")
        self.s("cr", "add", "x", "--title", "t", "--by", "pm")
        self.s("cr", "decide", "x", "CR-001", "--outcome", "reject", "--reason", "r", "--by", "Ravi")
        self.s("verify", "x")                                        # local default: chat records are fine
        self.assertIn("is not signed", self.s("verify", "x", "--require-signed", ok=False).stdout)   # CI policy
        # a signed change cannot be loosened without a signature
        set_gate_mode(p, "signed")
        self.s("approvers", "add", "--principal", "alex@example.com", "--key", str(self.keys / "alex.pub"))
        self.s("new", "y")
        set_gate_mode(p, "chat")
        self.assertEqual(json.loads(self.s("status", "y", "--json").stdout)["human_gates"], "signed")
        self.s("set", "y", "human_gates", "chat", ok=False)
        self.s("set", "y", "human_gates", "chat", "--by", "alex@example.com")
        self.assertEqual(json.loads(self.s("status", "y", "--json").stdout)["human_gates"], "chat")


class SignedAttacks(SignedGates):
    """Regression tests for the attacks found by the independent review of signed gates (2026-11-25)."""

    def edit_state(self, fn) -> None:
        cj = self.p.change() / "change.json"
        st = json.loads(cj.read_text())
        fn(st)
        cj.write_text(json.dumps(st))

    def fails(self, *args: str, expect: str) -> None:
        r = self.s(*args, ok=False)
        self.assertIn(expect, r.stdout + r.stderr)

    def to_signed_off(self) -> None:
        p = self.p
        self.to_accredit()
        self.s("accredit", "session-expiry", "--verdict", "approved", "--by", "alex@example.com")
        self.s("phase", "session-expiry", "scrum")
        p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG)
        self.s("approve-plan", "session-expiry", "--by", "alex@example.com")
        self.s("phase", "session-expiry", "sprint")
        p.write("src/app.py", "print('hi')\n")
        p.sh("git add -A && git commit -qm base")
        self.s("sprint-start", "session-expiry", "1")
        p.write("specmaker/changes/session-expiry/sprints/sprint-01.md", SPRINT)
        p.write("src/session.py", "x = 1\n")
        p.write("tests/test_session.py", "# covers: AUTH-01.1\n# covers: AUTH-01.2\n")
        bl = p.change() / "backlog.md"
        bl.write_text(bl.read_text().replace("- [ ] T1.1", "- [x] T1.1").replace("- [ ] T1.2", "- [x] T1.2"))
        p.sh("git add -A && git commit -qm build")
        self.s("gates", "session-expiry", "1")
        p.write("specmaker/changes/session-expiry/reviews/sprint-01-verification.md", VERIFIED)
        self.s("signoff", "session-expiry", "1", "--by", "alex@example.com")
        self.s("verify", "--require-signed")

    def test_accepted_departures_are_bound_by_the_signature(self) -> None:
        with_dev = SPRINT.replace("## Deviations\n", "## Deviations\n- [x] `src/x.py` - agreed with Alex\n")
        with unittest.mock.patch.object(sys.modules[__name__], "SPRINT", with_dev):
            self.to_signed_off()
        self.edit_state(lambda st: st["sprints"]["1"].pop("deviations"))
        self.fails("verify", "--require-signed", expect="differs from what was signed (deviations)")

    def test_code_reading_is_bound_by_the_signature(self) -> None:
        self.to_signed_off()
        self.assertEqual(self.p.state()["sprints"]["1"]["code_read"], ["S1 (M)"])
        self.edit_state(lambda st: st["sprints"]["1"].pop("code_read"))
        self.fails("verify", "--require-signed", expect="differs from what was signed (code_read)")

    def test_removing_the_plan_guard_is_caught(self) -> None:
        self.to_signed_off()
        self.edit_state(lambda st: st.pop("plan_guard"))
        self.fails("verify", "--require-signed", expect="differs from what was signed (plan_guard)")

    def test_deleting_the_lock_is_caught(self) -> None:
        self.to_accredit()
        self.s("accredit", "session-expiry", "--verdict", "approved", "--by", "alex@example.com")
        lld_path = self.p.change() / "lld.md"
        lld_path.write_text(lld_path.read_text() + "\nchanged after approval\n")
        self.edit_state(lambda st: st["accreditation"].pop("lock"))
        self.fails("verify", "--require-signed", expect="lock")
        self.s("phase", "session-expiry", "scrum", ok=False)

    def test_restoring_an_old_signoff_after_rewind_is_caught(self) -> None:
        self.to_signed_off()
        self.s("rewind", "session-expiry", "--to", "sprint:1", "--by", "alex@example.com")
        self.s("sprint-start", "session-expiry", "1")
        self.assertEqual(self.p.state()["sprints"]["1"]["run"], 2)          # run counter: 1 -> 2, no skip
        def restore(st):
            old = [h for h in st["sprints"]["1"]["history"] if h.get("status") == "signed-off"][-1]
            st["sprints"]["1"] = {**old, "history": st["sprints"]["1"]["history"]}
        self.edit_state(restore)
        self.fails("verify", "--require-signed", expect="rewound after this sign-off")
        self.edit_state(lambda st: st.__setitem__("rewinds", []))
        self.fails("verify", "--require-signed", expect="not referenced by any decision record")

    def test_foreign_or_misplaced_statements_are_caught(self) -> None:
        self.to_accredit()
        self.s("accredit", "session-expiry", "--verdict", "approved", "--by", "alex@example.com")
        self.edit_state(lambda st: st["accreditation"]["context"]["approval"].__setitem__(
            "file", "approvals/../../other/approvals/001-accredit.json"))
        self.fails("verify", expect="must reference approvals/NNN-accredit.json")
        # a statement from another change, copied in as the next statement
        self.s("new", "other")
        stmt = next((self.p.change() / "approvals").glob("001-*.json"))
        dest = self.p.change("other") / "approvals"
        dest.mkdir()
        shutil.copy(stmt, dest / stmt.name)
        shutil.copy(str(stmt) + ".sig", str(dest / stmt.name) + ".sig")
        self.fails("verify", "other", expect="change identity does not verify")

    def test_forged_wording_only_flag_is_caught(self) -> None:
        self.to_signed_off()
        self.s("cr", "add", "session-expiry", "--title", "t", "--by", "PM")
        self.s("cr", "decide", "session-expiry", "CR-001", "--outcome", "amend", "--reason", "r", "--by", "alex@example.com")
        self.s("amend", "session-expiry", "--cr", "CR-001", "--reason", "real change")
        self.edit_state(lambda st: st["amendments"][-1].__setitem__("wording_only", True))
        self.fails("verify", "--require-signed", expect="amendment #1 approval")

    def test_archived_changes_and_unknown_ids(self) -> None:
        self.to_accredit()
        self.s("accredit", "session-expiry", "--verdict", "approved", "--by", "alex@example.com")
        self.edit_state(lambda st: st["accreditation"].__setitem__("context", {}))     # forge: drop the signature
        arch = self.p.tmp / "specmaker/archive/2026-01-01-session-expiry"
        shutil.move(str(self.p.change()), str(arch))
        self.fails("verify", "--require-signed", expect="is not signed")
        self.fails("verify", "no-such-change", expect="no active or archived change")

    def test_request_status_must_follow_the_decision(self) -> None:
        self.to_accredit()
        self.s("cr", "add", "session-expiry", "--title", "a", "--by", "PM")
        self.s("cr", "add", "session-expiry", "--title", "b", "--by", "PM")
        self.s("cr", "decide", "session-expiry", "CR-001", "--outcome", "reject", "--reason", "r", "--by", "alex@example.com")
        def forge(st):
            st["requests"]["CR-001"]["status"] = "applied"
            st["requests"]["CR-002"]["status"] = "rejected"
        self.edit_state(forge)
        r = self.s("verify", ok=False).stdout
        self.assertIn("CR-001 is 'applied'", r)
        self.assertIn("CR-002 is 'rejected' without a recorded decision", r)

    def test_impersonation_and_malformed_records(self) -> None:
        self.to_accredit()
        self.s("approvers", "add", "--principal", "bob@example.com", "--key", str(self.keys / "rogue.pub"))
        self.s("accredit", "session-expiry", "--verdict", "approved", "--by", "alex@example.com")
        stmt = next((self.p.change() / "approvals").glob("001-*.json"))
        Path(str(stmt) + ".sig").unlink()
        subprocess.run(["ssh-keygen", "-q", "-Y", "sign", "-f", str(self.keys / "rogue"), "-n", "specmaker", str(stmt)],
                       check=True, capture_output=True)
        self.edit_state(lambda st: st["accreditation"]["context"]["approval"].__setitem__("principal", "bob@example.com"))
        self.fails("verify", expect="does not verify")
        self.edit_state(lambda st: st["accreditation"]["context"].__setitem__("approval", "garbage"))
        r = self.s("verify", ok=False)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn("Traceback", self.s("status").stderr)

    def test_statement_gaps_and_append_only_base(self) -> None:
        self.to_signed_off()
        self.p.sh("git add -A && git commit -qm signed")
        stmt = sorted((self.p.change() / "approvals").glob("*.json"))[0]
        stmt.write_text(stmt.read_text().replace("approved", "rejected", 1))
        self.fails("verify", "--base", "HEAD", expect="was modified since HEAD")
        self.p.sh("git checkout -q -- .")
        last = sorted((self.p.change() / "approvals").glob("*.json"))[0]
        last.unlink()
        Path(str(last) + ".sig").unlink()
        self.fails("verify", expect="without gaps")


class SignedPlanApproval(SignedGates):
    def test_signed_plan_approval_and_forgery(self) -> None:
        self.to_accredit()
        self.s("accredit", "session-expiry", "--verdict", "approved", "--by", "alex@example.com")
        self.s("phase", "session-expiry", "scrum")
        self.p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG)
        self.s("approve-plan", "session-expiry", "--by", "alex@example.com")
        self.assertTrue(list((self.p.change() / "approvals").glob("*-plan.json")))
        self.s("verify", "--require-signed")
        cj = self.p.change() / "change.json"
        st = json.loads(cj.read_text())
        st["plan_approvals"][-1]["backlog_digest"] = "0" * 64
        cj.write_text(json.dumps(st))
        self.assertIn("plan approval #1: the record differs", self.s("verify", ok=False).stdout)

    def test_plan_signed_with_the_verdict(self) -> None:
        """One signed statement binds the design lock and the plan; both records must match it."""
        self.to_accredit()
        self.p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG)
        self.s("accredit", "session-expiry", "--verdict", "approved", "--by", "alex@example.com", "--with-plan")
        stmts = sorted(f.name for f in (self.p.change() / "approvals").glob("*.json"))
        self.assertEqual(stmts, ["001-accredit.json"])
        body = json.loads((self.p.change() / "approvals/001-accredit.json").read_text())
        self.assertEqual(body["payload"]["sprints"], {"1": ["S1"]})
        self.s("verify", "--require-signed")
        self.s("phase", "session-expiry", "scrum")
        self.s("phase", "session-expiry", "sprint")
        cj = self.p.change() / "change.json"
        st = json.loads(cj.read_text())
        st["plan_approvals"][-1]["sprints"] = {"1": ["S1"], "2": ["S9"]}
        cj.write_text(json.dumps(st))
        self.assertIn("plan approval #1: the record differs", self.s("verify", ok=False).stdout)

    def test_an_old_plan_record_cannot_be_replayed(self) -> None:
        """A copy of the plan approved with the verdict, appended after a newer approve-plan, does not count."""
        self.to_accredit()
        bl = self.p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG)
        self.s("accredit", "session-expiry", "--verdict", "approved", "--by", "alex@example.com", "--with-plan")
        self.s("phase", "session-expiry", "scrum")
        self.s("phase", "session-expiry", "sprint")
        bl.write_text(BACKLOG.replace("- **Points**: 3", "- **Points**: 5").replace("| 3 |", "| 5 |"))
        self.s("approve-plan", "session-expiry", "--by", "alex@example.com")
        self.s("verify", "--require-signed")
        cj = self.p.change() / "change.json"
        st = json.loads(cj.read_text())
        st["plan_approvals"].append(dict(st["plan_approvals"][0]))
        cj.write_text(json.dumps(st))
        bl.write_text(BACKLOG)
        self.assertIn("plan approval #3 reuses or precedes an earlier plan approval's statement",
                      self.s("verify", ok=False).stdout)


if __name__ == "__main__":
    unittest.main()

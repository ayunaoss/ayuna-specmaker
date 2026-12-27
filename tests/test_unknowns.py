"""The unknowns register, probes, spike ordering, escaped unknowns, and approving the plan with the verdict.

Run: python3 -m unittest discover -s tests -v   (or: python3 -m unittest tests.<module>)
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import BACKLOG, Project, chat_gates, design, lld, reviews  # noqa: E402

C = "specmaker/changes/session-expiry/"
HEADER = "| ID | Unknown | Affects | Class | Answer, assumption or tripwire |\n|---|---|---|---|---|\n"


def lld_with(rows: str) -> str:
    """The test LLD with its Unknowns section replaced by a register of these rows."""
    text = lld().replace("Content for file boundary: ", "Content for file boundary: tests/bench_session.py, ")
    head, _, _ = text.partition("## 15. Unknowns")
    return head + "## 15. Unknowns\n\n" + HEADER + rows


SPIKE_ROW = "| U1 | Does p99 stay under 50 ms? | AUTH-01 | spike | Assume yes; fallback: batch writes |\n"

SPIKE_BACKLOG = """\
# Backlog: session-expiry

> **TL;DR** a spike, then the feature.

## E1 - Idle sessions end

### F1 - Expiry middleware

#### S1 - As a developer, I want to measure the extra write, so that the design holds
- **Points**: 2
- **Priority**: Must
- **Type**: spike
- **Resolves**: U1
- [ ] T1.1 Measure p99 with the extra write - files: tests/bench_session.py

#### S2 - As a user, I want idle sessions to end, so that stolen cookies expire
- **Covers**: AUTH-01.1, AUTH-01.2
- **Points**: 3
- **Priority**: Must
- **Depends**: S1
- [ ] T2.1 Write failing tests for AUTH-01.1, AUTH-01.2 - files: tests/test_session.py
- [ ] T2.2 Implement idle check - files: src/session.py

## Sprint Plan

| Sprint | Goal | Stories | Points |
|---|---|---|---|
| 1 | The extra write is fast enough | S1 | 2 |
| 2 | Idle sessions expire | S2 | 3 |
"""


class Register(unittest.TestCase):
    def setUp(self) -> None:
        self.p = p = Project()
        p.run("init")
        chat_gates(p)
        p.run("new", "session-expiry")
        design(p)
        p.run("phase", "session-expiry", "propose")

    def tearDown(self) -> None:
        self.p.cleanup()

    def design_check(self, ok: bool = True) -> str:
        return self.p.run("check", "session-expiry", "design", ok=ok).stdout

    def test_new_full_change_needs_a_register(self) -> None:
        self.assertTrue(self.p.state()["unknowns_register"])
        self.p.write(C + "lld.md", lld().partition("## 15. Unknowns")[0])
        self.assertIn("missing section 'Unknowns'", self.design_check(ok=False))
        self.p.run("phase", "session-expiry", "accredit", ok=False)

    def test_existing_change_is_not_affected(self) -> None:
        """A change created before the register existed has no flag: it passes exactly as before."""
        cj = self.p.change() / "change.json"
        st = json.loads(cj.read_text())
        del st["unknowns_register"]
        cj.write_text(json.dumps(st))
        self.p.write(C + "lld.md", lld().partition("## 15. Unknowns")[0])
        hld = (self.p.change() / "hld.md").read_text().partition("## 11. Unknowns")[0]
        self.p.write(C + "hld.md", hld)
        out = self.design_check()
        self.assertNotIn("Unknowns", out)
        self.p.run("phase", "session-expiry", "accredit")

    def test_lite_change_may_skip_the_register(self) -> None:
        p = self.p
        p.run("new", "small", "--track", "lite")
        p.write("specmaker/changes/small/lld.md", "# LLD\n\n> **TL;DR** x\n\n## Architecture\nx\n## Interfaces\nx\n"
                "## Test Strategy\nx\n## File Boundary\nsrc/a.py\n")
        self.assertNotIn("Unknowns", p.run("check", "small", "lld").stdout)

    def test_rows_are_validated(self) -> None:
        rows = ("| U1 | Store TTL? | | probe | |\n"
                "| U1 | Again | AUTH-01 | maybe | x |\n"
                "| X3 | Bad id | AUTH-01 | assume | tripwire: complaints |\n")
        self.p.write(C + "lld.md", lld_with(rows))
        out = self.design_check(ok=False)
        for msg in ("'Affects' is empty", "needs the answer the probe found", "class probe needs a probe note",
                    "duplicate ID", "class 'maybe' is not one of", "IDs are U1, U2"):
            self.assertIn(msg, out)
        # before the design gate, an unanswered row only warns
        lint = self.p.run("check", "session-expiry", "lld", ok=False).stdout
        self.assertIn("WARN    lld.md unknown U1: no answer yet", lint)

    def test_probe_needs_an_answered_note(self) -> None:
        p = self.p
        p.write(C + "lld.md", lld_with("| U1 | Does the store reset TTL on touch? | ADR 0001 | probe | Yes |\n"))
        self.assertIn("probes/U1-<slug>.md", self.design_check(ok=False))
        p.write(C + "probes/U1-store-ttl.md", "# Probe U1\n\n## Answer\n\n")
        self.assertIn("the probe has no answer yet", self.design_check(ok=False))
        p.write(C + "probes/U1-store-ttl.md", "# Probe U1\n\n## Answer\n\nYes: touch() resets the TTL.\n")
        self.design_check()
        p.run("phase", "session-expiry", "accredit")
        self.assertIn("unknowns: 1 registered (1 probe), 1/1 probes answered; escaped after the design: 0",
                      p.run("status", "session-expiry").stdout)

    def test_hld_unknowns_may_wait_for_the_lld(self) -> None:
        hld = (self.p.change() / "hld.md").read_text().partition("## 11. Unknowns")[0]
        self.p.write(C + "hld.md", hld + "## 11. Unknowns\n\n" + HEADER + "| U1 | Store TTL? | G1 | probe | |\n")
        self.p.write(C + "lld.md", lld().partition("## 15. Unknowns")[0])
        self.assertIn("WARN    hld.md unknown U1: no answer yet", self.p.run("check", "session-expiry", "hld").stdout)
        # once the LLD keeps a register, the HLD's answers live there: it must carry U1, and the HLD stops warning
        self.p.write(C + "lld.md", lld())
        self.assertNotIn("no answer yet", self.p.run("check", "session-expiry", "hld").stdout)
        self.assertIn("unknown U1 from the HLD (Store TTL?) is not in the LLD register", self.design_check(ok=False))
        self.p.write(C + "lld.md", lld_with("| U1 | Store TTL? | AUTH-01 | assume | Assumed yes; tripwire: tests |\n"))
        self.design_check()

    def test_none_needs_a_reason_and_escaped_pipes_parse(self) -> None:
        self.p.write(C + "lld.md", lld().replace("None - the cookie store was read before writing this.", "We will see."))
        self.assertIn("lists none", self.design_check(ok=False))
        self.p.write(C + "lld.md", lld_with("| U1 | Is a \\| b safe? | AUTH-01 | assume | Assumed yes; tripwire: logs |\n"))
        self.design_check()

    def test_spike_must_name_real_requirements(self) -> None:
        self.p.write(C + "lld.md", lld_with("| U1 | Fast enough? | the session store design | spike | Assume yes; "
                                            "fallback: batch |\n"))
        self.assertIn("a spike's 'Affects' must name the requirement IDs", self.design_check(ok=False))
        self.p.write(C + "lld.md", lld_with("| U1 | Fast enough? | AUHT-01 | spike | Assume yes; fallback: batch |\n"))
        self.assertIn("'Affects' names AUHT-01, which no delta spec of this change defines", self.design_check(ok=False))

    def test_probe_notes_are_locked(self) -> None:
        p = self.p
        p.write(C + "lld.md", lld_with("| U1 | Does the store reset TTL on touch? | ADR 0001 | probe | Yes |\n"))
        p.write(C + "probes/U1-store-ttl.md", "# Probe U1\n\n## Answer\n\nYes.\n")
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi")
        p.write(C + "probes/U1-store-ttl.md", "# Probe U1\n\n## Answer\n\nNo.\n")
        self.assertIn("probes/U1-store-ttl.md (modified)", p.run("status", "session-expiry").stdout)


class OlderChanges(unittest.TestCase):
    """Changes created before the register must never start failing."""

    def test_register_like_sections_only_warn(self) -> None:
        p = Project()
        try:
            p.run("init")
            chat_gates(p)
            p.run("new", "session-expiry")
            design(p)
            cj = p.change() / "change.json"
            st = json.loads(cj.read_text())
            del st["unknowns_register"]
            cj.write_text(json.dumps(st))
            hld = (p.change() / "hld.md").read_text().partition("## 9. Risks")[0]
            p.write(C + "hld.md", hld + "## 9. Risks and Unknowns\n| ID | Risk | Class | Mitigation |\n|---|---|---|---|\n"
                    "| R1 | Clock skew | ntp | sync clocks |\n")
            out = p.run("check", "session-expiry", "hld").stdout
            self.assertIn("WARN    hld.md unknown R1: IDs are U1, U2", out)
            p.run("phase", "session-expiry", "propose")
        finally:
            p.cleanup()


class SpikesFirst(unittest.TestCase):
    def setUp(self) -> None:
        self.p = p = Project()
        p.run("init")
        chat_gates(p)
        p.run("new", "session-expiry")
        design(p)
        p.write(C + "lld.md", lld_with(SPIKE_ROW))
        p.run("phase", "session-expiry", "propose")
        p.run("phase", "session-expiry", "accredit")
        reviews(p)

    def tearDown(self) -> None:
        self.p.cleanup()

    def backlog(self, text: str, ok: bool) -> str:
        self.p.write(C + "backlog.md", text)
        return self.p.run("check", "session-expiry", "backlog", ok=ok).stdout

    def test_spike_story_and_order_are_enforced(self) -> None:
        self.backlog(SPIKE_BACKLOG, ok=True)
        self.assertIn("no spike story lists '**Resolves**: U1'",
                      self.backlog(SPIKE_BACKLOG.replace("- **Resolves**: U1\n", ""), ok=False))
        out = self.backlog(SPIKE_BACKLOG.replace("- **Depends**: S1\n", ""), ok=False)
        self.assertIn("S2 builds AUTH-01, which unknown U1 affects: add '**Depends**: S1'", out)
        same = SPIKE_BACKLOG.replace("| 1 | The extra write is fast enough | S1 | 2 |\n| 2 | Idle sessions expire | S2 | 3 |",
                                     "| 1 | Measure, then expire | S1, S2 | 5 |")
        self.assertIn("plan it after the spike's sprint 1", self.backlog(same, ok=False))
        self.assertIn("only a story of **Type**: spike resolves an unknown",
                      self.backlog(SPIKE_BACKLOG.replace("- **Type**: spike", "- **Type**: enabler"), ok=False))
        self.assertIn("which the design's Unknowns register does not list",
                      self.backlog(SPIKE_BACKLOG.replace("- **Resolves**: U1", "- **Resolves**: U1, U9"), ok=False))

    def test_old_backlogs_without_a_register_are_unchanged(self) -> None:
        self.p.write(C + "lld.md", lld().partition("## 15. Unknowns")[0] + "## 15. Unknowns\n\nNone - all read.\n")
        self.backlog(BACKLOG, ok=True)


class PlanWithVerdict(unittest.TestCase):
    def setUp(self) -> None:
        self.p = p = Project()
        p.run("init")
        chat_gates(p)
        p.run("new", "session-expiry")
        design(p)
        p.run("phase", "session-expiry", "propose")
        p.run("phase", "session-expiry", "accredit")
        reviews(p)

    def tearDown(self) -> None:
        self.p.cleanup()

    def test_one_decision_covers_design_and_plan(self) -> None:
        p = self.p
        out = p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi", "--with-plan", ok=False).stdout
        self.assertIn("plan: backlog.md: missing (the plan is approved with this verdict", out)
        self.assertIsNone(p.state()["accreditation"])
        p.write(C + "backlog.md", BACKLOG)
        p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi", "--with-plan")
        st = p.state()
        self.assertTrue(st["plan_approvals"][-1]["with_accreditation"])
        p.run("phase", "session-expiry", "scrum")
        self.assertIn("The plan was approved with the design verdict and is unchanged", p.run("status", "session-expiry").stdout)
        p.run("phase", "session-expiry", "sprint")          # no approve-plan needed
        p.run("verify")
        # a plan edited afterwards is approved again, separately
        p.write(C + "backlog.md", BACKLOG.replace("- **Points**: 3", "- **Points**: 5"))
        self.assertIn("approve-plan", p.run("sprint-start", "session-expiry", "1", ok=False).stderr)

    def test_setting_implies_the_plan_and_rejection_takes_none(self) -> None:
        p = self.p
        pm = p.tmp / "specmaker/project.md"
        text = pm.read_text()
        self.assertIn("- Plan approval timing: separate", text)   # template default
        pm.write_text(text.replace("- Plan approval timing: separate", "- Plan approval timing: with-verdict"))
        self.assertIn("--with-plan", p.run("status", "session-expiry").stdout)
        r = p.run("accredit", "session-expiry", "--verdict", "rejected", "--by", "Ravi", "--with-plan", ok=False)
        self.assertIn("a rejected design has no plan to approve", r.stderr)
        p.write(C + "backlog.md", BACKLOG)
        p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi")
        self.assertTrue(p.state()["plan_approvals"][-1]["with_accreditation"])


class PlanWithVerdictLimits(unittest.TestCase):
    def setUp(self) -> None:
        self.p = p = Project()
        p.run("init")
        chat_gates(p)
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- Plan approval timing: separate", "- Plan approval timing: with-verdict"))

    def tearDown(self) -> None:
        self.p.cleanup()

    def test_conditional_verdict_takes_the_plan_separately(self) -> None:
        p = self.p
        p.run("new", "session-expiry")
        design(p)
        p.run("phase", "session-expiry", "propose")
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        p.write(C + "backlog.md", BACKLOG)
        r = p.run("accredit", "session-expiry", "--verdict", "conditional", "--condition", "add audit log",
                  "--by", "Ravi", "--with-plan", ok=False)
        self.assertIn("conditions must become stories first", r.stderr)
        p.run("accredit", "session-expiry", "--verdict", "conditional", "--condition", "add audit log", "--by", "Ravi")
        self.assertFalse(p.state().get("plan_approvals"))
        p.run("phase", "session-expiry", "scrum")
        self.assertNotIn("approved with the design verdict", p.run("status", "session-expiry").stdout)
        p.run("phase", "session-expiry", "sprint", ok=False)

    def test_docs_only_change_needs_no_backlog(self) -> None:
        """The adopt flow: a docs-only baseline is accredited with no backlog, even where every change needs a plan."""
        from support import docs_only_to_retro, living_spec
        pm = self.p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- Plan approval: full", "- Plan approval: all"))
        delta = living_spec("identity/session", "AUTH").replace("## Requirements", "## ADDED Requirements")
        docs_only_to_retro(self.p, "baseline", delta)
        self.assertFalse(self.p.state("baseline").get("plan_approvals"))


class Escaped(unittest.TestCase):
    def test_escaped_unknowns_are_counted(self) -> None:
        p = Project()
        try:
            p.run("init")
            p.run("new", "session-expiry")
            p.run("ledger", "session-expiry", "--kind", "escaped", "the cookie store caps TTL at 15 minutes")
            self.assertIn("`ESCAPED`", (p.change() / "ledger.md").read_text())
            self.assertIn("escaped after the design: 1", p.run("status", "session-expiry").stdout)
            self.assertEqual(p.run("status", "session-expiry", "--json").stdout.count('"escaped": 1'), 1)
        finally:
            p.cleanup()


if __name__ == "__main__":
    unittest.main()

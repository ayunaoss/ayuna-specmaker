"""The unknowns register, probes, spike ordering, escaped unknowns, and approving the plan with the verdict.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    BACKLOG,
    FULL,
    NO_TOPICS,
    Project,
    chat_gates,
    design,
    docs_only_to_retro,
    on_page,
    record,
    requirement,
    reviews,
)

C = "specmaker/changes/session-expiry/"
HEADER = "| ID | Unknown | Affects | Class | Answer, assumption or tripwire |\n|---|---|---|---|---|\n"


def unknowns(body: str) -> dict[int, str]:
    """Section 4 with this under Unknowns, and a file boundary that allows the spike."""
    return {4: f"### Unknowns\n{body}\n\n### Risks\nClock skew between nodes.\n",
            7: FULL[7].replace("`src/session.py`", "`src/session.py`, `tests/bench_session.py`")}


def rows(text: str) -> dict[int, str]:
    return unknowns(HEADER + text)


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

    def tearDown(self) -> None:
        self.p.cleanup()

    def design_check(self, ok: bool = True) -> str:
        return self.p.run("check", "session-expiry", "design", ok=ok).stdout

    def test_new_full_change_needs_a_register(self) -> None:
        self.assertTrue(self.p.state()["unknowns_register"])
        record(self.p, sections={4: "### Risks\nClock skew.\n"})
        self.assertIn("needs '### Unknowns'", self.design_check(ok=False))
        self.p.run("phase", "session-expiry", "accredit", ok=False)

    def test_existing_change_is_not_affected(self) -> None:
        """A change created before the register existed has no flag: it passes exactly as before."""
        cj = self.p.change() / "change.json"
        st = json.loads(cj.read_text())
        del st["unknowns_register"]
        cj.write_text(json.dumps(st))
        record(self.p, sections=unknowns("We will see."))
        out = self.design_check()
        self.assertNotIn("lists no", out)
        self.p.run("phase", "session-expiry", "accredit")

    def test_lite_change_may_skip_the_register(self) -> None:
        p = self.p
        p.run("new", "small", "--track", "lite")
        p.run("set", "small", "skip_specs", "true")
        record(p, "small", {4: "One risk: clock skew.\n"})
        self.assertNotIn("nknowns", p.run("check", "small", "record").stdout)

    def test_rows_are_validated(self) -> None:
        table = ("| U1 | Store TTL? | | probe | |\n"
                "| U1 | Again | AUTH-01 | maybe | x |\n"
                "| X3 | Bad id | AUTH-01 | assume | tripwire: complaints |\n")
        record(self.p, sections=rows(table))
        out = self.design_check(ok=False)
        for msg in ("'Affects' is empty", "needs the answer the probe found", "class probe needs a probe note",
                    "duplicate ID", "class 'maybe' is not one of", "IDs are U1, U2"):
            self.assertIn(msg, out)
        # before the design gate, an unanswered row only warns
        lint = self.p.run("check", "session-expiry", "record", ok=False).stdout
        self.assertIn("WARN    record unknown U1: no answer yet", lint)

    def test_probe_needs_an_answered_note(self) -> None:
        p = self.p
        record(p, sections=rows("| U1 | Does the store reset TTL on touch? | D1 | probe | Yes |\n"))
        self.assertIn("probes/U1-<slug>.md", self.design_check(ok=False))
        p.write(C + "probes/U1-store-ttl.md", "# Probe U1\n\n## Answer\n\n")
        self.assertIn("the probe has no answer yet", self.design_check(ok=False))
        p.write(C + "probes/U1-store-ttl.md", "# Probe U1\n\n## Answer\n\nYes: touch() resets the TTL.\n")
        self.design_check()
        p.run("phase", "session-expiry", "accredit")
        self.assertIn("unknowns: 1 registered (1 probe), 1/1 probes answered; escaped after the design: 0",
                      p.run("status", "session-expiry").stdout)

    def test_an_unknown_may_wait_for_its_answer_until_the_design_is_approved(self) -> None:
        record(self.p, sections=rows("| U1 | Store TTL? | G1 | assume | |\n"))
        self.assertIn("WARN    record unknown U1: no answer yet", self.p.run("check", "session-expiry", "record").stdout)
        self.assertIn("ERROR   record unknown U1", self.design_check(ok=False))
        record(self.p, sections=rows("| U1 | Store TTL? | AUTH-01 | assume | Assumed yes; tripwire: tests |\n"))
        self.design_check()

    def test_none_needs_a_reason_and_escaped_pipes_parse(self) -> None:
        record(self.p, sections=unknowns("We will see."))
        self.assertIn("lists no unknowns", self.design_check(ok=False))
        record(self.p, sections=rows("| U1 | Is a \\| b safe? | AUTH-01 | assume | Assumed yes; tripwire: logs |\n"))
        self.design_check()

    def test_spike_must_name_real_requirements(self) -> None:
        record(self.p, sections=rows("| U1 | Fast enough? | the session store design | spike | Assume yes; "
                                            "fallback: batch |\n"))
        self.assertIn("a spike's 'Affects' must name the requirement IDs", self.design_check(ok=False))
        record(self.p, sections=rows("| U1 | Fast enough? | AUHT-01 | spike | Assume yes; fallback: batch |\n"))
        self.assertIn("'Affects' names AUHT-01, which section 8 of the record doesn't define", self.design_check(ok=False))

    def test_probe_notes_are_locked(self) -> None:
        p = self.p
        record(p, sections=rows("| U1 | Does the store reset TTL on touch? | D1 | probe | Yes |\n"))
        p.write(C + "probes/U1-store-ttl.md", "# Probe U1\n\n## Answer\n\nYes.\n")
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi")
        p.write(C + "probes/U1-store-ttl.md", "# Probe U1\n\n## Answer\n\nNo.\n")
        self.assertIn("probes/U1-store-ttl.md (modified)", p.run("status", "session-expiry").stdout)


class SpikesFirst(unittest.TestCase):
    def setUp(self) -> None:
        self.p = p = Project()
        p.run("init")
        chat_gates(p)
        p.run("new", "session-expiry")
        design(p, rows(SPIKE_ROW))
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
        record(self.p, sections=unknowns("None - all read."))
        self.backlog(BACKLOG, ok=True)


class PlanWithVerdict(unittest.TestCase):
    def setUp(self) -> None:
        self.p = p = Project()
        p.run("init")
        chat_gates(p)
        p.run("new", "session-expiry")
        design(p)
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
        pm = self.p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- Plan approval: full", "- Plan approval: all"))
        docs_only_to_retro(self.p, "baseline", NO_TOPICS + on_page("identity/session", requirement("AUTH-01"), new=True))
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

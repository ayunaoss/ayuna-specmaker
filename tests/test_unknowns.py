"""The unknowns register, probes, spike ordering, escaped unknowns, and approving the plan with the verdict.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from planning import milestone, plan, roadmap, row
from support import (
    BACKLOG,
    Project,
    design,
    record,
    reviews,
    sign,
    start,
)

C = "specmaker/changes/session-expiry/"
HEADER = "| ID | Unknown | Affects | Class | Answer, assumption or tripwire |\n|---|---|---|---|---|\n"


def unknowns(body: str) -> dict[int, str]:
    """Section 4 with this under Unknowns."""
    return {4: f"### Unknowns\n{body}\n\n### Risks\nClock skew between nodes.\n"}


def rows(text: str) -> dict[int, str]:
    return unknowns(HEADER + text)



class Register(unittest.TestCase):
    def setUp(self) -> None:
        self.p = p = Project()
        start(p, branch="")
        p.run("new", "session-expiry")
        design(p)

    def tearDown(self) -> None:
        self.p.cleanup()

    def design_check(self, ok: bool = True) -> str:
        return self.p.run("check", "session-expiry", "design", ok=ok).stdout

    def test_new_full_change_needs_a_register(self) -> None:
        record(self.p, sections={4: "### Risks\nClock skew.\n"})
        self.assertIn("needs '### Unknowns'", self.design_check(ok=False))
        self.p.run("phase", "session-expiry", "accredit", ok=False)

    def test_lite_change_may_skip_the_register(self) -> None:
        p = self.p
        p.run("new", "small", "--track", "lite")
        p.run("set", "small", "skip_specs", "true")
        record(p, "small", {4: "One risk: clock skew.\n", 5: "### Solution\nA new name.\n\nNo behaviour change: only names differ.\n"})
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

    def test_a_spike_is_a_change_that_this_feature_needs(self) -> None:
        p, asks = self.p, "| U1 | Fast enough? | AUTH-01 | spike | spike-speed: it streams |\n"
        record(p, sections=rows(asks))
        self.assertIn("names no spike under 'Needs'", self.design_check(ok=False))
        plan(p, roadmap(milestone("m1", row("spike-speed", gives="Spike: speed"), row("session-expiry", needs="spike-speed"))))
        self.assertNotIn("names no spike", self.p.run("check", "session-expiry", "design", ok=None).stdout)
        record(p, sections=rows(asks.replace("spike-speed", "spike-spee")))
        self.assertIn("names no spike under 'Needs'", self.design_check(ok=False))

    def test_probe_notes_are_locked(self) -> None:
        p = self.p
        record(p, sections=rows("| U1 | Does the store reset TTL on touch? | D1 | probe | Yes |\n"))
        p.write(C + "probes/U1-store-ttl.md", "# Probe U1\n\n## Answer\n\nYes.\n")
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        p.run("phase", "session-expiry", "scrum")
        p.write(C + "backlog.md", BACKLOG)
        sign(p, "design")
        p.write(C + "probes/U1-store-ttl.md", "# Probe U1\n\n## Answer\n\nNo.\n")
        self.assertIn("probes/U1-store-ttl.md (modified)", p.run("status", "session-expiry").stdout)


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

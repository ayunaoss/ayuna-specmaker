"""Parsing, merge, removal and review-report logic, and regressions from the audits.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    ADD_REQUIREMENT,
    LITE,
    NO_TOPICS,
    REPORT_PASS,
    Project,
    chat_gates,
    docs_only_to_retro,
    on_page,
    record,
    requirement,
    write_area,
)

from ayuna_specmaker import phases, specs, workspace
from ayuna_specmaker.approvals import gate_cmdline
from ayuna_specmaker.checks.master import check_pages
from ayuna_specmaker.commands import archive
from ayuna_specmaker.util import find_cycle
from ayuna_specmaker.workspace import Workspace


class AuditRegressions(unittest.TestCase):
    """Regression tests for findings of the independent audit (2026-11-25)."""

    def setUp(self) -> None:
        self.p = Project()
        self.p.run("init")
        chat_gates(self.p)

    def tearDown(self) -> None:
        self.p.cleanup()

    PAGE = "docs/design/areas/identity/session.md"

    def living(self) -> Path:
        """A page of the master with two requirements, a code example and a group after them."""
        return write_area(self.p, "identity/session", text=(
            "# identity/session\n\n## Overview\n\n### Purpose\n\nKeeps sessions valid only while users are active, on every node.\n\n"
            "## Requirements\n\n### Requirement: [AUTH-02] Token format\n\nThe system SHALL issue opaque tokens.\n\n"
            "#### Scenario: [AUTH-02.1] Example\n- **WHEN** a user signs in\n- **THEN** the token looks like:\n\n"
            "```text\n## not a heading\ntoken: abc\n```\n\n"
            "### Requirement: [AUTH-03] Sign out\n\nThe system SHALL end sessions on sign-out.\n\n"
            "#### Scenario: [AUTH-03.1] Sign out\n- **WHEN** the user signs out\n- **THEN** the token is invalid\n\n"
            "## Data\n\n### Session record\n\nTrailer stays.\n"))

    ADD = ADD_REQUIREMENT

    def test_archive_changes_only_the_approved_blocks(self) -> None:
        p = self.p
        page = self.living()
        before = page.read_text()
        docs_only_to_retro(p, "add-idle", self.ADD)
        p.run("archive", "add-idle")
        text = page.read_text()
        self.assertIn("```text\n## not a heading\ntoken: abc\n```", text)
        added = requirement(change="") + "\nLast changed by [add-idle](../../decisions/add-idle.md)\n\n"
        self.assertEqual(text.replace(added, ""), before)               # last in its group, and nothing else moved
        self.assertLess(text.index("[AUTH-04]"), text.index("## Data"))
        reqs = json.loads(p.run("spec", "--json").stdout)["identity/session"]
        self.assertEqual([r["id"] for r in reqs], ["AUTH-02", "AUTH-03", "AUTH-04"])

    def test_failed_archive_writes_nothing(self) -> None:
        p = self.p
        page = self.living()
        docs_only_to_retro(p, "add-idle", self.ADD)
        # the page changes underneath after accreditation, and so does the record: nothing may be written halfway
        record(p, "add-idle", {8: self.ADD + "\n" + requirement("AUTH-03", "Sign out", "modified")})
        page.write_text(page.read_text().replace("AUTH-03", "AUTH-09"))
        before = page.read_text()
        r = p.run("archive", "add-idle", ok=False)
        self.assertIn("design changed after accreditation", r.stdout)
        self.assertEqual(page.read_text(), before)
        self.assertEqual(p.state("add-idle")["phase"], "retro")

    def test_archive_name_clash_changes_nothing(self) -> None:
        p = self.p
        page = self.living()
        docs_only_to_retro(p, "add-idle", self.ADD)
        import datetime
        p.write(f"specmaker/archive/{datetime.date.today().isoformat()}-add-idle/retro.md", "# R\n")
        r = p.run("archive", "add-idle", ok=False)
        self.assertIn("already exists", r.stdout)
        self.assertEqual(p.state("add-idle")["phase"], "retro")
        self.assertNotIn("AUTH-04", page.read_text())

    def test_a_cycle_through_the_changed_component_is_found_first(self) -> None:
        graph = {"x": ["y"], "y": ["x"], "a": ["z"], "z": ["b", "?"], "b": ["b2", "a"], "b2": []}
        self.assertEqual(find_cycle(graph), ["x", "y", "x"])
        self.assertEqual(find_cycle(graph, {"a", "new"}), ["a", "z", "b", "a"])
        self.assertEqual(find_cycle({"a": ["a"]}, {"a"}), ["a", "a"])
        self.assertIsNone(find_cycle({"a": ["b"], "b": []}, {"a"}))

    def test_the_command_for_a_person_names_another_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            here = f"cd {Path(d).resolve()} && specmaker"
            self.assertEqual(gate_cmdline(Workspace(Path(d).resolve() / "alt"), "sign"), f"{here} --root alt sign")
            self.assertEqual(gate_cmdline(Workspace(Path(d).resolve() / "specmaker"), "sign"), f"{here} sign")

    def test_depends_on_cycle_is_named(self) -> None:
        p = self.p
        self.living()
        docs_only_to_retro(p, "a-one", self.ADD)
        docs_only_to_retro(p, "b-two", self.ADD.replace("AUTH-04", "AUTH-05"))
        p.run("set", "a-one", "depends_on", "b-two")
        p.run("set", "b-two", "depends_on", "a-one")
        self.assertIn("cycle", p.run("archive", "a-one", ok=False).stdout)

    def test_wont_only_coverage_is_an_error(self) -> None:
        p = self.p
        p.run("new", "x", "--track", "lite")
        record(p, "x", {8: NO_TOPICS + on_page("area", requirement("AR-01")
                                               + "\n#### Scenario: [AR-01.2] t\n- **WHEN** a\n- **THEN** c\n", new=True)})
        p.write("specmaker/changes/x/backlog.md", textwrap.dedent("""\
            # Backlog
            #### S1 - one
            - **Covers**: AR-01.1
            - **Points**: 2
            - [ ] T1.1 do - files: a.py
            #### S2 - two
            - **Covers**: AR-01.2
            - **Points**: 2
            - **Priority**: Won't
            - [ ] T2.1 do - files: b.py
            ## Sprint Plan
            | Sprint | Goal | Stories |
            |---|---|---|
            | 1 | g | S1 |
            """))
        self.assertIn("covered only by Won't", p.run("check", "x", "backlog", ok=False).stdout)

    def test_tilde_fences_are_skipped(self) -> None:
        p = self.p
        p.run("new", "x", "--track", "lite")
        record(p, "x", {8: NO_TOPICS + on_page("area", requirement("AR-01") + "\n~~~~markdown\n"
                                               "### Requirement: no id inside a tilde fence\n~~~~\n", new=True)})
        p.run("check", "x", "record")


class LogicReview(unittest.TestCase):
    """Regression tests for the spec-parser and archive logic review (2026-11-26)."""

    setUp = AuditRegressions.setUp
    tearDown = AuditRegressions.tearDown
    living = AuditRegressions.living
    PAGE = AuditRegressions.PAGE
    ADD = ADD_REQUIREMENT
    REMOVED = ("### Requirement: [AUTH-03] Sign out\nChange: removed\n\n"
               "**Reason**: sign-out moves to the gateway.\n**Migration**: none.\n")
    REMOVE = NO_TOPICS + on_page("identity/session", REMOVED)

    def record_check(self, changes: str, ok: bool) -> str:
        p = self.p
        if not p.change("x").exists():
            p.run("new", "x", "--track", "lite")
        record(p, "x", {8: changes})
        return p.run("check", "x", "record", ok=ok).stdout

    def test_fences_and_hidden_headings(self) -> None:
        self.living()
        req = self.ADD.split("#### Scenario")[0]
        scn = "#### Scenario" + self.ADD.split("#### Scenario")[1]
        # a ~~~ fence hides a fake requirement; an inline ```code``` line opens nothing
        out = self.record_check(req + "```npm test``` runs it.\n\n" + scn
                               + "\n~~~text\n### Requirement: [AUTH-05] fake\n~~~\n", ok=True)
        self.assertNotIn("AUTH-05", out)
        out = self.record_check(req + "```text\nSHALL in an example\n" + scn, ok=False)
        self.assertIn("never closed", out)
        out = self.record_check(req + "### Notes\nhidden\n\n" + scn, ok=False)
        self.assertIn("'### Notes' needs the line 'Change: added'", out)

    def test_page_and_purpose_rules(self) -> None:
        p = self.p
        self.living()
        again = "\n".join(["## Overview", "", "### Purpose", "Change: added", "", "x" * 60, "", "## Requirements"])
        out = self.record_check(self.ADD.replace("## Requirements", again), ok=False)
        self.assertIn("'Purpose' is in areas/identity/session.md already", out)
        billing = on_page("billing", requirement("BILL-01"), new=True)
        out = self.record_check(NO_TOPICS + billing.replace("Behaviour of billing, described", "Bills"), ok=False)
        self.assertIn("at least 50 characters", out)
        out = self.record_check(NO_TOPICS + on_page("billing", requirement("BILL-01")), ok=False)
        self.assertIn("areas/billing.md is new: it needs the block 'Purpose'", out)
        self.assertIn("is no page of the master", self.record_check(self.ADD.replace("areas/", "specs/"), ok=False))
        self.record_check(self.ADD, ok=True)
        p.run("set", "x", "skip_specs", "true")
        self.assertIn("skip_specs is set but section 8 changes requirements", p.run("check", "x", "record", ok=False).stdout)
        p.run("set", "x", "skip_specs", "false")
        out = self.record_check(self.ADD.replace("## Requirements\n", "## Requirements\n\nStray note.\n"), ok=False)
        self.assertIn("'Stray note.' is in no block", out)

    def test_master_lint(self) -> None:
        p = self.p
        text = self.living().read_text()
        p.run("spec", "--lint")
        write_area(p, "identity/token", text=text.replace("# identity/session", "# identity/token", 1))
        self.assertIn("defined more than once", p.run("spec", "--lint", ok=False).stdout)
        rep = check_pages({"areas/a.md": "# a\n\n## Requirements\n\n### Requirement: [A-01] x\n\nNo normative word.\n"}, {})
        self.assertIn("SHALL or MUST", "\n".join(rep.errors))

    def test_removals_need_a_story_and_no_leftover_tests(self) -> None:
        p = self.p
        self.living()
        docs_only_to_retro(p, "drop-signout", self.REMOVE)
        p.write("tests/test_signout.py", "# covers: AUTH-03.1\ndef test_signout():\n    pass\n")  # written later
        out = p.run("trace", "drop-signout").stdout
        self.assertIn("## Removals", out)
        self.assertIn("tests/test_signout.py", out)
        out = p.run("archive", "drop-signout", ok=False).stdout
        self.assertIn("AUTH-03.1 ([AUTH-03] is removed) is still referenced by tests/test_signout.py", out)
        (p.tmp / "tests/test_signout.py").unlink()
        self.assertIn("nothing (confirmed)", p.run("trace", "drop-signout").stdout)
        p.run("archive", "drop-signout")
        self.assertNotIn("AUTH-03", (p.tmp / self.PAGE).read_text())

    def test_backlog_removes_field(self) -> None:
        p = self.p
        self.living()
        p.run("new", "trim", "--track", "lite")
        record(p, "trim", {7: LITE[7].replace("`tests/test_session.py`", "`src/signout.py`"), 8: self.ADD + "\n" + self.REMOVED})
        p.run("phase", "trim", "accredit")
        p.write("specmaker/changes/trim/reviews/accredit-r1-readiness.md", REPORT_PASS)
        p.write("specmaker/changes/trim/accreditation.md", "# A\n")
        p.run("accredit", "trim", "--verdict", "approved", "--by", "Ravi")
        p.run("phase", "trim", "scrum")
        story = ("#### S1 - Idle sessions end\n- **Covers**: AUTH-04.1\n- **Points**: 2\n"
                 "- [ ] T1.1 Expire idle sessions - files: src/session.py\n\n")
        plan = "## Sprint Plan\n\n| Sprint | Goal | Stories | Points |\n|---|---|---|---|\n| 1 | Trim | S1, S2 | 3 |\n"
        remover = ("#### S2 - Remove sign-out\n- **Removes**: AUTH-03\n- **Points**: 1\n"
                   "- [ ] T2.1 Delete sign-out code and tests - files: src/signout.py\n\n")
        p.write("specmaker/changes/trim/backlog.md", "# Backlog: trim\n\n" + story
                + remover.replace("**Removes**: AUTH-03", "**Covers**:") + plan)
        out = p.run("check", "trim", "backlog", ok=False).stdout
        self.assertIn("removed requirement [AUTH-03]", out)
        p.write("specmaker/changes/trim/backlog.md", "# Backlog: trim\n\n" + story
                + remover.replace("AUTH-03", "AUTH-02") + plan)
        self.assertIn("**Removes** [AUTH-02], which section 8 of the record does not remove",
                      p.run("check", "trim", "backlog", ok=False).stdout)
        p.write("specmaker/changes/trim/backlog.md", "# Backlog: trim\n\n" + story + remover + plan)
        p.run("check", "trim", "backlog")

    def test_archive_rolls_back_on_failure(self) -> None:
        p = self.p
        page = self.living()
        docs_only_to_retro(p, "add-idle", self.ADD)
        original = page.read_text()
        c = workspace.Workspace(p.tmp / "specmaker").change("add-idle")
        p.write("specmaker/blocker", "a file where a folder is needed\n")
        gone = p.write("docs/design/areas/gone.md", "x\n")
        head = p.record("add-idle").read_text()
        plan = {page: "rewritten\n", gone: None, p.tmp / "specmaker/blocker/x.md": "x\n"}
        with self.assertRaises(SystemExit):
            archive.finish(c, plan, p.tmp / "specmaker/archive/add-idle", "archive", "")
        self.assertEqual((page.read_text(), gone.read_text(), p.record("add-idle").read_text()), (original, "x\n", head))
        self.assertEqual(p.state("add-idle")["phase"], "retro")
        self.assertFalse((p.tmp / "specmaker/archive/add-idle").exists())
        self.assertEqual([x.name for x in page.parent.iterdir()], ["session.md"])

    def review_setup(self, report: str) -> None:
        p = self.p
        p.run("new", "rv", "--track", "lite")
        record(p, "rv", {8: NO_TOPICS + on_page("identity/session", requirement(), new=True)})
        p.run("phase", "rv", "accredit")
        p.write("specmaker/changes/rv/reviews/accredit-r1-readiness.md", report)
        p.write("specmaker/changes/rv/accreditation.md", "# A\n")

    BLOCKER = ("# Readiness review - round 1\n- Verdict: FAIL\n\n## Findings\n### G1 [Blocker] No error code\n"
               "- Evidence: absent:error code\n- Problem: x\n- Suggested fix: y\n### G2 [Major] Vague timer\n"
               "- Evidence: record#8\n- Problem: x\n- Suggested fix: y\n")

    def test_incomplete_report_is_refused(self) -> None:
        self.review_setup("# Readiness review\nI looked at it and it seems fine.\n")
        out = self.p.run("accredit", "rv", "--verdict", "approved", "--by", "Ravi", ok=False).stdout
        self.assertIn("is incomplete", out)

    def test_blockers_must_be_resolved_and_never_declined(self) -> None:
        p = self.p
        self.review_setup(self.BLOCKER)
        out = p.run("accredit", "rv", "--verdict", "approved", "--by", "Ravi", ok=False).stdout
        self.assertIn("Blocker accredit-r1-readiness.md#G1 is unresolved", out)
        self.assertNotIn("#G2", out)                                    # Majors are triaged, not script-gated
        p.run("ledger", "rv", "--kind", "declined", "--ref", "accredit-r1-readiness.md#G1", "not worth it")
        out = p.run("accredit", "rv", "--verdict", "approved", "--by", "Ravi", ok=False).stdout
        self.assertIn("L-001 declines Blocker accredit-r1-readiness.md#G1", out)
        # a later condition supersedes the decline, but settles the Blocker only for a conditional verdict
        p.run("ledger", "rv", "--kind", "condition", "--ref", "accredit-r1-readiness.md#G1", "add the error code")
        out = p.run("accredit", "rv", "--verdict", "approved", "--by", "Ravi", ok=False).stdout
        self.assertIn("is unresolved", out)
        self.assertNotIn("declines Blocker", out)
        p.run("accredit", "rv", "--verdict", "conditional", "--condition", "error code", "--by", "Ravi")

    def test_blocker_fixed_and_rereviewed_or_contested(self) -> None:
        p = self.p
        self.review_setup(self.BLOCKER)
        p.run("ledger", "rv", "--kind", "contested", "--ref", "accredit-r1-readiness#G1",
              "contested: record#8 names the code")
        p.run("accredit", "rv", "--verdict", "approved", "--by", "Ravi")
        self.review_setup_round2()

    def review_setup_round2(self) -> None:
        p = self.p
        p.run("amend", "rv", "--reason", "fix G1")
        p.run("phase", "rv", "accredit")
        p.write("specmaker/changes/rv/reviews/accredit-r2-readiness.md", self.BLOCKER.replace("round 1", "round 2"))
        out = p.run("accredit", "rv", "--verdict", "approved", "--by", "Ravi", ok=False).stdout
        self.assertIn("accredit-r2-readiness.md#G1 is unresolved", out)   # the r1 ledger entry does not carry over
        p.write("specmaker/changes/rv/reviews/accredit-r3-readiness.md", REPORT_PASS)
        p.run("accredit", "rv", "--verdict", "approved", "--by", "Ravi")

    def test_ledger_stance_and_report_consistency(self) -> None:
        p = self.p
        self.review_setup(self.BLOCKER)
        # the append-only ledger: a later decision supersedes an earlier decline (short ref form, as documented)
        p.run("ledger", "rv", "--kind", "declined", "--ref", "r1-readiness#G1", "not worth it")
        self.assertIn("L-001 declines Blocker", p.run("accredit", "rv", "--verdict", "approved", "--by", "Ravi",
                                                      ok=False).stdout)
        p.run("ledger", "rv", "--kind", "decision", "--ref", "r1-readiness#G1", "a decision is not a finding outcome")
        out = p.run("accredit", "rv", "--verdict", "approved", "--by", "Ravi", ok=False).stdout
        self.assertIn("L-001 declines Blocker", out)                     # a decision does not supersede a decline
        self.assertIn("L-002 reference it but are not finding outcomes", out)
        p.run("ledger", "rv", "--kind", "escalated", "--ref", "r1-readiness#G1", "owner: the code is in the contract")
        rv = p.change("rv") / "reviews/accredit-r1-readiness.md"
        rv.write_text(self.BLOCKER.replace("Verdict: FAIL", "Verdict: PASS"))
        self.assertIn("a report with any Blocker is FAIL",
                      p.run("accredit", "rv", "--verdict", "approved", "--by", "Ravi", ok=False).stdout)
        rv.write_text(REPORT_PASS.replace("PASS", "FAIL"))
        self.assertIn("says FAIL but lists no",
                      p.run("accredit", "rv", "--verdict", "approved", "--by", "Ravi", ok=False).stdout)
        rv.write_text(self.BLOCKER)
        p.run("accredit", "rv", "--verdict", "approved", "--by", "Ravi")

    def test_verifier_verdict_is_the_last_line(self) -> None:
        self.assertEqual(phases.verification_verdict("- Verdict: <PASS | PASS-WITH-NOTES | FAIL>\n...\nVerdict: FAIL\n"),
                         "FAIL")
        self.assertEqual(phases.verification_verdict("- Verdict: PASS\n\nVerdict: PASS-WITH-NOTES\n"), "PASS-WITH-NOTES")
        self.assertIsNone(phases.verification_verdict("no verdict\n"))

    def test_docs_only_cannot_retire_named_ids(self) -> None:
        p = self.p
        self.living()
        p.write("tests/test_signout.py", "# covers: AUTH-03.1\n")
        p.run("new", "split", "--track", "lite")
        p.run("set", "split", "docs_only", "true")
        record(p, "split", {8: self.REMOVE})
        out = p.run("check", "split", "record", ok=False).stdout
        self.assertIn("a docs-only change builds nothing", out)
        p.run("set", "split", "docs_only", "false")
        p.run("check", "split", "record")

    def test_sprint_removals_are_scoped(self) -> None:
        p = self.p
        self.living()
        p.write("tests/test_signout.py", "# covers: AUTH-03.1\n")
        p.run("new", "trim", "--track", "lite")
        record(p, "trim", {8: self.REMOVE})
        c = workspace.Workspace(p.tmp / "specmaker").change("trim")
        self.assertFalse(specs.check_removals(c, only_reqs={"AUTH-03"}).ok)  # the sprint that removes it
        self.assertTrue(specs.check_removals(c, only_reqs={"AUTH-02"}).ok)   # another sprint is not blamed


if __name__ == "__main__":
    unittest.main()

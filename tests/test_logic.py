"""Parsing, merge, removal and review-report logic, and regressions from the audits.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import sys
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    ADD_REQUIREMENT,
    LITE,
    NO_TOPICS,
    RETRO,
    Project,
    docs_to_retro,
    on_page,
    record,
    requirement,
    start,
    write_area,
)

from ayuna_specmaker import specs
from ayuna_specmaker.checks.master import check_pages
from ayuna_specmaker.checks.verifier import verification_verdict
from ayuna_specmaker.cli import archive
from ayuna_specmaker.model import workspace
from ayuna_specmaker.util import find_cycle


class AuditRegressions(unittest.TestCase):
    """Regression tests for findings of the independent audit (2026-11-25)."""

    def setUp(self) -> None:
        self.p = Project()
        start(self.p, branch="")

    def tearDown(self) -> None:
        self.p.cleanup()

    PAGE = "docs/design/app/identity/session.md"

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
        docs_to_retro(p, "add-idle", self.ADD)
        p.run("archive", "add-idle")
        text = page.read_text().replace("\n<!-- code:specmaker/project.md:1 -->\n", "")
        self.assertIn("```text\n## not a heading\ntoken: abc\n```", text)
        added = requirement(change="") + "\nLast changed by [add-idle](../../decisions/add-idle.md)\n\n"
        self.assertEqual(text.replace(added, ""), before)               # last in its group, and nothing else moved
        self.assertLess(text.index("[AUTH-04]"), text.index("## Data"))
        reqs = json.loads(p.run("design", "--json").stdout)["app/identity/session"]
        self.assertEqual([r["id"] for r in reqs], ["AUTH-02", "AUTH-03", "AUTH-04"])

    def test_failed_archive_writes_nothing(self) -> None:
        p = self.p
        page = self.living()
        docs_to_retro(p, "add-idle", self.ADD)
        # the page changes underneath after accreditation, and so does the record: nothing may be written halfway
        record(p, "add-idle", {8: self.ADD + "\n" + requirement("AUTH-03", "Sign out", "modified")})
        page.write_text(page.read_text().replace("AUTH-03", "AUTH-09"))
        before = page.read_text()
        r = p.run("archive", "add-idle", ok=False)
        self.assertIn("record (modified)", r.stdout)
        self.assertEqual(page.read_text(), before)
        self.assertEqual(p.state("add-idle")["phase"], "retro")

    def test_archive_name_clash_changes_nothing(self) -> None:
        p = self.p
        page = self.living()
        docs_to_retro(p, "add-idle", self.ADD)
        import datetime
        signed = page.read_text()
        p.write(f"specmaker/archive/{datetime.date.today().isoformat()}-add-idle/retro.md", RETRO)
        r = p.run("archive", "add-idle", ok=False)
        self.assertIn("already exists", r.stdout)
        self.assertEqual(p.state("add-idle")["phase"], "retro")
        self.assertEqual(page.read_text(), signed)

    def test_a_cycle_through_the_changed_component_is_found_first(self) -> None:
        graph = {"x": ["y"], "y": ["x"], "a": ["z"], "z": ["b", "?"], "b": ["b2", "a"], "b2": []}
        self.assertEqual(find_cycle(graph), ["x", "y", "x"])
        self.assertEqual(find_cycle(graph, {"a", "new"}), ["a", "z", "b", "a"])
        self.assertEqual(find_cycle({"a": ["a"]}, {"a"}), ["a", "a"])
        self.assertIsNone(find_cycle({"a": ["b"], "b": []}, {"a"}))

    def test_wont_only_coverage_is_an_error(self) -> None:
        p = self.p
        p.run("new", "x", "--track", "lite")
        record(p, "x", {8: NO_TOPICS + on_page("area", requirement("AR-01")
                                               + "\n#### Scenario: [AR-01.2] t\n- **WHEN** a\n- **THEN** c\n", new=True)})
        p.write("specmaker/changes/x/backlog.md", textwrap.dedent("""\
            # Backlog
            #### S1 - one
            - **Covers**: AR-01.1
            - **Design**: Build
            - **Priority**: Must
            - **Points**: 2
            - [ ] T1.1 do - files: a.py
            #### S2 - two
            - **Covers**: AR-01.2
            - **Design**: Build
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
        self.assertIn("'Purpose' is in app/identity/session.md already", out)
        billing = on_page("billing", requirement("BILL-01"), new=True)
        out = self.record_check(NO_TOPICS + billing.replace("Behaviour of billing, described", "Bills"), ok=False)
        self.assertIn("at least 50 characters", out)
        out = self.record_check(NO_TOPICS + on_page("billing", requirement("BILL-01")), ok=False)
        self.assertIn("app/billing.md is new: it needs the block 'Purpose'", out)
        self.assertIn("is no page of the master", self.record_check(self.ADD.replace("app/", "areas/"), ok=False))
        self.record_check(self.ADD, ok=True)
        p.run("set", "x", "skip_specs", "true")
        self.assertIn("skip_specs is set but section 8 changes requirements", p.run("check", "x", "record", ok=False).stdout)
        p.run("set", "x", "skip_specs", "false")
        out = self.record_check(self.ADD.replace("## Requirements\n", "## Requirements\n\nStray note.\n"), ok=False)
        self.assertIn("'Stray note.' is in no block", out)

    def test_master_lint(self) -> None:
        p = self.p
        text = self.living().read_text()
        p.run("design", "--lint")
        write_area(p, "identity/token", text=text.replace("# identity/session", "# identity/token", 1))
        self.assertIn("defined more than once", p.run("design", "--lint", ok=False).stdout)
        rep = check_pages({"app/a.md": "# a\n\n## Requirements\n\n### Requirement: [A-01] x\n\nNo normative word.\n"}, {}, set())
        self.assertIn("SHALL or MUST", "\n".join(rep.errors))
        self.assertIn("no app/index.md that describes the component 'app'", "\n".join(rep.errors))

    def test_removals_need_a_story_and_no_leftover_tests(self) -> None:
        p = self.p
        self.living()
        docs_to_retro(p, "drop-signout", self.REMOVE)
        p.write("tests/test_signout.py", "# covers: AUTH-03.1\ndef test_signout():\n    pass\n")  # written later
        out = p.run("trace", "drop-signout").stdout
        self.assertIn("## Removals", out)
        self.assertIn("tests/test_signout.py", out)
        out = p.run("archive", "drop-signout", ok=False).stdout
        self.assertIn("AUTH-03.1 ([AUTH-03] is removed) is still referenced by tests/test_signout.py", out)
        p.write("tests/test_signout.py", "def test_signout__AUTH_03_1():\n    pass\n")      # a name can't hold dots
        self.assertIn("still referenced by tests/test_signout.py", p.run("archive", "drop-signout", ok=False).stdout)
        (p.tmp / "tests/test_signout.py").unlink()
        self.assertIn("nothing (confirmed)", p.run("trace", "drop-signout").stdout)
        p.run("archive", "drop-signout")
        self.assertNotIn("AUTH-03", (p.tmp / self.PAGE).read_text())

    def test_backlog_removes_field(self) -> None:
        p = self.p
        self.living()
        p.run("new", "trim", "--track", "lite")
        record(p, "trim", {7: LITE[7].replace("`tests/test_session.py`", "`src/signout.py`"), 8: self.ADD + "\n" + self.REMOVED})
        self.assertIn("lite isn't enough, because it removes AUTH-03", p.run("phase", "trim", "accredit", ok=False).stdout)
        p.edit(lambda st: st.update(phase="scrum"), "trim")          # the backlog is what counts here
        story = ("#### S1 - Idle sessions end\n- **Covers**: AUTH-04.1\n- **Design**: Build\n- **Design**: Build\n- **Priority**: Must\n- **Points**: 2\n"
                 "- [ ] T1.1 Expire idle sessions - files: src/session.py\n\n")
        plan = "## Sprint Plan\n\n| Sprint | Goal | Stories | Points |\n|---|---|---|---|\n| 1 | Trim | S1, S2 | 3 |\n"
        remover = ("#### S2 - Remove sign-out\n- **Design**: Build\n- **Priority**: Must\n- **Removes**: AUTH-03\n- **Points**: 1\n"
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
        docs_to_retro(p, "add-idle", self.ADD)
        original = page.read_text()
        c = workspace.Workspace(p.tmp / "specmaker").change("add-idle")
        p.write("specmaker/blocker", "a file where a folder is needed\n")
        gone = p.write("docs/design/app/gone.md", "x\n")
        head = p.record("add-idle").read_text()
        plan = {page: "rewritten\n", gone: None, p.tmp / "specmaker/blocker/x.md": "x\n"}
        with self.assertRaises(SystemExit):
            archive.finish(c, plan, p.tmp / "specmaker/archive/add-idle", "archive", "")
        self.assertEqual((page.read_text(), gone.read_text(), p.record("add-idle").read_text()), (original, "x\n", head))
        self.assertEqual(p.state("add-idle")["phase"], "retro")
        self.assertFalse((p.tmp / "specmaker/archive/add-idle").exists())
        self.assertEqual([x.name for x in page.parent.iterdir()], ["session.md"])

    def test_verifier_verdict_is_the_last_line(self) -> None:
        self.assertEqual(verification_verdict("- Verdict: <PASS | PASS-WITH-NOTES | FAIL>\n...\nVerdict: FAIL\n"),
                         "FAIL")
        self.assertEqual(verification_verdict("- Verdict: PASS\n\nVerdict: PASS-WITH-NOTES\n"), "PASS-WITH-NOTES")
        self.assertIsNone(verification_verdict("no verdict\n"))

    def test_docs_only_cannot_retire_named_ids(self) -> None:
        p = self.p
        self.living()
        p.write("tests/test_signout.py", "# covers: AUTH-03.1\n")
        p.run("new", "split", "--track", "lite")
        p.run("set", "split", "kind", "docs")
        record(p, "split", {3: LITE[3].replace("| Kept |", "| Kept: no requirement, because one goes away |"), 8: self.REMOVE})
        out = p.run("check", "split", "record", ok=False).stdout
        self.assertIn("builds nothing", out)
        p.run("set", "split", "kind", "code")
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

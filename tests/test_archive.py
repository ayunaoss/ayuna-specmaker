"""Archive updates the master; a change can be dropped and started again; a project can lose its workspace
and go on (design 3.6)."""

import json
import re
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from planning import milestone, planned, roadmap, row
from support import (
    ADD_REQUIREMENT,
    BACKLOG,
    LITE,
    NAMED_LINES,
    NO_TOPICS,
    RETRO,
    Project,
    commit,
    docs_to_retro,
    on_page,
    record,
    requirement,
    reviews,
    sign,
    start,
    unsigned,
    write_area,
)

from ayuna_specmaker.model.building import load_record
from ayuna_specmaker.model.master import Known, apply_changes, load_master
from ayuna_specmaker.model.workspace import Workspace

SETTLED = "| Status | Settled |"
PLAN = BACKLOG.replace("AUTH-01.1, AUTH-01.2", "AUTH-04.1")


class Case(unittest.TestCase):
    def setUp(self) -> None:
        self.p = p = Project()
        self.addCleanup(p.cleanup)
        start(p, branch="")
        self.page = write_area(p, "identity/session", "AUTH")
        p.write("src/app.py", "x = 1\n")
        self.commit()

    def commit(self) -> None:
        commit(self.p)

    def drop(self, cid: str, *accept: str, ok: bool = True) -> str:
        """End a change that a person approved. Returns what was refused, if it was."""
        ask = ("drop", "--reason", "no need", *(x for f in accept for x in ("--accept", f"unchanged:{f}", "others use it")))
        if not ok:
            return self.p.run("ask", cid, *ask, ok=False).stdout
        return sign(self.p, *ask, cid=cid).stdout

    def approve(self, cid: str, sections: dict[int, str] | None = None, new: bool = True) -> None:
        p = self.p
        if new:
            p.run("new", cid, "--track", "lite")
        record(p, cid, sections or {8: ADD_REQUIREMENT})
        p.run("phase", cid, "accredit")
        reviews(p, cid)
        if p.state(cid)["kind"] == "docs":
            sign(p, "design", cid=cid)
            return
        p.run("phase", cid, "scrum")
        p.write(f"specmaker/changes/{cid}/backlog.md", PLAN)
        p.run("phase", cid, "sprint", "--agreed", "yes")
        self.commit()

    def head(self, cid: str) -> str:
        return self.p.record(cid).read_text().split("\n## ")[0]


class Archive(Case):
    def test_only_the_named_blocks_change(self) -> None:
        p = self.p
        before = self.page.read_text()
        self.assertNotIn("decisions/", before)
        docs_to_retro(p, "one", NO_TOPICS + on_page("identity/session", requirement("AUTH-01", "Works", "modified"), requirement("AUTH-02")))
        signed = self.page.read_text()
        self.assertEqual(signed.count("Last changed by [one](../../decisions/one.md)"), 2)         # it describes what is built
        out = p.run("archive", "one", "--dry-run").stdout
        self.assertIn("modified app/identity/session.md: Requirement: [AUTH-01] Works", out)
        self.assertEqual(self.page.read_text(), signed)
        p.run("archive", "one")
        text = self.page.read_text()
        self.assertEqual(text.split("### Requirement")[0], before.split("### Requirement")[0])
        self.assertEqual(text.count("Last changed by [one](../../decisions/one.md)"), 2)
        self.assertIn(SETTLED, self.head("one"))
        # the line belongs to the script: the next change replaces it
        docs_to_retro(p, "two", NO_TOPICS + on_page("identity/session", requirement("AUTH-01", "Works", "modified")))
        p.run("archive", "two")
        text = self.page.read_text()
        self.assertEqual((text.count("by [one]"), text.count("by [two]")), (1, 1))
        p.run("design", "--lint")

    def test_two_changes_of_the_same_block(self) -> None:
        p = self.p
        p.sh("git checkout -qb both")
        change = NO_TOPICS + on_page("identity/session", requirement("AUTH-01", "Works", "modified"))
        docs_to_retro(p, "one", change)
        docs_to_retro(p, "two", change.replace("idle sessions", "old sessions"))         # on top of what `one` signed
        docs_to_retro(p, "three", NO_TOPICS + on_page("identity/session", requirement("AUTH-03")))
        out = p.run("archive", "one", ok=False).stdout
        self.assertIn("base drift: 'AUTH-01' on app/identity/session.md changed since the design was approved", out)
        p.run("archive", "two")
        p.run("archive", "three")                                            # another block of the page: no drift

    def test_a_page_goes_with_its_last_block(self) -> None:
        p = self.p
        gone = "Change: removed\n\nReason: unused\n\nMigration: none\n"
        write_area(p, "identity/other", "OTH")
        commit(p)
        docs_to_retro(p, "end", NO_TOPICS + "## Page: app/identity/session.md\n\n## Overview\n\n### Purpose\n" + gone
                           + "\n## Requirements\n\n### Requirement: [AUTH-01] Works\n" + gone)
        p.run("archive", "end")
        self.assertFalse(self.page.exists())
        listed = (p.tmp / "docs/design/app/index.md").read_text()
        self.assertEqual(("(identity/session.md)" in listed, "- [identity/other](identity/other.md)" in listed), (False, True))
        p.run("design", "--lint")

    def test_what_archive_would_refuse_is_refused_before_approval(self) -> None:
        p = self.p
        p.run("new", "x", "--track", "lite")
        two = "### Session\nChange: added\n\nText.\n\n### session\nChange: added\n\nText.\n"
        record(p, "x", {8: NO_TOPICS + "## Page: app/identity/session.md\n\n## Data\n\n" + two})
        p.run("set", "x", "skip_specs", "true")
        self.assertIn("is changed twice", p.run("check", "x", "record", ok=False).stdout)
        gone = "## Page: app/identity/session.md\n\n## Overview\n\n### Purpose\nChange: removed\n\nReason: x\n\nMigration: none\n"
        record(p, "x", {8: NO_TOPICS + gone})
        self.assertIn("so its 'Purpose' can't be removed", p.run("check", "x", "record", ok=False).stdout)

    def test_a_superseded_decision_shows_in_the_older_record(self) -> None:
        p = self.p
        decision = "### D1: Use a cookie\n- Why: x\n- Decided by: Ravi\n- Costly to reverse: no\n{0}\n" + NAMED_LINES
        docs_to_retro(p, "one", ADD_REQUIREMENT, {6: decision.format("")})
        p.run("new", "two", "--track", "lite")
        p.run("set", "two", "kind", "docs")
        newer = {6: decision.format("- Supersedes: one/D1\n"), 8: NO_TOPICS + on_page("identity/session", requirement("AUTH-05"))}
        record(p, "two", newer)
        self.assertIn("but one is not built, so nothing relies on that decision", p.run("check", "two", ok=False).stdout)
        p.run("archive", "one")
        body = p.record("one").read_text().split("\n## ", 1)[1]
        self.approve("two", newer, new=False)
        p.run("phase", "two", "retro")
        p.write("specmaker/changes/two/retro.md", RETRO)
        self.commit()
        self.assertNotIn("Superseded", self.head("one"))
        p.run("archive", "two")
        self.assertIn("| Superseded decisions | D1 by two/D1 |", self.head("one"))
        self.assertEqual(p.record("one").read_text().split("\n## ", 1)[1], body)
        p.run("audit", "--allow-unsigned")

    def test_an_accepted_departure_is_shown_in_the_master(self) -> None:
        p = self.p
        p.run("new", "one", "--track", "lite", "--kind", "docs")
        record(p, "one", {8: ADD_REQUIREMENT})
        ws = Workspace(p.tmp / "specmaker")
        known = [Known("app/identity/session.md", "AUTH-04", "sessions end\nafter 40 minutes"), Known("", "", "no log is kept")]
        after, _, problems = apply_changes(ws, load_master(ws).pages, load_record(ws.change("one")).changes, "one", known)
        self.assertEqual(problems, [])
        block = next(b for b in after["app/identity/session.md"].blocks if b.key == "AUTH-04")
        self.assertEqual(block.known, ("sessions end after 40 minutes",))
        last = after["index.md"].blocks[-1]
        self.assertEqual((last.group, last.title, last.known), ("Not covered yet", "Known differences", ("no log is kept",)))


class Drop(Case):
    def test_a_draft_is_deleted(self) -> None:
        p = self.p
        p.run("new", "idea", "--track", "lite")
        self.assertIn("would be deleted", p.run("archive", "idea", "--dropped", "no need", "--dry-run").stdout)
        self.assertTrue(p.record("idea").exists())
        p.run("archive", "idea", "--dropped", "no need")
        self.assertFalse(p.record("idea").exists() or p.change("idea").exists())
        p.run("new", "idea", "--track", "lite")

    def test_what_a_person_approved_stays_on_record(self) -> None:
        p = self.p
        self.approve("idea")
        master = self.page.read_text()
        self.assertIn("ask idea drop", p.run("archive", "idea", "--dropped", "no need", ok=False).stderr)
        self.assertTrue(p.change("idea").exists())
        self.assertIn("nothing was signed or agreed yet", (p.run("new", "raw", "--track", "lite"), self.drop("raw", ok=False))[1])
        self.assertIn("--reason: is required", p.run("ask", "idea", "drop", ok=False).stdout)
        self.assertIn("DROPPING idea", p.run("ask", "idea", "drop", "--reason", "no need").stdout)
        self.drop("idea")
        self.assertEqual(self.page.read_text(), master)
        self.assertIn("| Status | Dropped |", self.head("idea"))
        self.assertIn("| Reason | no need |", self.head("idea"))
        folder = next((p.tmp / "specmaker/archive").iterdir())
        self.assertEqual(json.loads((folder / "change.json").read_text())["dropped"]["by"], "Ravi")
        self.assertIn("change dropped by Ravi", (folder / "ledger.md").read_text())
        p.run("audit", "--allow-unsigned")
        p.run("design", "--lint")

    def test_files_go_back_first(self) -> None:
        p = self.p
        self.approve("idea")
        p.write("src/app.py", "x = 2\n")
        p.write("src/new.py", "y = 1\n")
        self.assertIn("src/app.py\n    src/new.py", self.drop("idea", ok=False))
        self.assertIn("src/other.py is as it would be without the change",
                      self.drop("idea", "src/app.py", "src/new.py", "src/other.py", ok=False))
        self.assertIn("unchanged:<name>", p.run("ask", "idea", "drop", "--reason", "x", "--accept", "src/app.py", "x", ok=False).stderr)
        (p.tmp / "src/new.py").unlink()
        self.drop("idea", "src/app.py")
        folder = next((p.tmp / "specmaker/archive").iterdir())
        said = json.loads(next((folder / "approvals").iterdir()).read_text())
        self.assertEqual(said["accepted"], [{"type": "unchanged", "name": "src/app.py", "reason": "others use it"}])
        self.assertIn("src/app.py accepted as it is: others use it", (folder / "ledger.md").read_text())

    def test_built_code_is_rewound_first(self) -> None:
        p = self.p
        self.approve("idea", {7: LITE[7].replace("`src/session.py`", "`src/session.py`, `src/app.py`"), 8: ADD_REQUIREMENT})
        p.run("sprint-start", "idea", "1")
        self.commit()
        p.write("src/session.py", "y = 1\n")
        self.commit()
        self.assertIn("ask idea rewind --to change", self.drop("idea", ok=False))
        sign(p, "rewind", "--to", "change", cid="idea")
        self.assertFalse((p.tmp / "src/session.py").exists())
        self.drop("idea")
        p.run("audit", "--allow-unsigned")

    def test_a_feature_is_started_again_under_a_new_id(self) -> None:
        p = self.p
        planned(p, "the-plan", roadmap(milestone("m1-a", row("idea")), milestone("m2-b", row("next", needs="idea"))))
        self.approve("idea")
        self.assertIn("only a dropped feature", p.run("new", "idea", "--again", ok=False).stderr)
        self.assertIn("was never started", p.run("new", "other", "--again", ok=False).stderr)
        self.drop("idea")
        self.assertRegex(p.run("roadmap").stdout, r"idea\s+dropped")
        self.assertIn("an ID is used once", p.run("new", "idea", ok=False).stderr)
        self.commit()
        merge = "git checkout -q main && git merge -q both && git checkout -q both"
        p.sh("git branch -M main && git checkout -qb both")
        p.run("new", "next", "--track", "lite", "--kind", "docs")
        record(p, "next", {8: ADD_REQUIREMENT})
        p.run("phase", "next", "accredit")
        reviews(p, "next")

        def waits(why: str) -> None:
            self.assertIn(why, p.run("ask", "next", "design", ok=False).stdout)
        waits("'idea' was dropped: start it again")
        p.run("new", "idea", "--again", "--track", "lite")
        self.assertIn("| Feature | idea |", self.head("idea-2"))
        self.assertIn("| Epic | m1-a |", self.head("idea-2"))
        self.assertRegex(p.run("roadmap").stdout, r"idea\s+propose, as idea-2")
        waits("'idea-2' isn't archived yet")
        p.run("set", "idea-2", "kind", "docs")
        self.approve("idea-2", {8: NO_TOPICS + on_page("identity/session", requirement("AUTH-09"))}, new=False)
        self.drop("idea-2")
        p.run("new", "idea-2", "--again", "--track", "lite")                 # any attempt names the feature
        self.approve("idea-3", {8: NO_TOPICS + on_page("identity/session", requirement("AUTH-09"))}, new=False)
        p.run("phase", "idea-3", "retro")
        p.write("specmaker/changes/idea-3/retro.md", RETRO)
        self.commit()
        self.assertIn("milestone 'm1-a' complete", p.run("archive", "idea-3").stdout)
        self.commit()
        waits("'idea-3' is archived here, and not on main yet")
        p.sh(merge)
        sign(p, "design", cid="next")

    def test_a_missing_need_is_named(self) -> None:
        p = self.p
        planned(p, "the-plan", roadmap(milestone("m1", row("next", needs="nowhere"), row("nowhere"))))
        p.run("new", "next", "--track", "lite", "--kind", "docs")
        record(p, "next", {8: ADD_REQUIREMENT})
        p.run("phase", "next", "accredit")
        reviews(p, "next")
        self.assertIn("'nowhere' was never started", p.run("ask", "next", "design", ok=False).stdout)


class StartingAgain(Case):
    def lose_workspace(self) -> None:
        p = self.p
        docs_to_retro(p, "built", ADD_REQUIREMENT)
        p.run("archive", "built")
        p.run("new", "half", "--track", "lite")
        self.commit()
        shutil.rmtree(p.tmp / "specmaker")

    def entries(self) -> dict:
        return json.loads((self.p.tmp / "specmaker/old-records.json").read_text())

    def test_the_master_stays_and_the_records_become_history(self) -> None:
        p = self.p
        self.lose_workspace()
        master = {f: f.read_text() for f in (p.tmp / "docs/design").rglob("*.md")}
        out = p.run("init").stdout
        self.assertIn("never built: half (Draft)", out)
        self.assertEqual({f: f.read_text() for f in (p.tmp / "docs/design").rglob("*.md")}, master)
        self.assertEqual({k: v["status"] for k, v in self.entries().items()}, {"built": "Settled", "half": "Draft"})
        unsigned(p)
        p.run("design", "--lint")
        self.assertIn("old record(s) never built: half", p.run("doctor").stdout)
        before = self.entries()
        p.run("init")                                                        # written once
        self.assertEqual(self.entries(), before)
        # work goes on, based on the master
        self.assertIn("an ID is used once", p.run("new", "built", ok=False).stderr)
        docs_to_retro(p, "more", NO_TOPICS + on_page("identity/session", requirement("AUTH-08")))
        p.run("archive", "more")

    def test_never_built_ones_are_dropped_or_started_again(self) -> None:
        p = self.p
        self.lose_workspace()
        p.run("init")
        unsigned(p)
        self.assertIn("was built", p.run("archive", "built", "--dropped", "x", ok=False).stderr)
        p.run("new", "half", "--again", "--track", "lite")
        self.assertIn("| Status | Dropped |", self.head("half"))
        self.assertIn("started again as half-2", self.head("half"))
        self.assertEqual(self.entries()["half"]["dropped"]["again"], "half-2")
        p.run("design", "--lint")
        self.assertNotIn("never built", p.run("doctor").stdout)

    def test_dropping_an_old_record_needs_no_change_folder(self) -> None:
        p = self.p
        self.lose_workspace()
        p.run("init")
        p.run("archive", "half", "--dropped", "no | need")
        self.assertIn("| Reason | no \\| need |", self.head("half"))
        self.assertIn("already", p.run("archive", "half", "--dropped", "x", ok=False).stderr)
        p.run("design", "--lint")

    def test_history_is_not_edited(self) -> None:
        p = self.p
        self.lose_workspace()
        p.run("init")
        f = p.record("built")
        good = f.read_text()
        for old, new in (("The smallest change", "A change"), ("Settled", "Built"), ("| Kind | docs |", "| Kind | code |"),
                         ("| Feature | built |", "| Feature | built |\n| Reason | x |")):
            f.write_text(good.replace(old, new, 1))
            self.assertIn("is an old record and was changed", p.run("design", "--lint", ok=False).stdout, old)
        f.unlink()
        self.assertIn("but is gone: restore it from Git", p.run("design", "--lint", ok=False).stdout)

    def test_another_format_stops_before_anything_is_created(self) -> None:
        p = self.p
        shutil.rmtree(p.tmp / "specmaker")
        (p.tmp / "AGENTS.md").unlink(missing_ok=True)
        p.write("docs/design/overview.md", "# Ours\n")
        p.write("docs/design/app/pay.md", "# Pay\n\nWe pay.\n")
        p.write("docs/design/.pages", "x\n")
        out = p.run("init", ok=False).stderr
        self.assertIn("docs/design/overview.md: no page or record", out)
        self.assertRegex(out, r"docs/design/app/pay\.md line \d+: ")
        self.assertNotIn(".pages", out)
        self.assertFalse((p.tmp / "specmaker").exists() or (p.tmp / "AGENTS.md").exists())

    def test_records_that_main_does_not_have_are_no_history(self) -> None:
        p = self.p
        self.lose_workspace()
        f = p.record("built")
        f.write_text(re.sub("Settled", "Built", f.read_text(), count=1))
        self.assertIn("docs/design/decisions/built.md", p.run("init", ok=False).stderr)
        self.assertFalse((p.tmp / "specmaker").exists())


if __name__ == "__main__":
    unittest.main()

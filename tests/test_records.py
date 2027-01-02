"""The decision record: its sections, their order, its header, and section 8 against the master (design 3.6)."""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from planning import milestone, roadmap, row
from support import (
    BACKLOG,
    CHALLENGE,
    CHANGES,
    FULL,
    LITE,
    NAMED_LINES,
    NO_TOPICS,
    PACKAGE,
    Project,
    design,
    docs_to_retro,
    on_page,
    record,
    requirement,
    reviews,
    sign,
    start,
    write_area,
)

from ayuna_specmaker.checks.record import FIELDS, WORDS
from ayuna_specmaker.model.blocks import read_page, write_page
from ayuna_specmaker.model.header import read_head, write_head
from ayuna_specmaker.model.record import SECTIONS, parse_record

COSTLY = ("### D1: Keep it in the cookie store\n- Why: x\n- Decided by: Ravi\n- Consequences: x\n- Supersedes: none\n"
          "- Costly to reverse: yes\n\n#### Option 1: cookie store\nCheap.\n\n#### Option 2: Redis\nNew service.\n\n" + NAMED_LINES)


def key_decision(names: str) -> str:
    return f"\n## Page: index.md\n\n## Key decisions\n\n### Sessions\nChange: added\n\nKept in the cookie store ({names}).\n"
ROW = "| AUTH-01 | G1 | Sessions never end | None found in the code | Kept |\n"


class RecordCase(unittest.TestCase):
    track = "full"

    def setUp(self) -> None:
        self.p = p = Project()
        self.addCleanup(p.cleanup)
        start(p, branch="")
        p.run("new", "session-expiry", "--track", self.track)
        if self.track == "full":
            design(p)

    def errors(self, sections: dict[int, str], cid: str = "session-expiry") -> str:
        record(self.p, cid, sections)
        return self.p.run("check", cid, "record", ok=None).stdout

    def refused(self, sections: dict[int, str], *says: str) -> None:
        out = self.errors(sections)
        for text in says:
            self.assertIn(text, out)
        self.assertIn("FAIL", out)

    def fine(self, sections: dict[int, str]) -> None:
        self.assertIn("record: PASS (0 error(s), 0 warning(s))", self.errors(sections))


class FullRecord(RecordCase):
    def test_every_section_and_field_is_answered(self) -> None:
        self.fine({})
        for n in SECTIONS:
            body = {k: v for k, v in FULL.items() if k != n}
            record(self.p, base=body)
            self.assertIn(f"section {n} ({SECTIONS[n]}) is missing",
                          self.p.run("check", "session-expiry", "record", ok=False).stdout)
        self.refused({2: ""}, "section 2 (Impact) is empty")
        self.refused({2: "none\n"}, "says 'none' without the reason")
        self.fine({2: "None: nothing existing is touched.\n"})
        for n, names in ((n, x) for n, x in FIELDS["full"].items() if n in SECTIONS):
            for name in names:
                heading = f"### {name.capitalize()}"
                self.assertIn(heading, FULL[n])
                self.refused({n: FULL[n].replace(heading, "### Other")}, f"needs '{heading}'")
        self.refused({1: re.sub(r"(### Users\n).*\n", r"\1", FULL[1])}, "'### Users' in section 1 (Why) is empty")
        self.refused({5: FULL[5].replace("An absolute lifetime logs out active users.", "N/A")}, "'### Alternatives' in section 5")
        self.fine({5: FULL[5].replace("An absolute lifetime logs out active users.", "N/A: the store decides it.")})

    def test_contradictions_and_named_lines_are_never_blank(self) -> None:
        self.refused({3: CHALLENGE + ROW + "\nContradictions:\n"}, "the line 'Contradictions:'")
        self.refused({3: CHALLENGE + ROW}, "the line 'Contradictions:'")
        self.fine({3: CHALLENGE + ROW + "\nContradictions: L-003 said 20 minutes; Ravi settled 30\n"})
        self.refused({6: FULL[6].replace("New dependencies or services: none", "New dependencies or services:")},
                     "the line 'New dependencies or services:'")
        self.refused({6: FULL[6].replace("data or payments: no", "data or payments: maybe")}, "must say yes or no")

    def test_decisions(self) -> None:
        self.refused({6: NAMED_LINES}, "section 6 lists no decision")
        self.fine({6: "None: the design leaves no choice.\n\n" + NAMED_LINES})
        for name in ("Why", "Decided by", "Consequences", "Supersedes", "Costly to reverse"):
            self.refused({6: re.sub(rf"- {name}: .*\n", "", FULL[6])}, f"D1 needs '- {name}: ...'")
        self.refused({6: FULL[6].split("New dep")[0] + FULL[6]}, "D1 is in section 6 twice")
        self.refused({6: FULL[6].replace("Supersedes: none", "Supersedes: add-export/D2")}, "add-export/D2, which doesn't exist")
        self.refused({6: FULL[6].replace("Supersedes: none", "Supersedes: session-expiry/D3")}, "of this same record")

    def test_a_costly_decision_compares_options_and_reaches_the_master(self) -> None:
        self.refused({6: COSTLY}, "section 8 must add or change a block under 'Key decisions'")
        self.refused({6: COSTLY, 8: CHANGES + key_decision("session-expiry/D2")}, "names session-expiry/D1")
        self.fine({6: COSTLY, 8: CHANGES + key_decision("session-expiry/D1")})
        self.refused({6: COSTLY.replace("#### Option 2", "#### Also"), 8: CHANGES + key_decision("session-expiry/D1")},
                     "compare at least two")

    def test_six_topics_are_answered(self) -> None:
        for line in CHANGES.split("\n\n")[0].splitlines():
            topic = line[2:].split(":")[0]
            if topic == "Structure":
                continue                    # the block of the component answers it
            self.refused({8: CHANGES.replace(line + "\n", "").replace(line, "")}, f"section 8 doesn't answer '{topic.lower()}'")
        self.refused({8: CHANGES.replace("N/A: nothing new", "N/A", 1)}, "'cross-cutting: N/A' needs the reason")
        self.refused({8: "- Colours: N/A: none\n" + CHANGES}, "'colours' is no topic")
        self.fine({8: CHANGES.replace("- Data: N/A: the session keeps its fields\n", "")
                   + "\n## Page: app/identity/session.md\n\n## Data\n\n### Session\nChange: added\n\nHas `last_seen`.\n"})

    def test_blocks_are_read_in_two_places(self) -> None:
        for text, says in (("see [the code](../src/x.py)", "relative link"), ("![d](d.png)", "relative link"),
                           ("see [above](#idle)", "relative link"), ('<a href="x.md">x</a>', "relative link"),
                           ("Known difference: x", "only the script writes"),
                           ("Last changed by [x](../decisions/x.md)", "only the script writes")):
            self.refused({8: CHANGES.replace("Keeps a signed-in", f"{text}\n\nKeeps a signed-in")}, says)
        self.fine({8: CHANGES.replace("Keeps a signed-in", "See [RFC](https://example.com/rfc). Keeps a signed-in")})

    def test_blocks_fit_the_pages(self) -> None:
        page = "\n## Page: {0}\n\n## {1}\n\n### X\nChange: added\n\nText.\n"
        for where, group, says in (("notes.md", "Overview", "is no page of the master"), ("app/A_B.md", "Data", "is no page of the master"),
                                   ("decisions/x.md", "Data", "is no page of the master"),
                                   ("../README.md", "Overview", "is no page of the master"),
                                   ("index.md", "Requirements", "is no group of index.md"),
                                   ("decisions/index.md", "Overview", "no component is called"),
                                   ("app/contracts/api.md", "Data", "is no page of the master"),
                                   ("app/identity/session.md", "Requirements", "requirements, and only they"),
                                   ("app/identity/token.md", "Data", "needs the block 'Purpose'")):
            self.refused({8: CHANGES + page.format(where, group)}, says)
        self.refused({8: CHANGES + page.format("index.md", "Structure") * 2}, "is changed twice")
        self.refused({8: CHANGES.replace("Change: added\n", "", 1)}, "needs the line 'Change: added'")
        self.refused({8: CHANGES + page.format("index.md", "Structure").replace("Text.", "")}, "has no text")

    def test_links_of_the_other_sections_stay_inside_the_design(self) -> None:
        for target, says in (("../../../src/x.py", "leaves docs/design/"), ("/etc/x", "leaves docs/design/"),
                             ("../app/nope.md", "leads to no page"), ("x.md", "leads to no page")):
            self.refused({2: f"Touches [this]({target}).\n"}, says)
        self.fine({2: "Touches [the master](../index.md#x), [itself](session-expiry.md) and [a site](https://example.com).\n"})

    def test_form(self) -> None:
        self.refused({2: "x\n\n## Notes\nx\n"}, "'## Notes' is no section of a record")
        self.refused({4: FULL[4] + "\n## 2. Impact\nAgain.\n"}, "section 2 is here twice")
        self.refused({5: FULL[5] + "\n```text\nnever closed\n"}, "never closed")
        out = self.errors({2: "word " * (WORDS[2] + 1) + "\n", 7: FULL[7].replace("One phase.", "TBD")})
        self.assertIn(f"section 2 has {WORDS[2] + 1} words (limit {WORDS[2]})", out)
        self.assertIn("(section 7) leaves something open: 'TBD'", out)

    def test_only_the_script_writes_the_header(self) -> None:
        f = self.p.record()
        text = f.read_text()
        for old, new in (("| Draft |", "| Approved |"), ("# Session expiry", "# Other"), ("| Kind | code |", "| Kind | code |\n| By | me |")):
            f.write_text(text.replace(old, new, 1))
            self.assertIn("written only by the script", self.p.run("check", "session-expiry", "record", ok=False).stdout)
        self.p.run("set", "session-expiry", "title", "Idle | sessions, says a@b.example")
        self.p.run("check", "session-expiry", "record")
        head = f.read_text().split("\n## ")[0]
        self.assertIn("# Idle \\| sessions, says (e-mail left out)", head)
        self.assertNotIn("a@b.example", head)

    def test_the_header_follows_the_change(self) -> None:
        p, f = self.p, self.p.record()
        def rows() -> dict[str, str]:
            return read_head(f.read_text())[1]
        self.assertEqual(rows(), {"Status": "Draft", "Kind": "code", "Feature": "session-expiry"})
        p.write("docs/design/roadmap.md", roadmap(milestone("m1-login", row("session-expiry"))))
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        body = f.read_text().split("## 1.")[1]
        p.run("phase", "session-expiry", "scrum")
        p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG)
        sign(p, "design")
        self.assertEqual((rows()["Status"], rows()["Epic"], rows()["Approved by"][:6]), ("Approved", "m1-login", "Ravi, "))
        self.assertEqual(f.read_text().split("## 1.")[1], body)
        self.assertEqual(p.state()["approval"]["lock"].keys(), {"record"})
        self.assertNotIn("THE DESIGN CHANGED", p.run("status", "session-expiry").stdout)      # the header isn't part of it
        p.run("cr", "add", "session-expiry", "--title", "t", "--by", "PM")
        sign(p, "request", "CR-001", "--outcome", "amend", "--reason", "r")
        p.run("amend", "session-expiry", "--reason", "15 minutes, not 30", "--cr", "CR-001")
        self.assertEqual((rows()["Status"], rows()["Reason"]), ("Draft, amended", "15 minutes, not 30"))
        self.assertNotIn("Approved by", rows())


class Order(RecordCase):
    def setUp(self) -> None:
        self.p = p = Project()
        self.addCleanup(p.cleanup)
        start(p, branch="")
        p.run("new", "session-expiry")

    def test_sections_6_to_8_wait_until_ideate_is_finished_once(self) -> None:
        p = self.p
        for n in (6, 7, 8):
            self.refused({6: "", 7: "", 8: "", n: FULL[n]}, f"section {n} has content, but ideate isn't finished")
        p.run("phase", "session-expiry", "propose", ok=False)
        design(p)
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        p.run("phase", "session-expiry", "scrum")
        p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG)
        sign(p, "design")
        p.run("cr", "add", "session-expiry", "--title", "t", "--by", "PM")
        sign(p, "request", "CR-001", "--outcome", "amend", "--reason", "r")
        p.run("amend", "session-expiry", "--reason", "new goal", "--cr", "CR-001", "--to", "ideate")       # its text stays
        p.run("check", "session-expiry", "record")

    def test_a_change_from_lite_keeps_its_text(self) -> None:
        p = self.p
        p.run("new", "small", "--track", "lite")
        record(p, "small", {8: NO_TOPICS + on_page("a", requirement("A-01"), new=True)})
        p.run("set", "small", "track", "full")
        self.assertEqual(p.state("small")["phase"], "ideate")
        self.assertNotIn("ideate isn't finished", p.run("check", "small", "record", ok=False).stdout)

    def test_a_fresh_record_has_no_content(self) -> None:
        out = self.p.run("check", "session-expiry", "record", ok=False).stdout
        for n in range(6, 9):
            self.assertNotIn(f"section {n}", out)


class LiteRecord(RecordCase):
    track = "lite"

    def test_short_by_design(self) -> None:
        good = {**LITE, 3: CHALLENGE + ROW.replace("AUTH", "A") + "\nContradictions: none\n", 8: NO_TOPICS + on_page("a", requirement("A-01"), new=True)}
        self.fine(good)
        for n in SECTIONS:
            self.refused({**good, n: ""}, "section 6 lists no decision" if n == 6 else f"section {n} ({SECTIONS[n]}) is empty")
        blank = parse_record((PACKAGE / "templates/record-lite.md").read_text())
        self.refused({**good, 6: blank.text(6)}, "section 6 lists no decision")                    # as the template has it
        self.refused({**good, 8: good[8].replace("- Interfaces: N/A: no contract changes\n", "")}, "doesn't answer 'interfaces'")
        self.fine({**good, 6: "### D1: x\n- Why: y\n- Decided by: Ravi\n- Costly to reverse: no\n\n" + NAMED_LINES})
        self.refused({**good, 6: "### D1: x\n- Why: y\n- Decided by: Ravi\n\n" + NAMED_LINES}, "D1 needs '- Costly to reverse: ...'")
        self.refused({**good, 6: "### D1: x\n- Why: y\n- Decided by: Ravi\n- Costly to reverse: maybe\n\n" + NAMED_LINES}, "must say yes or no")
        service = NAMED_LINES.replace("services: none", "services: PostgreSQL")
        for given in (service, service.replace("services: PostgreSQL", "services:\n  - PostgreSQL")):
            self.refused({**good, 6: "none, because x\n\n" + given}, "under 'Technology and deployment'")

    def test_a_docs_change_needs_no_approach_and_no_build(self) -> None:
        self.p.run("set", "session-expiry", "kind", "docs")
        body = {n: LITE[n] for n in (1, 2, 3, 4, 6)}
        record(self.p, base={**body, 8: NO_TOPICS + on_page("a", requirement("A-01"), new=True)})
        self.p.run("check", "session-expiry", "design")


class Templates(unittest.TestCase):
    """The templates say what the checks ask for."""

    def test_sections_fields_and_limits(self) -> None:
        for track in ("full", "lite"):
            text = (PACKAGE / f"templates/record-{track}.md").read_text()
            r = parse_record(text)
            self.assertEqual((list(r.sections), r.odd, r.changes), (list(SECTIONS), (), ()), track)
            for n, words in ((n, w) for n, w in WORDS.items() if n in SECTIONS):
                self.assertIn(f"At most {words} words", r.text(n), (track, n))
            for n, names in FIELDS[track].items():
                for name in names:
                    self.assertIsNotNone(r.field(n, name), (track, n, name))
            self.assertNotRegex(text, r"(?m)^ {1,3}[-*] ", "nested lists use four spaces")


class Pages(unittest.TestCase):
    """Reading and writing a page of the master loses nothing."""

    def test_round_trip(self) -> None:
        page = ("# a/b\n\n## Overview\n\n### Purpose\n\nText.\n\n```text\n### Not a block\n## Data\n```\n\n"
                "Known difference: the limit is 20, not 30\n\nKnown difference: no log\n\nLast changed by [x](../../decisions/x.md)\n\n"
                "## Data\n\n### Table\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
        got, odd = read_page("app/a/b.md", page)
        self.assertEqual(odd, [])
        self.assertEqual([(b.key, b.known, b.by) for b in got.blocks],
                         [("purpose", ("the limit is 20, not 30", "no log"), "x"), ("table", (), "")])
        self.assertEqual(write_page("app/a/b.md", got), page)

    def test_what_would_be_lost_is_reported(self) -> None:
        good = "# a\n\n## Overview\n\n### Purpose\n\nText.\n"
        for bad, says in ((good.replace("# a\n", ""), "must start with a '# ' title"), (good + "\n## Other\n\n### X\n\ny\n", "no group"),
                          (good + "\n## Overview\n\n### X\n\ny\n", "out of order or here twice"),
                          (good + "\n### purpose\n\ny\n", "twice"), (good.replace("### P", "Loose.\n\n### P"), "in no block")):
            self.assertIn(says, str(read_page("app/a.md", bad)[1]), bad)

    def test_header_cells(self) -> None:
        rows = {"Status": "Draft", "Reason": "a | b\nc"}
        head = write_head("T | t", rows)
        self.assertEqual(read_head(head + "## 1. Why\n"), ("T | t", {"Status": "Draft", "Reason": "a | b c"}))


class MasterLint(unittest.TestCase):
    def test_links_ids_and_records(self) -> None:
        p = Project()
        self.addCleanup(p.cleanup)
        start(p, branch="")
        def lint() -> str:
            return p.run("design", "--lint", ok=None).stdout
        page = write_area(p, "a", "A")
        self.assertIn("PASS", lint())
        good = page.read_text()
        page.write_text(good.replace("Behaviour of a,", "See [code](../../../src/a.py). Behaviour of a,"))
        self.assertIn("leaves docs/design/", lint())
        page.write_text(good.replace("Behaviour of a,", "See [b](b.md). Behaviour of a,"))
        self.assertIn("leads to no page or record", lint())
        page.write_text(good)
        p.write("docs/design/app/b.md", good.replace("# a", "# b", 1))
        out = lint()
        self.assertIn("[A-01] is defined more than once", out)
        self.assertIn("the list at its end is not up to date", out)
        (p.tmp / "docs/design/app/b.md").unlink()
        p.write("docs/design/decisions/stray.md", write_head("Stray", {"Status": "Built"}) + "## 1. Why\n\nx\n")
        self.assertIn("belongs to no change of this workspace", lint())
        self.assertIn("FAIL  design", p.run("doctor", ok=False).stdout)

    def test_a_removed_id_is_never_used_again(self) -> None:
        p = Project()
        self.addCleanup(p.cleanup)
        start(p, branch="")
        write_area(p, "a", "A")
        gone = "### Requirement: [A-01] Works\nChange: removed\n\nReason: unused\n\nMigration: none\n"
        docs_to_retro(p, "trim", NO_TOPICS + on_page("a", requirement("A-02"), gone))
        p.run("archive", "trim")
        p.run("new", "back", "--track", "lite")
        record(p, "back", {8: NO_TOPICS + on_page("a", requirement("A-01"))})
        self.assertIn("[A-01] was removed by trim, and its ID is never used again", p.run("check", "back", "record", ok=False).stdout)
        self.assertEqual(json.loads(p.run("design", "--json").stdout)["app/a"][0]["id"], "A-02")


if __name__ == "__main__":
    unittest.main()

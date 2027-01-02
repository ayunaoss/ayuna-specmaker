"""A design that leaves something out, or hides what it changes, isn't signed (design 4.2, 4.3, 4.7).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from planning import milestone, roadmap, row
from support import BACKLOG, CHANGES, FULL, LITE, Project, design, ready, record, reviews, start, write_sections
from test_rework import CID, FIELDS, HEAD, IMPACT, TOPICS, changed, sections
from test_rework import Case as Chain
from test_unknowns import HEADER, unknowns

WIDE = "\n## Page: index.md\n\n## {}\n\n### Errors\nChange: added\n\nA function returns an error code.\n\nApplies to: lib-a\n"


class Components(Chain):
    def lint(self, name: str, fields: str, says: str) -> None:
        f = self.p.tmp / f"docs/design/{name}/index.md"
        was = f.read_text()
        self.assertIn(FIELDS[name], was)
        f.write_text(was.replace(FIELDS[name], fields))
        self.assertIn(says, self.out("design", "--lint"), fields)
        f.write_text(was)

    def test_no_line_of_a_component_goes_unread(self) -> None:
        kind = "- Kind: library\n- Path: libs/lib-c\n"
        for fields in ("- Depends on:\n  - lib-a\n", "- Depends on: lib-a,\n  lib-b\n", "- Dependencies: lib-a\n", "- Needs: lib-a\n", "- Uses:\n    - lib-b/calls\n"):
            self.lint("lib-c", kind + fields, "isn't read")


class Impact(Chain):
    def rows(self, text: str, rows: str = "") -> str:
        """The check of a design with this section 8 and this table."""
        write_sections(self.p.record(CID), {**LITE, **sections("lib-a", text=text), 2: IMPACT + HEAD + rows})
        return self.out("check", CID, "record", ok=None)

    def setUp(self) -> None:
        super().setUp()
        self.p.run("new", CID, "--track", "lite")

    def test_evidence_is_a_line_of_the_code_it_speaks_of(self) -> None:
        a = "| lib-a | libs/lib-a | section 8 changes its design | rework | S1 |\n"
        for at, says in (("specmaker/project.md:1", "not in libs/lib-b, where this is built"), ("libs/lib-c/c.py:1", "not in libs/lib-b"), ("libs/lib-b/b.py:99999", "the file has 1 lines"),
                         ("libs/lib-b:1", "no file is there"), ("libs/lib-b/b.py", "names no line")):
            self.assertIn(says, self.rows(changed("lib-a"), a + f"| lib-b | libs/lib-b | depends on lib-a | not affected | code:{at} shows it |\n"), at)

    def test_what_depends_on_a_component_that_a_rule_hits_has_a_row(self) -> None:
        for group in ("Cross-cutting", "Structure"):
            said = self.rows(TOPICS + WIDE.format(group).lstrip())
            self.assertIn("| lib-a | libs/lib-a | 'Errors' applies to it | | |", said, group)
            self.assertIn("| lib-b | libs/lib-b | depends on lib-a | | |", said, group)

    def test_a_contract_that_only_the_code_has_is_not_replaced_unseen(self) -> None:
        p = self.p
        p.write(f"specmaker/changes/{CID}/contracts/lib-b/calls.json", "{}\n")
        self.assertNotIn("its contract `calls` changes", self.rows(changed("lib-c")))
        p.write(f"specmaker/changes/{CID}/contracts/lib-b/calls.json", '{"all": "different"}\n')
        said = self.rows(changed("lib-c"))
        self.assertIn("its contract `calls` changes", said)
        self.assertIn("| app-b | apps/app-b | uses `lib-b/calls` | | |", said)

    def test_a_confirmed_row_follows_the_design(self) -> None:
        self.assertIn("the row of lib-a (libs/lib-a) doesn't say under Because: section 8 changes its design",
                      self.rows(changed("lib-a"), "| lib-a | libs/lib-a | Dana said so | rework | S1 |\n"))


class First(unittest.TestCase):
    """The order: idea, impact, design."""

    def setUp(self) -> None:
        self.p = ready(lambda p: (start(p), p.run("new", CID)))
        self.addCleanup(self.p.cleanup)

    def said(self, *args: str, ok: bool | None = False) -> str:
        r = self.p.run(*args, ok=ok)
        return r.stdout + r.stderr

    def test_a_detour_over_lite_skips_no_ideate(self) -> None:
        self.p.run("set", CID, "track", "lite")
        self.p.run("set", CID, "track", "full")
        record(self.p)
        self.assertIn("ideate", self.said("check", CID, "record"))

    def test_no_contract_is_drafted_before_the_impact_is_confirmed(self) -> None:
        write_sections(self.p.record(CID), {2: FULL[2]})
        self.p.write(f"specmaker/changes/{CID}/contracts/app/api.yaml", "openapi: 3.1.0\n")
        self.assertIn("drafts in contracts/", self.said("impact", CID, "--confirm", "yes"))

    def test_a_confirmation_has_words(self) -> None:
        write_sections(self.p.record(CID), {2: FULL[2]})
        self.assertIn("needs the user's own words", self.said("impact", CID, "--confirm", " ."))


class Open(unittest.TestCase):
    def setUp(self) -> None:
        self.p = ready(lambda p: (start(p), p.run("new", CID), design(p)))
        self.addCleanup(self.p.cleanup)

    def no(self, part: dict[int, str], says: str) -> None:
        record(self.p, sections=part)
        self.assertIn(says, self.p.run("check", CID, "design", ok=False).stdout)

    def test_no_unknown_stays_unseen(self) -> None:
        first = HEADER + "| U1 | Store? | AUTH-01 | resolve | Redis; Source: L-001 |\n"
        for body, says in (("We don't know whether it can stream.", "lists no unknowns"), (first + "\nAnd:\n\n" + HEADER + "| U2 | Stream? | AUTH-01 | spike | |\n", "U2"),
                           (first + "\n| # | Unknown | Affects | How |\n|---|---|---|---|\n| 1 | Stream? | AUTH-01 | spike |\n", "has a table of unknowns that can't be read"),
                           (HEADER + "| U1 | Store? | AUTH-01 | assume | It will be fine |\n", "ripwire"), (HEADER + "| U1 | Store? | AUTH-01 | resolve | Redis |\n", "ource")):
            with self.subTest(says):
                self.no({4: unknowns(body)[4].replace("Clock skew", "None: small change. Clock skew")}, says)

    def test_a_component_says_what_it_depends_on(self) -> None:
        self.no({8: CHANGES.replace("- Depends on: none\n", "")}, "needs '- Depends on: <components>', or none")

    def test_every_goal_is_served(self) -> None:
        self.no({1: FULL[1].replace("- G1:", "- G7: Everything is faster\n- G1:")}, "G7")

    def test_nothing_changes_without_words_for_it(self) -> None:
        self.p.run("set", CID, "skip_specs", "true")
        self.no({5: FULL[5] + "\nNo behaviour change:\n"}, "No behaviour change: <why>")

    def test_every_part_has_a_story(self) -> None:
        p = self.p
        p.run("phase", CID, "accredit")
        reviews(p)
        p.run("phase", CID, "scrum")
        p.write(f"specmaker/changes/{CID}/backlog.md", BACKLOG.replace("Build, D1", "Build"))
        self.assertIn("D1 is new or changed, and no story names it", p.run("ask", CID, "design", ok=False).stdout)
        p.write(f"specmaker/changes/{CID}/backlog.md", BACKLOG.replace("- **Priority**: Must\n", ""))
        self.assertIn("Priority", p.run("check", CID, "backlog", ok=False).stdout)

    def test_a_blocker_is_decided_before_the_design(self) -> None:
        p = self.p
        p.run("phase", CID, "accredit")
        reviews(p)
        p.run("phase", CID, "scrum")
        p.write(f"specmaker/changes/{CID}/backlog.md", BACKLOG)
        p.run("cr", "add", CID, "--title", "Later", "--by", "PM")
        self.assertIn("request that still waits for your decision: CR-001 Later", p.run("ask", CID, "design").stdout)
        p.run("cr", "add", CID, "--title", "It is wrong", "--by", "PM", "--blocker")
        self.assertIn("CR-002 is a blocker and isn't decided", p.run("ask", CID, "design", ok=False).stdout)

    def test_the_ledger_takes_no_assumption_and_no_bare_contradiction(self) -> None:
        for args, says in ((("--kind", "decision", "ASSUMED (user not asked): 30 minutes"), "an assumption isn't decided in the ledger"),
                           (("--kind", "contested", "--ref", "accredit-r1-critic#G1", "it is fine"), "contest a finding with its proof"),
                           (("--kind", "contested", "--ref", "accredit-r1-critic#G1", "code:src/gone.py:1 shows it"), "code:src/gone.py isn't there")):
            self.assertIn(says, self.p.run("ledger", CID, *args, ok=False).stderr)


class Spikes(unittest.TestCase):
    def test_an_answer_that_nobody_waits_for_is_named(self) -> None:
        p = Project()
        self.addCleanup(p.cleanup)
        start(p)
        p.write("docs/design/roadmap.md", roadmap(milestone("m1", row("import")), milestone("m2", row("spike-late", gives="Spike: streaming"))))
        self.assertIn("no feature needs the spike 'spike-late'", p.run("roadmap", "--lint", ok=None).stdout)


if __name__ == "__main__":
    unittest.main()

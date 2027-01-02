"""Reading Markdown: what counts as text, code and comment decides what every check sees."""

import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from types import SimpleNamespace

import support

from ayuna_specmaker.approvals.mode import project_mode
from ayuna_specmaker.checks.reviews import project_preset
from ayuna_specmaker.evidence.gates import quality_gates
from ayuna_specmaker.markdown import outline, rows, scan, sections, strip_comments, unclosed
from ayuna_specmaker.model.backlog import parse_backlog
from ayuna_specmaker.model.blocks import Block, read_page
from ayuna_specmaker.model.roadmap import parse_roadmap
from ayuna_specmaker.model.workspace import Workspace, project_setting
from ayuna_specmaker.setup.line import LINE, record, recorded_line, recorded_tools
from ayuna_specmaker.specs import parse_requirement
from ayuna_specmaker.system.page import read_component


class Shapes(unittest.TestCase):
    """Headings, rows and list entries come from the parser."""

    def test_rows(self) -> None:
        text = "| A | B |\n|---|---|\n| a \\| b | `c` |\n\n```\n| x | y |\n|---|---|\n| 1 | 2 |\n```\n<!--\n| A | B |\n|---|---|\n| 3 | 4 |\n-->\n"
        self.assertEqual([tuple(r.cells) for r in rows(text)], [("A", "B"), ("a | b", "`c`")])

    def test_entries_and_headings(self) -> None:
        got = [(x.shape.level, x.shape.title, x.shape.entry) for x in scan("## One ##\n\n- a\n    - b\n\n    ## code\n\n`## no`\n")]
        self.assertEqual([g for g in got if any(g)], [(2, "One", ""), (0, "", "a"), (0, "", "b")])


class Reading(unittest.TestCase):
    def kinds(self, text: str) -> list:
        return [ln.kind for ln in scan(text)]

    def test_lines_are_the_original_ones(self) -> None:
        text = "a  \n\tb\x0cc\u2028d\r\n```\n\u2028x\n```\n## E"
        self.assertEqual([ln.text for ln in scan(text)], ["a  ", "\tb\x0cc\u2028d", "```", "\u2028x", "```", "## E"])
        self.assertEqual(self.kinds(text), ["", "", "code", "code", "code", ""])
        self.assertEqual(scan(""), ())

    def test_code_and_comments(self) -> None:
        self.assertEqual(self.kinds("- a\n  ```\n  ## x\n  ```\n~~~\n```\n~~~\nb"), [""] + ["code"] * 6 + [""])
        self.assertEqual(self.kinds("<!-- one -->\n<!-- two\n## x\n-->\nb"), ["", "comment", "comment", "comment", ""])
        # four spaces make an example, not a fence: the heading after it is a real one
        self.assertEqual(self.kinds("a\n\n    ```\n\n## Requirements"), [""] * 5)

    def test_headings_inside_code_or_comments_are_no_sections(self) -> None:
        text = "# T\n## 1. Goals\na\n```\n## Risks\n```\n<!--\n## Scope\n-->\nb\n### Sub\n# End\nc\n## Goals two\nd"
        self.assertEqual(list(sections(text)), ["goals", "goals two"])
        self.assertIn("### Sub", sections(text)["goals"])
        self.assertNotIn("c", sections(text)["goals"].splitlines())
        self.assertEqual([r for r in outline(text) if r[0] in ("b", "c", "d")],
                         [("b", False, "goals"), ("c", False, ""), ("d", False, "goals two")])

    def test_a_comment_hides_what_a_browser_hides(self) -> None:
        def seen(text: str) -> list:
            self.assertIsNone(unclosed(text), text)
            return [ln.seen for ln in scan(text) if not ln.kind]
        self.assertEqual(seen("Note <!-- old:\n| 2 | g | S2 |\n-->\nb"), ["Note ", "b"])
        # an opener inside a line that its paragraph does not close is shown as text, and so is all after it
        text = "Note <!-- old\n\n### G1 [Blocker] x\n\n-->"
        self.assertEqual(seen(text), text.splitlines())
        # these are no comments, end where a browser ends them, or leave text on their last line
        self.assertEqual(seen("<!-->\n### G1\n\n`-->`"), ["", "### G1", "", "`-->`"])
        self.assertEqual(seen("Use `<!--` here\nx\nand `-->`"), ["Use `<!--` here", "x", "and `-->`"])
        self.assertEqual(seen("    <!--\n### G1\n-->"), ["    <!--", "### G1", "-->"])
        self.assertEqual(seen("<!-- a\n--> The system MUST"), [" The system MUST"])
        self.assertEqual(seen("> q <!-- a\n> b --> c\n\n## H <!-- x --> ##"), ["> q ", ">  c", "", "## H  ##"])
        self.assertEqual(strip_comments("Goal: a <!-- x --> `<!-- y -->`"), "Goal: a  `<!-- y -->`")

    def test_a_comment_its_own_block_does_not_close_is_refused(self) -> None:
        for text, start in (("- <!--\n\n## ADDED Requirements\n-->", 1), ("> <!--\n\n## x", 1), ("<!-- a --> <!-- b\n\n## x\n-->\nb", 1), ("a\n\n<div> <!--\n\n## x", 3),
                            ("<!--\na\n--> <!--\n## Goals", 3), ("<!-- a --!> b\n### G1", 1),
                            ("x <!-- a --!> y\nsee `<!--` here\n    - [ ] T1.9 z\n    -->", 1), ("- `a.py`\n  <!-- later:\n- `b.py`\n  -->\n- `c.py`", 2)):
            self.assertEqual(unclosed(text), start, text)
        # Reported at the first one, and read as before: it hides what comes before the next "-->", or everything
        self.assertEqual(unclosed("a\n\n<!-- one\n\ntext\n\n<!-- two\n\nmore"), 3)
        text = "- <!-- owner: core,\nask -->\n\n### Requirement: [A-02] x\n\n- <!-- b\n\n--> c\n\n<!--\n## z"
        self.assertEqual(unclosed(text), 1)
        self.assertEqual([ln.seen for ln in scan(text) if ln.seen], ["- ", "### Requirement: [A-02] x", "- ", " c"])

    def test_no_commented_rule_of_project_md_counts(self) -> None:
        old = "- Human gates: chat\n- Sprint capacity: 99\n"
        unclear = "- <!-- owner: core team,\nask before editing -->"
        with tempfile.TemporaryDirectory() as d:
            ws = Workspace(Path(d))
            for text in (f"{unclear}\nUntil May <!-- we used:\n{old}-->", f"- <!-- owner,\n\n<div>\n-->\n<!--\n{old}-->",
                         f"- <!-- owner,\nask --> see <!--\n{old}-->", f"\ufeff<!--\n{old}-->",
                         f"Until May <!-- we used:\n{old}-->"):
                (ws.root / "project.md").write_text(text)
                self.assertEqual(project_mode(ws), "signed", text)
                self.assertIsNone(project_setting(ws, "Sprint capacity"), text)
            (ws.root / "project.md").write_text(f"{unclear}\n{old}")       # real rules, but not read reliably
            self.assertEqual(project_mode(ws), "signed")
            self.assertEqual(project_setting(ws, "Sprint capacity"), "99")

    def test_a_setting_is_read_from_its_own_line(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            ws = Workspace(Path(d))
            for line, value in (("- Main branch:", None), ("- Main branch:   ", None), ("- Main branch: `trunk`", "trunk"),
                                ("- **Main branch**: **trunk**", "trunk"), ("- **Main branch:** trunk", "trunk"), ("* main branch : a/b", "a/b")):
                (ws.root / "project.md").write_text(f"{line}\n\n## Approvers\n- x: y\n")
                self.assertEqual(project_setting(ws, "Main branch"), value, line)
            for said, preset in (("Deep (all)", "deep"), ("`quick`", "quick"), ("", "standard"), ("thorough", "standard")):
                (ws.root / "project.md").write_text(f"- Default preset: {said}\n")
                self.assertEqual(project_preset(SimpleNamespace(ws=ws)), preset, said)
            (ws.root / "project.md").write_text("- **Version line**: 0.9\n- **Tools**: claude\n")
            (ws.root / "project.md").write_text(record((ws.root / "project.md").read_text(), ["claude", "codex"]))
            self.assertEqual((recorded_line(ws), recorded_tools(ws)), (LINE, ["claude", "codex"]))

    def test_reading_goes_on_after_an_unclear_comment(self) -> None:
        text = "- <!-- ex:\n```\n-->\n\n### Requirement: [A-02] x\n\n```\n## y\n```\nz"
        self.assertEqual([ln.seen for ln in scan(text) if not ln.kind and ln.seen], ["- ", "### Requirement: [A-02] x", "z"])
        self.assertEqual([ln.text for ln in scan("\ufeff# T\nb")], ["\ufeff# T", "b"])
        with self.assertRaises(SystemExit):
            scan("- <!-- a\n\nb -->\n" * 5000)

    def test_large_files_are_read_quickly(self) -> None:
        begin = time.monotonic()
        for line in ("a <!--\n", "| a | <!-- x\n", "<!-- a -->\n", "a `<!--\n", "- a\n", "<!-- ", "> <!-- a\n", "a <!-- b -->\n"):
            scan(line * 20000)
        self.assertLess(time.monotonic() - begin, 30)

    def test_a_heading_without_a_name_hides_nothing(self) -> None:
        for bare in ("##", "## ", "#", "## <!-- x -->"):
            text = f"## Deviations\n\n{bare}\n- [ ] changed src/x.py"
            self.assertIn(("- [ ] changed src/x.py", False, "deviations"), outline(text), bare)

    def test_deep_nesting(self) -> None:
        text = "- " * 40 + "x\n\n<!--\n## y\n-->\n```\nz"
        self.assertEqual(self.kinds(text)[2:], ["comment"] * 3 + ["code"] * 2)
        with self.assertRaises(SystemExit):
            scan("- " * 200 + "x\n\n### G1 [Blocker] y")

    def test_unclosed(self) -> None:
        for text, start in (("a\n```\nb", 2), ("a\n\n<!-- b\nc", 3), ("```\na\n~~~", 1), ("- a\n  <!-- b\n- c", 2)):
            self.assertEqual(unclosed(text), start, text)
        for text in ("", "a", "```\na\n```", "<!-- a\nb -->", "- ```\n  a\n\nb"):
            self.assertIsNone(unclosed(text), text)

    def test_the_visible_rest_of_a_commented_line_is_not_read_with_it(self) -> None:
        old = "<!-- old\n"
        self.assertEqual(parse_backlog(old + "#### S9 - gone --> note")[0].stories, {})
        b = parse_backlog("#### S1 - x\n- **Covers**: A-01.1 <!-- A-01.2 later,\nask -->\n- [ ] T1.1 y - files: `a.py` <!-- and `b.py`\n-->\n"
                          "\n" + old + "- [ ] T1.2 gone - files: `c.py` --> z\n\n## Sprint Plan\n\n" + old + "| 1 | S1 | --> x")[0]
        self.assertEqual(b.stories["S1"].fields["covers"], "A-01.1")
        self.assertEqual([(t[0], "b.py" in t[2]) for t in b.stories["S1"].tasks], [("T1.1", False)])
        self.assertEqual(b.plan, {})
        self.assertEqual(parse_roadmap(old + "## Milestone: m2 --> x")[0], [])
        text = "### Requirement: [A-01] r\n" + old + "#### Scenario: [A-01.9] gone --> kept\n"
        r = parse_requirement(Block("Requirements", text))[0]
        self.assertEqual(r.scenarios, [])
        self.assertEqual(r.lines, text.splitlines())                 # copied word for word
        c = read_component(Block("Components", "### Component: a\n- Path: a\n\n" + old + "- Path: b --> x"))[0]
        self.assertEqual(c.fields["path"], "a")

    def test_nothing_is_lost_to_an_unclear_comment(self) -> None:
        note = "- <!-- owner: core,\nask before editing -->\n\n"
        block = "### Requirement: [A-0{0}] r\n\nIt MUST do {0}.\n\n"
        area = "# a\n\n## Requirements\n\n" + block.format(1) + note + block.format(2)
        page, odd = read_page("app/a.md", area)
        self.assertEqual([b.key for b in page.blocks], ["A-01", "A-02"])
        self.assertIn("never closed", str(odd))                       # an error, whatever the change touches
        text = "# a\n\n## Component\n\n### Component: a\n- Kind: tool\n- Path: a\n" + note \
               + "### Component: b\n- Kind: tool\n- Path: b\n"
        page, odd = read_page("a/index.md", text)
        self.assertEqual([b.key for b in page.blocks], ["a", "b"])
        self.assertIn("never closed", str(odd))

    def test_quality_gates_are_never_lost_silently(self) -> None:
        p = support.Project()
        try:
            p.run("init")
            pm = p.tmp / "specmaker/project.md"
            pm.write_text(pm.read_text().replace("## Quality Gates", "```\n\n## Quality Gates"))
            with self.assertRaises(SystemExit):
                quality_gates(Workspace(p.tmp / "specmaker"))
            self.assertIn("FAIL  project", p.run("doctor", ok=False).stdout)      # reported, not stopped
            p.run("status")
            gates = "## Quality Gates\n\nNote <!-- old\n\n- security: `b`\n\n-->\n\n    <!--\n\n- lint: `c`\n"
            pm.write_text("# P\n\n" + gates)
            self.assertEqual([g[0] for g in quality_gates(Workspace(p.tmp / "specmaker"))], ["security", "lint"])
        finally:
            p.cleanup()


if __name__ == "__main__":
    unittest.main()

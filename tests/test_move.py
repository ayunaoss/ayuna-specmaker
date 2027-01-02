"""The move of a 1.0 project to the folders of 1.1: what a person is asked, what stays word for word, and what the audit checks.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import re
import sys
import unittest
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
import forked
from planning import milestone, roadmap, row
from signing import add_key, dialogue, signer
from support import Project, area_page, commit, ready, set_gate_mode, start, without_shared

from ayuna_specmaker.checks.changes import removed_before
from ayuna_specmaker.model.header import write_head
from ayuna_specmaker.model.layout10 import new_charter, new_layout
from ayuna_specmaker.model.workspace import Workspace

README = """\
# acme

## Overview

### What it is

A reader of files.

Known difference: it reads two kinds only

## Not covered yet

### Everything else

Read the code.

## Pages

- [parse/core](areas/parse/core.md)
- [web](areas/web.md)
"""
COMPONENTS = """\
# Components

## Shared paths

### Shared paths

- `README.md`
- `ci` - the pipeline

## Components

### Component: lib-a

- Kind: library
- Path: libs/lib-a
- Capabilities: parse/core
- Depends on: none
- Gates:
    - test: `true` -> `r.xml`
    - lint: `true`
- Contracts:
    - api: `libs/lib-a/api.yaml`

It is small on purpose.

### Component: tool-c

- Kind: tool
- Path: tools/tool-c
- Supports: lib-a
"""


def old(p: Project, components: bool = True) -> None:
    """main has a project as specmaker 1.0 wrote it, and the work is in the branch `move`."""
    start(p, branch="")
    for f in ("docs/design/index.md", "docs/index.md", "zensical.toml"):
        (p.tmp / f).unlink()
    pm = p.tmp / "specmaker/project.md"
    pm.write_text(without_shared(pm.read_text()).replace("- Version line: 1.1", "- Version line: 1.0"))
    p.write("docs/design/README.md", README)
    p.write("docs/design/areas/parse/core.md", area_page("parse/core", "PAR"))
    p.write("docs/design/areas/web.md", area_page("web", "WEB"))
    p.write("specmaker/roadmap.md", roadmap(milestone("m1", row("later"))))
    for f in ("README.md", "ci/x", "libs/lib-a/api.yaml", "tools/tool-c/x", "apps/app-b/x"):
        p.write(f, "x\n")
    if components:
        p.write("docs/design/components.md", COMPONENTS)
    commit(p, "as 1.0 left it")
    p.sh("git checkout -qb move")


def signed(p: Project) -> None:
    old(p)
    p.sh("git checkout -q main")
    set_gate_mode(p, "signed")
    add_key(p, "alex")
    forked.run(["approvers", "add", "--principal", "alex@example.com", "--name", "Alex Doe", "--key", str(p.tmp / ".git/keys/alex.pub")], p.tmp, signer(p))
    commit(p, "signed")
    p.sh("git checkout -qB move")


class Case(unittest.TestCase):
    def project(self, build: Callable, *args: object) -> Project:
        self.p = ready(build, *args)
        self.addCleanup(self.p.cleanup)
        return self.p

    def files(self) -> dict[str, bytes]:
        return {f.relative_to(self.p.tmp).as_posix(): f.read_bytes() for f in sorted(self.p.tmp.rglob("*")) if f.is_file() and ".git" not in f.parts}

    def text(self, name: str) -> str:
        return (self.p.tmp / name).read_text()

    def move(self, say: str = "app-b\n\napps/app-b\ny\nAlex\n") -> str:
        return self.p.run("update", say=say).stdout


class Move(Case):
    def test_every_page_goes_to_its_component(self) -> None:
        """L19."""
        p = self.project(old)
        out = self.move()
        design = {f: self.text(f) for f in self.files() if f.startswith("docs/")}
        self.assertEqual(sorted(design), ["docs/design/app-b/index.md", "docs/design/app-b/web.md", "docs/design/index.md", "docs/design/lib-a/index.md",
                                          "docs/design/lib-a/parse/core.md", "docs/design/roadmap.md", "docs/design/tool-c/index.md", "docs/index.md"])
        self.assertEqual(design["docs/design/app-b/web.md"], area_page("web", "WEB"))                # word for word
        self.assertEqual(design["docs/design/lib-a/parse/core.md"], area_page("parse/core", "PAR"))
        self.assertEqual(design["docs/design/index.md"].split("## Components")[0], README.split("## Pages")[0])
        lib = COMPONENTS[COMPONENTS.index("### Component: lib-a"):COMPONENTS.index("### Component: tool-c")]
        gates = lib[lib.index("- Gates:"):lib.index("- Contracts:")]
        self.assertIn(lib.replace(gates, ""), design["docs/design/lib-a/index.md"])
        pm = self.text("specmaker/project.md")
        self.assertIn("### lib-a\n\n- test: `true` -> `r.xml`\n- lint: `true`\n", pm)
        self.assertIn("## Shared Paths\n\n- `README.md`\n- `ci` - the pipeline\n", pm)
        self.assertIn("- Version line: 1.1\n", pm)
        self.assertIn("uvx zensical@", out)
        self.assertEqual(re.findall(r"^\| \[(.+?)\]", design["docs/index.md"], re.MULTILINE), ["app-b", "lib-a", "tool-c"])
        self.assertIn('"Roadmap" = "design/roadmap.md"', self.text("zensical.toml"))
        self.assertIn("master design: PASS", p.run("design", "--lint").stdout)
        self.assertNotIn("website:", p.run("design", "--lint").stdout)
        p.run("gates", "x", "1", ok=False)
        commit(p, "move")
        out = p.run("audit", "--allow-unsigned", "--base", "main").stdout
        self.assertIn("PASS", out)
        self.assertIn("the move describes the component 'app-b', which no record holds", out)
        before = self.files()
        self.assertIn("up to date", p.run("update").stdout)
        self.assertEqual(self.files(), before)

    def test_one_program_needs_one_name(self) -> None:
        p = self.project(old, False)
        self.move("acme\n\n\n\ny\nAlex\n")                     # the second page belongs to it too, without typing it again
        self.assertEqual(sorted(x.name for x in (p.tmp / "docs/design/acme").iterdir()), ["index.md", "parse", "web.md"])
        self.assertIn("- Kind: application\n- Path: .\n", self.text("docs/design/acme/index.md"))
        p.run("design", "--lint")

    def test_bad_answers_are_asked_again(self) -> None:
        self.project(old)
        out = self.move("App_B\nroadmap\napp-b\nservice\n\nnowhere\nlibs\n../x\nci\napps/app-b\ny\nAlex\n")
        for says in ("must be kebab-case", "is the name of a page or folder", "is none of library", "is no folder here", "overlaps lib-a (libs/lib-a)",
                     "must not contain '..'", "overlaps the shared path ci"):
            self.assertIn(says, out)
        self.assertIn("- Path: apps/app-b\n", self.text("docs/design/app-b/index.md"))

    def test_a_page_can_join_a_component_that_is_there(self) -> None:
        p = self.project(old)
        self.move("lib-a\ny\nAlex\n")
        self.assertIn("- Capabilities: parse/core\n", self.text("docs/design/lib-a/index.md"))          # approved, so it stays
        self.assertIn("doesn't name web under Capabilities", p.run("design", "--lint").stdout)

    def test_without_an_answer_nothing_changes(self) -> None:
        p = self.project(old)
        before = self.files()
        for say, code in (("", 1), ("app-b\n\n", 1), ("app-b\n\napps/app-b\nn\n", 1), ("app-b\n\napps/app-b\ny\n", 1)):
            with self.subTest(say=say):
                r = p.run("update", ok=False, say=say)
                self.assertEqual(r.returncode, code)
                self.assertIn("nothing was changed", r.stdout)
                self.assertEqual(self.files(), before)

    def test_what_stands_in_the_way_is_named(self) -> None:
        p = self.project(old)
        for name, text, says in (("docs/design/index.md", None, ""), ("docs/design/app-b/index.md", "mine\n", "a page of the design goes there"),
                                 ("docs/design/components.md", COMPONENTS.replace("lib-a", "decisions"), "can't be called 'decisions'"),
                                 ("docs/design/areas/web.md", "# web\n\nLoose.\n", "is in no block"),
                                 ("docs/design/areas/contracts/x.md", area_page("contracts/x", "CON"), "can't keep its name")):
            if text is None:
                continue
            with self.subTest(name):
                p.write(name, text)
                r = p.run("update", ok=False, say="app-b\n\napps/app-b\napp-b\ny\nAlex\n")
                self.assertIn(says, r.stderr + r.stdout)
                self.assertTrue((p.tmp / "docs/design/README.md").is_file())
                p.sh("git checkout -q . && git clean -qfd docs")

    def test_a_cycle_through_uses_is_named(self) -> None:
        p = self.project(old)
        both = COMPONENTS.replace("- Supports: lib-a\n", "- Supports: lib-a\n- Uses: lib-a/api\n- Contracts:\n    - cli: `tools/tool-c/x`\n").replace(
            "- Depends on: none\n", "- Depends on: none\n- Uses: tool-c/cli\n")
        p.write("docs/design/components.md", both)
        self.assertIn("these components need each other: lib-a -> tool-c -> lib-a", self.move())

    def test_other_commands_wait_for_the_move(self) -> None:
        p = self.project(old)
        for args in (("status",), ("audit",), ("new", "x"), ("next",)):
            self.assertIn("a person moves the project to the new line", p.run(*args, ok=False).stderr, args)
        self.assertIn("specmaker update", p.run("init", ok=False).stderr)
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- Version line: 1.0", "- Version line: 1.1"))           # by hand
        self.assertIn("laid out as in 1.0", p.run("status", ok=False).stderr)

    def test_a_website_of_1_0_shows_all_of_docs(self) -> None:
        p = self.project(old)
        p.write("zensical.toml", '# mine\n[project]\nsite_name = "Acme: design"\ndocs_dir = "docs/design"\n\n[project.theme]\nfont = false\n')
        self.move()
        text = self.text("zensical.toml")
        self.assertTrue(text.startswith('# mine\n[project]\nsite_name = "Acme: design"\ndocs_dir = "docs"\nnav = [\n  { "Home" = "index.md" },\n'))
        self.assertTrue(text.endswith("]\n\n[project.theme]\nfont = false\n"))

    def test_an_old_record_still_counts(self) -> None:
        """A record names pages by their place in 1.0, and its text was signed."""
        p = self.project(old)
        p.write("docs/design/decisions/trim.md", write_head("Trim", {"Status": "Built"}) + "## 1. Why\n\nSee [the design](../README.md).\n\n"
                "## 8. Changes to the design\n\n## Page: areas/web.md\n\n## Requirements\n\n### Requirement: [WEB-09] Gone\nChange: removed\n\n"
                "Reason: x\n\nMigration: none\n")
        out = self.move()
        self.assertIn("these records link to README.md, which is index.md now", out)
        self.assertEqual(removed_before(Workspace(p.tmp / "specmaker")), {"WEB-09": "trim"})
        self.assertNotIn("leads to no page", p.run("design", "--lint", ok=None).stdout)

    def test_the_project_file_keeps_its_text(self) -> None:
        text = "# P\n\n## Quality Gates\n\n- test: `true`\n\n## Notes\n\nx\n"
        new = new_layout({"README.md": README.split("## Pages")[0], "components.md": COMPONENTS}, {}, {})
        once = new_charter(text, new)
        self.assertEqual(once, text.replace("\n## Notes", "\n### lib-a\n\n- test: `true` -> `r.xml`\n- lint: `true`\n\n## Notes")
                         + "\n## Shared Paths\n\n- `README.md`\n- `ci` - the pipeline\n")


class Signed(Case):
    ANSWERS = (("Component of the page 'web'", "app-b"), ("What is 'app-b'", ""), ("Its folder", "apps/app-b"), ("[y/N]", "y"))

    def moved(self) -> Project:
        p = self.project(signed)
        code, out = dialogue(p, signer(p), "update", answers=list(self.ANSWERS))
        self.assertEqual(code, 0, out)
        commit(p, "move")
        return p

    def audit(self, ok: bool) -> str:
        return self.p.run("audit", "--base", "main", ok=ok).stdout

    def test_one_signature_confirms_the_move(self) -> None:
        p = self.moved()
        said = json.loads(self.text("specmaker/moves/1.1.json"))
        self.assertEqual((said["by"], said["name"], said["mode"], said["chosen"]), ("alex@example.com", "Alex Doe", "signed", {"web": "app-b"}))
        self.assertIn("PASS", self.audit(ok=True))
        p.sh("git checkout -q main && git merge -q move")
        p.run("audit")

    def test_only_a_person_at_a_terminal_moves_it(self) -> None:
        p = self.project(signed)
        before = self.files()
        r = p.run("update", ok=False, say="app-b\n\napps/app-b\ny\n")
        self.assertEqual((r.returncode, "in a terminal of their own" in r.stderr), (3, True))
        self.assertEqual(self.files(), before)

    def test_what_the_move_did_not_do_is_found(self) -> None:
        p = self.moved()
        page, kind, file = "docs/design/app-b/web.md", "docs/design/lib-a/index.md", "specmaker/moves/1.1.json"
        for name, change, says in (
                ("specmaker/project.md", lambda t: re.sub(r"(\n### [a-z-]+\n\n- \w+: `)", r"\1true || ", t, count=1), "differ from those in components.md before the move"),
                (page, lambda t: t.replace("SHALL work", "SHALL work twice"), f"{page}: differs from what the signed designs say"),
                (kind, lambda t: t.replace("Kind: library", "Kind: tool"), f"{kind}: differs from what the signed designs say"),
                (file, lambda t: t.replace('"app-b"', '"app-c"'), "its signature doesn't verify"),
                (file, None, "nobody confirmed the new layout"), (file + ".sig", None, "its signature doesn't verify")):
            with self.subTest(name, says=says):
                f = p.tmp / name
                f.write_text(change(f.read_text())) if change else f.unlink()
                commit(p, "cheat")
                self.assertIn(says, self.audit(ok=False))
                p.sh("git reset -q --hard HEAD~1")

    def test_main_went_on(self) -> None:
        p = self.moved()
        p.sh("git checkout -q main")
        p.write("docs/design/areas/web.md", area_page("web", "WEB").replace("SHALL work", "SHALL work twice"))
        commit(p, "another change")
        p.sh("git checkout -q move && git merge -q main")                  # Git follows the page to its new place
        self.assertIn("the base holds another design than the one that was moved", self.audit(ok=False))


if __name__ == "__main__":
    unittest.main()

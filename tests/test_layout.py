"""The folders of components in docs/design/: names, lists in build order, contract files, and the website around them.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import re
import sys
import tomllib
import unittest
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    ADD_REQUIREMENT,
    CHANGES,
    LITE,
    NO_TOPICS,
    RETRO,
    Project,
    approved,
    built,
    commit,
    docs_to_retro,
    on_page,
    ready,
    record,
    requirement,
    reviews,
    sign,
    start,
    write_area,
)

from ayuna_specmaker.model.blocks import capability, component_of, kind_of
from ayuna_specmaker.model.master import load_master
from ayuna_specmaker.model.workspace import Workspace
from ayuna_specmaker.system.order import build_order, components

LIB = "- Kind: library\n- Path: libs/lib-z\n- Depends on: none\n"
APP = "- Kind: application\n- Path: apps/app-b\n- Depends on: lib-z\n"
API = "- Contracts:\n    - api: `libs/lib-z/api`\n"


def parts(p: Project) -> None:
    """app-b needs lib-z, so the order of the names is not the order they are built in."""
    start(p, branch="")
    for f in ("libs/lib-z/api/x", "apps/app-b/x"):
        p.write(f, "x\n")
    write_area(p, "core", "LIB", of="lib-z", fields=LIB + API)
    write_area(p, "web", "WEB", of="app-b", fields=APP)
    commit(p, "parts")
    p.sh("git checkout -qb feat")


def component(name: str, change: str, fields: str) -> str:
    return f"## Page: {name}/index.md\n\n## Component\n\n### Component: {name}\nChange: {change}\n\n{fields}\n"


class Case(unittest.TestCase):
    def project(self, build: Callable) -> Project:
        self.p = ready(build)
        self.addCleanup(self.p.cleanup)
        return self.p

    def text(self, name: str) -> str:
        return (self.p.tmp / name).read_text()

    def table(self, name: str) -> list[str]:
        return re.findall(r"^\| \[(.+?)\]", self.text(name), re.MULTILINE)

    def site(self) -> dict:
        return tomllib.loads(self.text("zensical.toml"))["project"]

    def nav(self) -> list:
        return next(x["Design"] for x in self.site()["nav"] if "Design" in x)


class Names(Case):
    def test_what_is_a_page(self) -> None:
        for path, kind in (("index.md", "index.md"), ("lib-a/index.md", "component"), ("lib-a/parsing.md", "capability"), ("templates/index.md", "component"),
                           ("lib-a/parse/core.md", "capability"), ("lib-a/contracts/api.md", ""), ("lib-a/parse/index.md", ""), ("lib-a.md", ""),
                           ("decisions/x.md", ""), ("implementations/index.md", ""), ("areas/x.md", ""), ("roadmap.md", ""), ("Lib/x.md", "")):
            self.assertEqual(kind_of(path), kind, path)
        self.assertEqual((capability("lib-a/parse/core.md"), component_of("lib-a/parse/core.md"), capability("lib-a/index.md")), ("lib-a/parse/core", "lib-a", None))

    def test_a_reserved_name_is_refused(self) -> None:
        """L18."""
        p = self.project(start)
        p.run("new", "x", "--track", "lite", "--kind", "docs")
        for name in ("decisions", "roadmap", "implementations", "index", "areas"):
            record(p, "x", {8: NO_TOPICS + component(name, "added", LIB)})
            self.assertIn("is no page of the master", p.run("check", "x", "record", ok=False).stdout, name)

    def test_a_block_and_its_folder_have_one_name(self) -> None:
        p = self.project(parts)
        p.run("new", "x", "--track", "lite")
        page = component("tool-c", "added", "- Kind: tool\n- Path: tools/tool-c\n")
        for text, says in ((page.replace("Component: tool-c", "Component: tool-d"), "describes component 'tool-d', so it must be tool-d/index.md"),
                           (page.replace("## Component\n", "## Overview\n"), "and only it, goes under 'Component'"),
                           (on_page("new", requirement("NEW-01"), new=True).split("## Page: app/new")[1].join(("## Page: other/new", "")), "no other/index.md")):
            record(p, "x", {8: NO_TOPICS + text})
            out = p.run("check", "x", "record", ok=None).stdout + p.run("check", "x", "system", ok=None).stdout
            self.assertIn(says, out)

    def test_two_components_can_have_a_page_of_the_same_name(self) -> None:
        p = self.project(parts)
        write_area(p, "core", "APP", of="app-b")
        self.assertIn("PASS", p.run("design", "--lint").stdout)


class Order(Case):
    def test_lists_and_navigation_are_in_build_order_and_follow_a_change(self) -> None:
        """L16, without the program itself."""
        p = self.project(parts)
        for name in ("docs/index.md", "docs/design/index.md"):
            self.assertEqual(self.table(name), ["lib-z", "app-b"])
        self.assertEqual([next(iter(x)) for x in self.nav()[1:]], ["lib-z", "app-b"])
        self.assertEqual(self.nav()[1], {"lib-z": ["design/lib-z/index.md", "design/lib-z/core.md"]})
        turned = component("lib-z", "modified", LIB + API.replace("Contracts:", "Contracts:") + "- Uses: app-b/http\n") \
            + component("app-b", "modified", "- Kind: application\n- Path: apps/app-b\n- Depends on: none\n- Contracts:\n    - http: `apps/app-b/x`\n")
        docs_to_retro(p, "turn", NO_TOPICS + turned + on_page("core", requirement("LIB-02")).replace("app/core", "lib-z/core"))
        p.run("archive", "turn")
        for name in ("docs/index.md", "docs/design/index.md"):
            self.assertEqual(self.table(name), ["app-b", "lib-z"])
        self.assertEqual([next(iter(x)) for x in self.nav()[1:]], ["app-b", "lib-z", "Decisions"])
        self.assertEqual(self.nav()[-1], {"Decisions": ["design/decisions/turn.md"]})
        self.assertNotIn("WARN", p.run("design", "--lint").stdout)
        commit(p)
        self.assertNotIn("website", p.run("audit", "--allow-unsigned", "--base", "main").stdout)

    def test_a_cycle_through_uses_still_has_an_order(self) -> None:
        p = self.project(parts)
        f = p.tmp / "docs/design/lib-z/index.md"
        f.write_text(f.read_text().replace("- Depends on: none\n", "- Depends on: none\n- Uses: app-b/http\n"))
        self.assertEqual(build_order(components(load_master(Workspace(p.tmp / "specmaker")).pages)), ["lib-z", "app-b"])

    def test_an_edited_list_is_found(self) -> None:
        p = self.project(parts)
        f = p.tmp / "docs/design/index.md"
        f.write_text(f.read_text().replace("| none | r1 |", "| app-b | r1 |"))
        self.assertIn("the list at its end is not up to date", p.run("design", "--lint", ok=False).stdout)
        f.write_text(f.read_text().rstrip() + "\nA note.\n")
        self.assertIn("'A note.' is not part of the list", p.run("design", "--lint", ok=False).stdout)


class Website(Case):
    def test_the_persons_part_is_never_touched(self) -> None:
        """L17."""
        p = self.project(start)
        landing = p.tmp / "docs/index.md"
        mine = "# Ours\n\nRead this.\n\n"
        landing.write_text(mine + landing.read_text()[landing.read_text().index("<!-- specmaker:start"):] + "\nThe end.\n")
        own = p.write("docs/handbook/rules.md", "# Rules\n")
        toml = p.tmp / "zensical.toml"
        toml.write_text(toml.read_text().replace('  { "Home" = "index.md" },\n', '  { "Home" = "index.md" },\n  { "Handbook" = "handbook/rules.md" },\n')
                        .replace("  # specmaker:end\n", '  # specmaker:end\n  { "Last" = "index.md" },\n'))
        before = toml.read_text()
        p.run("design", "--lint")
        commit(p)
        docs_to_retro(p, "one", NO_TOPICS + on_page("a", requirement("A-01"), new=True))
        p.run("archive", "one")
        p.run("update")
        self.assertTrue(landing.read_text().startswith(mine) and landing.read_text().endswith("-->\n\nThe end.\n"))
        self.assertEqual(self.table("docs/index.md"), ["app"])
        self.assertEqual(own.read_text(), "# Rules\n")
        self.assertEqual([next(iter(x)) for x in self.site()["nav"]], ["Home", "Handbook", "Design", "Last"])
        cut = lambda t: re.sub(r"(?s)# specmaker:start.*# specmaker:end", "", t)
        self.assertEqual(cut(toml.read_text()), cut(before))

    def test_without_the_marks_the_files_are_the_persons_alone(self) -> None:
        p = self.project(start)
        for name in ("docs/index.md", "zensical.toml"):
            p.write(name, "# mine\n")
        commit(p)
        docs_to_retro(p, "one", NO_TOPICS + on_page("a", requirement("A-01"), new=True))
        p.run("archive", "one")
        self.assertEqual((self.text("docs/index.md"), self.text("zensical.toml")), ("# mine\n", "# mine\n"))
        self.assertNotIn("website", p.run("design", "--lint").stdout)

    def test_an_edit_needs_no_signature_and_reopens_nothing(self) -> None:
        """L20."""
        p = self.project(start)
        p.run("new", "session-expiry")
        approved(p)
        p.run("sprint-start", "session-expiry", "1")
        built(p)
        sign(p, "sprint", "1")
        p.write("docs/index.md", "# Ours\n" + self.text("docs/index.md"))
        p.write("zensical.toml", self.text("zensical.toml").replace("font = false", "font = true "))
        commit(p, "the website")
        p.run("phase", "session-expiry", "retro")
        self.assertEqual(p.state()["sprints"]["1"]["status"], "signed-off")
        p.write("specmaker/changes/session-expiry/retro.md", RETRO)
        commit(p)
        p.run("archive", "session-expiry")
        commit(p)
        out = p.run("audit", "--allow-unsigned", "--base", "main").stdout
        self.assertIn("docs/index.md: was edited, and no statement covers it: +# Ours", out)
        self.assertNotIn("| [app]", out)                        # what the script wrote is no edit


class Contracts(Case):
    def begin(self, changes: str, said: str) -> None:
        self.p.run("new", "x", "--track", "lite", "--kind", "docs")
        self.describe(changes, said)

    def describe(self, changes: str, said: str) -> None:
        decision = "### D1: Another API\n- Why: the old one is unused\n- Decided by: Ravi\n- Costly to reverse: no\n\n"
        record(self.p, "x", base={**LITE, 2: "Changes LIB-01 no more, and the contract lib-z/api.\n\n" + LITE[2], 6: decision + LITE[6].split("\n\n", 1)[1],
                                  7: LITE[7] + "\n### Contracts\n" + said, 8: changes})

    def finish(self) -> str:
        p = self.p
        p.run("phase", "x", "accredit")
        reviews(p, "x")
        sign(p, "design", cid="x")
        p.run("phase", "x", "retro")
        p.write("specmaker/changes/x/retro.md", RETRO)
        commit(p)
        return p.run("archive", "x").stdout

    def test_a_draft_becomes_the_signed_file(self) -> None:
        p = self.project(parts)
        p.write("docs/design/lib-z/contracts/api/old.yaml", "old\n")
        write_area(p, "core2", "LIC", of="lib-z")               # brings the lists up to date too
        commit(p)
        p.sh("git branch -f main")
        changes = NO_TOPICS + on_page("core", requirement("LIB-02")).replace("app/core", "lib-z/core")
        self.begin(changes, "")
        for name, says in (("api.yaml", "belongs to no component"), ("lib-q/api.yaml", "'lib-q' is no component"), ("lib-z/http.yaml", "has no contract named 'http'")):
            f = p.write(f"specmaker/changes/x/contracts/{name}", "x\n")
            self.assertIn(says, p.run("check", "x", "system", ok=False).stdout)
            f.unlink()
        p.write("specmaker/changes/x/contracts/lib-z/api.yaml", "openapi: 3\n")
        self.assertIn("changes the signed contract 'lib-z/api': declare it", p.run("check", "x", "system", ok=False).stdout)
        self.describe(changes, "- lib-z/api: compatible\n")
        out = self.finish()
        self.assertIn("lib-z/contracts/api.yaml", out)
        self.assertEqual(self.text("docs/design/lib-z/contracts/api.yaml"), "openapi: 3\n")
        self.assertFalse((p.tmp / "docs/design/lib-z/contracts/api/old.yaml").exists())           # the contract is replaced as a whole
        self.assertIn("- [contracts/api.yaml](contracts/api.yaml)\n", self.text("docs/design/lib-z/index.md"))
        self.assertIn("PASS", p.run("design", "--lint").stdout)
        commit(p)
        p.run("audit", "--allow-unsigned", "--base", "main")
        p.write("docs/design/lib-z/contracts/api.yaml", "openapi: 4\n")
        commit(p)
        self.assertIn("docs/design/lib-z/contracts/api.yaml: differs from what the signed designs say", p.run("audit", "--allow-unsigned", "--base", "main", ok=False).stdout)

    def test_a_contract_that_ends_takes_its_file_along(self) -> None:
        p = self.project(parts)
        p.write("docs/design/lib-z/contracts/api.yaml", "x\n")
        write_area(p, "core2", "LIC", of="lib-z")
        commit(p)
        self.begin(NO_TOPICS + component("lib-z", "modified", LIB) + on_page("core", requirement("LIB-02")).replace("app/core", "lib-z/core"), "- lib-z/api: breaking (D1)\n")
        self.assertIn("lib-z/contracts/api.yaml", self.finish())
        self.assertFalse((p.tmp / "docs/design/lib-z/contracts/api.yaml").exists())
        self.assertNotIn("contracts/", self.text("docs/design/lib-z/index.md"))

    def test_a_first_change_describes_its_component(self) -> None:
        p = self.project(start)
        p.run("new", "session-expiry", "--track", "lite")
        bare = ADD_REQUIREMENT.replace("## Requirements", "## Overview\n\n### Purpose\nChange: added\n\nKeeps sessions valid only while users are active, on every node.\n\n## Requirements")
        record(p, sections={8: CHANGES.split("## Page:")[0] + bare.split("\n\n", 1)[1]})
        self.assertIn("no app/index.md that describes the component 'app'", p.run("check", "session-expiry", "record", ok=False).stdout)


if __name__ == "__main__":
    unittest.main()

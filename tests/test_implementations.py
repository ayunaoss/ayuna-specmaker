"""Implementations: where components are built, when that isn't one folder for each (design 4.9).

In the project, `libs` builds lib-a and lib-b, lib-c is built twice (`py` and `js`), and the deployment setup is split: `setup-core` builds
DS-01 and DS-02, and `setup-app-b` builds DS-03. app-b has a Path, and needs lib-b, lib-c and the setup.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    LITE,
    NO_TOPICS,
    RETRO,
    Project,
    built,
    commit,
    ready,
    record,
    relist,
    requirement,
    reviews,
    sign,
    start,
    without_shared,
)
from test_rework import Case, backlog

IMPACT = "Of LA-01, LB-01, LC-01, AB-01, DS-01, DS-02 and DS-03 those that section 8 names change, in `libs/`, `py/`, `js/`, `setup/`, `deploy/`, `apps/app-b/` and `tests/`.\n\n### Must keep working\nNone: no test covers what was there.\n"
PLACES = {"libs": ("`libs`", "lib-a, lib-b"), "py": ("`py`", "lib-c"), "js": ("`js`", "lib-c"),
          "setup-core": ("`setup`", "deployment-setup: DS-01, DS-02"), "setup-app-b": ("`deploy`", "deployment-setup: DS-03")}
COMPONENTS = {"lib-a": ("library", "- Depends on: none\n", ["LA-01"]), "lib-b": ("library", "- Depends on: lib-a\n", ["LB-01"]),
              "lib-c": ("library", "- Depends on: none\n", ["LC-01"]), "deployment-setup": ("tool", "- Depends on: none\n", ["DS-01", "DS-02", "DS-03"]),
              "app-b": ("application", "- Path: apps/app-b\n- Depends on: lib-b, lib-c, deployment-setup\n", ["AB-01"])}
CODE = {"libs": "libs/lib-a/a.py", "lib-b": "libs/lib-b/b.py", "py": "py/c.py", "js": "js/c.js", "setup-core": "setup/core.sh", "setup-app-b": "deploy/app-b.sh",
        "app-b": "apps/app-b/app.py"}


def place(name: str, change: str = "", folders: str = "", covers: str = "") -> str:
    f, c = PLACES.get(name, ("", ""))
    return (f"### Implementation: {name}\n" + (f"Change: {change}\n" if change else "") + f"\n- Project: here\n- Folders: {folders or f}\n- Covers: {covers or c}\n\n")


def several(p: Project) -> None:
    start(p)
    for f in CODE.values():
        p.write(f, "x = 0\n")
    for name, (kind, fields, ids) in COMPONENTS.items():
        p.write(f"docs/design/{name}/index.md", f"# {name}\n\n## Component\n\n### Component: {name}\n\n- Kind: {kind}\n{fields}")
        p.write(f"docs/design/{name}/work.md", "# work\n\n## Overview\n\n### Purpose\n\nBehaviour of work, described for every part that relies on it.\n\n## Requirements\n\n"
                + "\n".join(requirement(x, change="") for x in ids))
    p.write("docs/design/implementations.md", "# Implementations\n\n## Implementations\n\n" + "".join(place(x) for x in PLACES))
    pm = p.tmp / "specmaker/project.md"
    pm.write_text(without_shared(pm.read_text()).rstrip() + "\n\n## Shared Paths\n\n- `tests/**`\n- `.gitignore`\n- `mkdocs.yml`\n- `zensical.toml`\n")
    relist(p)
    commit(p, "the components")
    p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")


def of(name: str, *ids: str, extra: str = "") -> str:
    """Section 8 with changed requirements of one component."""
    return f"## Page: {name}/work.md\n\n## Requirements\n\n" + "\n".join(
        f"### Requirement: [{x}] Works better\nChange: modified\n\nThe system SHALL work well.\n\n#### Scenario: [{x}.1] It works\n- **WHEN** called\n- **THEN** it works well\n" for x in ids) + extra


def on_page(*blocks: str) -> str:
    return "\n## Page: implementations.md\n\n## Implementations\n\n" + "".join(blocks)


def files(*names: str) -> str:
    return "### File boundary\n" + " and ".join(f"`{CODE.get(x, x)}`" for x in (*names, "tests/test_work.py")) + "\n"


def story(n: int, place: str, covers: str = "", design: str = "Build") -> str:
    said = f"- **Covers**: {covers}\n" if covers else "- **Type**: enabler\n"
    return (f"#### S{n} - Story {n}\n{said}- **Design**: {design}\n- **Size**: S\n- **Priority**: Must\n- **Depends**: none\n"
            f"- [ ] T{n}.1 Build it - files: {CODE.get(place, place)}, tests/test_work.py - needs: none\n\n")


class Several(Case):
    def setUp(self) -> None:
        self.p = ready(several)
        self.addCleanup(self.p.cleanup)

    def begin(self, cid: str, changes: str, *names: str, kind: str = "code", same: bool = False, **outcomes: str) -> str:
        """A lite change with this section 8, recorded. Returns its rework table."""
        p = self.p
        p.outcomes = outcomes
        p.run("new", cid, "--track", "lite", "--kind", kind)
        build = f"### Test strategy\nOne test per scenario.\n\n{files(*names)}" if kind == "code" else "None: nothing has to be moved.\n"
        same = {5: LITE[5] + "\nNo behaviour change: it is only built in another place.\n"} if same else {}
        record(p, cid, {2: IMPACT, **same, 7: build, 8: NO_TOPICS + changes}, base=LITE)
        return "\n".join(x for x in p.record(cid).read_text().splitlines() if x.startswith("| ") and ("code:" in x))

    def plan(self, cid: str, *stories: str) -> None:
        p = self.p
        p.run("phase", cid, "accredit")
        reviews(p, cid)
        p.run("phase", cid, "scrum")
        p.write(f"specmaker/changes/{cid}/backlog.md", backlog(*stories, sprints=(", ".join(f"S{n + 1}" for n in range(len(stories))),)))
        commit(p)
        p.run("phase", cid, "sprint", "--agreed", "yes")
        commit(p)

    def finish(self, cid: str, *names: str) -> str:
        p = self.p
        p.run("sprint-start", cid, "1")
        plan = (p.change(cid) / "backlog.md").read_text()
        ids = re.findall(r"[A-Z]{2}-\d\d\.1", plan)
        built(p, cid=cid, backlog=plan.replace("- [ ]", "- [x]"), code={**{CODE[x]: f"x = '{cid}'\n" for x in names}, "tests/test_work.py": f"# {cid} {' '.join(ids)}\n"})
        sign(p, "sprint", "1", cid=cid)
        p.run("phase", cid, "retro")
        return self.close(cid)

    def close(self, cid: str) -> str:
        p = self.p
        p.write(f"specmaker/changes/{cid}/retro.md", RETRO)
        commit(p)
        out = p.run("archive", cid).stdout
        commit(p, "archived")
        p.run("audit", "--allow-unsigned", "--base", "main")
        p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")
        return out

    def designed(self, cid: str, changes: str, **outcomes: str) -> None:
        self.begin(cid, changes, kind="design", **outcomes)
        self.p.run("phase", cid, "accredit")
        reviews(self.p, cid)
        sign(self.p, "design", cid=cid)
        self.p.run("phase", cid, "retro")
        self.close(cid)

    def build_file(self, cid: str, *rows: tuple[str, str]) -> Path:
        """A `build` change for these (component, implementation)."""
        self.p.run("new", cid, "--track", "lite", "--kind", "build")
        f = self.p.change(cid) / "build.md"
        text = re.sub(r"(?s)### Test strategy.*", lambda _: f"### Test strategy\n\nOne test for each scenario.\n\n{files(*(w for _, w in rows))}", f.read_text())
        f.write_text(re.sub(r"(?m)^\| ([a-z-]+) \| ([a-z-]+) \| r\d.*\n", lambda m: m[0] if (m[1], m[2]) in rows else "", text))
        return f

    def line(self, name: str) -> str:
        return next(x for x in (self.p.tmp / f"docs/design/{name}/index.md").read_text().splitlines() if x.startswith("Signed: "))

    def component(self, name: str) -> dict:
        return json.loads(self.p.run("design", "--map", "--json").stdout)["components"][name]


class ThePage(Several):
    def test_the_page_and_the_map(self) -> None:
        p = self.p
        p.run("design", "--lint")
        self.assertIn("| setup-core | here | `setup` | deployment-setup: DS-01, DS-02 |", (p.tmp / "docs/design/implementations.md").read_text())
        out = p.run("design", "--map").stdout
        self.assertIn("lib-c  (library, built in py, js)", out)
        self.assertIn("implementation libs: libs (covers lib-a, lib-b)", out)
        self.assertEqual(p.run("design", "--owner", "libs/x.py", "deploy/a.sh", "apps/app-b/x.py", "tests/t.py").stdout.splitlines(),
                         ["libs/x.py: lib-a, lib-b (libs)", "deploy/a.sh: deployment-setup (setup-app-b)", "apps/app-b/x.py: app-b", "tests/t.py: shared"])
        self.assertEqual(p.run("design", "--owner", "elsewhere/x.py", ok=False).stdout, "elsewhere/x.py: UNOWNED\n")
        self.assertEqual(self.component("lib-c")["implementations"], ["py", "js"])
        p.run("audit", "--allow-unsigned")

    def test_what_the_page_may_not_say(self) -> None:
        p = self.p
        f = p.tmp / "docs/design/implementations.md"
        good = f.read_text()
        for old, new, says in (
                ("deployment-setup: DS-03\n", "deployment-setup: DS-02\n", "DS-03 of 'deployment-setup' is built nowhere: name it under Covers of an implementation (setup-core, setup-app-b)"),
                ("deployment-setup: DS-03\n", "deployment-setup: DS-09\n", "covers DS-09, which is no requirement of 'deployment-setup'"),
                ("- Covers: lib-a, lib-b\n", "- Covers: lib-a, lib-b, lib-q\n", "implementation 'libs' covers unknown component 'lib-q'"),
                ("- Covers: lib-a, lib-b\n", "- Covers: lib-a, lib-b, app-b\n", "component 'app-b' has a Path, and implementations.md says that it is built in libs"),
                ("- Covers: lib-a, lib-b\n", "- Covers: lib-a, lib-a, lib-b\n", "covers 'lib-a' twice"),
                ("- Covers: lib-a, lib-b\n", "- Covers: LA-01, lib-b\n", "can't read 'LA-01' in Covers"),
                ("- Folders: `js`\n", "- Folders: `py/js`\n", "implementation 'py' (py) and implementation 'js' (py/js) overlap: a path belongs to exactly one implementation"),
                ("- Folders: `js`\n", "- Folders: `apps`\n", "implementation 'js' (apps) and component 'app-b' (apps/app-b) overlap"),
                ("- Folders: `js`\n", "- Folders: `gone`\n", "implementation 'js': gone does not exist"),
                ("- Folders: `js`\n", "", "needs '- Folders: `<folder>`'"),
                ("- Folders: `js`\n", "- Folders: `js`\n- Owner: Ravi\n", "'- Owner: Ravi' in the implementation 'js' is none of its fields"),
                ("### Implementation: js\n\n- Project: here", "### Implementation: js\n\n- Project: Web Repo", "names the project 'Web Repo': write `here` for the project of the design"),
                ("### Implementation: js\n", "### Implementation: app-b\n", "implementation 'app-b' has the name of a component that it doesn't cover"),
                ("### Implementation: js\n", "### Implementation: J S\n", "with a kebab-case name")):
            with self.subTest(new):
                self.assertIn(old, good)
                f.write_text(good.replace(old, new, 1))
                self.assertIn(says, self.out("design", "--lint"))

    def test_the_page_belongs_to_the_design(self) -> None:
        """It changes with a signature alone, its blocks have their place, and it is no part of a revision."""
        p = self.p
        self.begin("one", on_page(place("js", "modified", folders="`js`, `web`")), "js", "web/w.js", lib_c="rework", same=True)
        p.run("set", "one", "skip_specs", "true")
        self.assertIn("| lib-c | js | its part in js changes | rework |", p.record("one").read_text())
        self.assertNotIn("| lib-c | py |", p.record("one").read_text())
        self.assertNotIn("| app-b |", p.record("one").read_text())
        CODE["web"] = "web/w.js"
        self.addCleanup(CODE.pop, "web")
        self.plan("one", story(1, "js"), story(2, "web"))
        self.finish("one", "js", "web")
        self.assertIn("- Folders: `js`, `web`", (p.tmp / "docs/design/implementations.md").read_text())
        self.assertEqual(self.standing("lib-c"), (1, True))
        p.run("audit", "--allow-unsigned")
        f = p.tmp / "docs/design/implementations.md"
        f.write_text(f.read_text().replace("`web`", "`site`"))
        commit(p)
        self.assertIn("implementations.md: differs from what the signed designs say", self.out("audit", "--allow-unsigned", "--base", "main"))

    def test_its_blocks_have_their_place(self) -> None:
        p = self.p
        p.outcomes = {}
        p.run("new", "one", "--track", "lite")
        record(p, "one", {2: IMPACT, 7: files("js"), 8: NO_TOPICS + "## Page: lib-c/index.md\n\n## Overview\n\n" + place("js", "added")}, base=LITE)
        self.assertIn("and only it, goes under 'Implementations' of implementations.md", self.out("check", "one"))


class Impact(Several):
    def test_one_row_for_each_implementation(self) -> None:
        """A requirement concerns the implementations that cover it, and any other block all of them."""
        rows = self.begin("one", of("deployment-setup", "DS-03"), "setup-app-b", deployment_setup="rework")
        self.assertIn("| deployment-setup | setup-app-b | section 8 changes its design | rework |", rows)
        self.assertNotIn("setup-core", rows)
        self.assertIn("| app-b | apps/app-b | depends on deployment-setup | not affected |", rows)
        rows = self.begin("two", of("deployment-setup", "DS-03", extra="\n## Data\n\n### Settings\nChange: added\n\nOne file for each environment.\n"), "setup-app-b")
        self.assertIn("| deployment-setup | setup-core |", rows)
        rows = self.begin("three", of("lib-a", "LA-01"), "libs")
        self.assertIn("| lib-a | libs | section 8 changes its design |", rows)
        self.assertIn("| lib-b | libs | depends on lib-a |", rows)
        text = self.p.record("three").read_text()
        self.p.record("three").write_text(text.replace("| lib-b | libs | depends", "| lib-b | libs/lib-b | depends"))
        self.assertIn("Implementation is one that covers the component (libs)", self.out("check", "three"))

    def test_a_component_is_complete_when_every_implementation_is(self) -> None:
        """L8: both cover LC-01, and the change builds one of them."""
        p = self.p
        self.begin("one", of("lib-c", "LC-01"), "py", lib_c="rework")
        self.plan("one", story(1, "py", "LC-01.1"))
        self.assertIn("Signed: r1. Built: r1.", self.line("lib-c"))
        self.assertIn("rework stays open: lib-c (js)", self.finish("one", "py"))
        self.assertIn("Signed: r2. Built: r2. Rework: open, from [one](../decisions/one.md). Not finished in: js.", self.line("lib-c"))
        self.assertEqual(self.standing("lib-c"), (2, False))
        self.assertEqual(self.component("lib-c")["unfinished"], ["js"])
        self.begin("user", of("app-b", "AB-01"), "app-b", app_b="rework")
        self.plan("user", story(1, "app-b", "AB-01.1"))
        self.assertIn("'app-b' needs 'lib-c', and rework from 'one' is open in js", self.out("sprint-start", "user", "1"))
        rows = self.begin("more", of("lib-c", "LC-01").replace("work well", "work best"), "py", "js", lib_c="rework")
        self.assertIn("| lib-c | py | section 8 changes its design | rework |", rows)
        self.assertIn("| lib-c | js | section 8 changes its design; open rework from one | rework |", rows)
        self.plan("more", story(1, "py", "LC-01.1"), story(2, "js"))
        self.finish("more", "py", "js")
        self.assertEqual((self.line("lib-c"), self.standing("lib-c")), ("Signed: r3. Built: r3.", (3, True)))
        p.run("sprint-start", "user", "1")
        p.run("design", "--lint")

    def test_one_implementation_of_two_components(self) -> None:
        """L9: only lib-a has rework, so lib-b stays complete, also while the work is open."""
        self.begin("one", of("lib-a", "LA-01"), "libs", lib_a="rework")
        self.plan("one", story(1, "libs", "LA-01.1"))
        self.p.run("sprint-start", "one", "1")
        commit(self.p)
        self.assertEqual(self.standing("lib-b"), (1, True))
        self.finish("one", "libs")
        self.assertEqual((self.standing("lib-a"), self.standing("lib-b")), ((2, True), (1, True)))

    def test_work_on_one_component_settles_nothing_of_the_other(self) -> None:
        """lib-b has open rework in `libs`. A later change builds lib-a there, and its stories name lib-a alone."""
        self.begin("one", of("lib-a", "LA-01"), "libs", lib_a="rework", lib_b="rework")
        self.plan("one", story(1, "libs", "LA-01.1"))
        self.assertIn("rework stays open: lib-b (libs)", self.finish("one", "libs"))
        rows = self.begin("two", of("lib-a", "LA-01").replace("work well", "work best"), "libs", lib_a="rework", lib_b="rework")
        self.assertIn("| lib-b | libs | depends on lib-a; open rework from one | rework |", rows)
        self.plan("two", story(1, "libs", "LA-01.1"))
        self.finish("two", "libs")
        self.assertEqual((self.standing("lib-a"), self.standing("lib-b")), ((3, True), (1, False)))
        self.begin("three", of("lib-b", "LB-01"), "lib-b", lib_b="rework")
        self.plan("three", story(1, "lib-b", "LB-01.1"))
        self.finish("three", "lib-b")
        self.assertEqual(self.standing("lib-b"), (2, True))

    def test_a_second_implementation_is_work_for_it_alone(self) -> None:
        p = self.p
        p.write("rs/c.rs", "x\n")
        commit(p)
        CODE["rs"] = "rs/c.rs"
        self.addCleanup(CODE.pop, "rs")
        rows = self.begin("one", on_page(place("rs", "added", "`rs`", "lib-c")), "rs", lib_c="rework")
        self.assertIn("| lib-c | rs | it is built there now | rework |", rows)
        self.assertNotIn("| lib-c | py |", rows)

    def test_a_component_leaves_its_path(self) -> None:
        """app-b gets a second place, so its Path goes, and both places are named."""
        p = self.p
        block = "## Page: app-b/index.md\n\n## Component\n\n### Component: app-b\nChange: modified\n\n- Kind: application\n- Depends on: lib-b, lib-c, deployment-setup\n"
        both = on_page(place("app-b", "added", "`apps/app-b`", "app-b"), place("app-web", "added", "`web`", "app-b"))
        rows = self.begin("one", block + both, "app-b", "web/w.js", app_b="rework", same=True)
        p.run("set", "one", "skip_specs", "true")
        self.assertIn("| app-b | app-b | section 8 changes its design; it is built there now | rework |", rows)
        self.assertIn("| app-b | app-web |", rows)
        self.plan("one", story(1, "app-b", design="app-b Component, implementations#app-b"), story(2, "web/w.js", design="implementations#app-web"))
        CODE["app-web"] = "web/w.js"
        self.addCleanup(CODE.pop, "app-web")
        self.finish("one", "app-b", "app-web")
        self.assertEqual(self.standing("app-b"), (2, True))
        p.run("design", "--lint")
        p.run("audit", "--allow-unsigned")

    def test_a_removed_implementation_leaves_no_code(self) -> None:
        p = self.p
        p.write("js/old.js", "x\n")
        commit(p, "two files")
        p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")
        gone = on_page("### Implementation: js\nChange: removed\n\nReason: nobody uses it.\nMigration: none\n\n")
        self.begin("one", gone, "js", same=True)
        p.run("set", "one", "skip_specs", "true")
        self.plan("one", story(1, "js", design="implementations#js"))
        p.run("sprint-start", "one", "1")
        (p.tmp / "js/c.js").unlink()
        built(p, cid="one", backlog=(p.change("one") / "backlog.md").read_text().replace("- [ ]", "- [x]"), code={"tests/test_work.py": "# gone\n"})
        sign(p, "sprint", "1", cid="one")
        self.assertIn("removed implementation 'js' still exists at js: delete it in a sprint", self.out("phase", "one", "retro"))

    def test_open_work_of_a_removed_implementation_passes_to_the_others(self) -> None:
        p = self.p
        self.begin("one", of("lib-c", "LC-01"), "py", lib_c="rework")
        self.plan("one", story(1, "py", "LC-01.1"))
        self.finish("one", "py")
        self.assertEqual(self.standing("lib-c"), (2, False))
        gone = on_page("### Implementation: js\nChange: removed\n\nReason: nobody uses it.\nMigration: none\n\n")
        self.assertIn("| lib-c | py | open rework from one | not affected |", self.begin("two", gone, "js", same=True))
        p.run("set", "two", "skip_specs", "true")
        self.plan("two", story(1, "js", design="implementations#js"))
        p.run("sprint-start", "two", "1")
        (p.tmp / "js/c.js").unlink()
        (p.tmp / "js").rmdir()
        built(p, cid="two", backlog=(p.change("two") / "backlog.md").read_text().replace("- [ ]", "- [x]"), code={"tests/test_work.py": "# gone\n"})
        sign(p, "sprint", "1", cid="two")
        p.run("phase", "two", "retro")
        self.close("two")
        self.assertEqual((self.line("lib-c"), self.standing("lib-c")), ("Signed: r2. Built: r2.", (2, True)))

    def test_a_design_leaves_an_implementation_that_is_built(self) -> None:
        gone = on_page("### Implementation: js\nChange: removed\n\nReason: nobody uses it.\nMigration: none\n\n")
        self.begin("one", gone, kind="design")
        self.assertIn("section 8 removes the implementation 'js', which is built", self.out("check", "one"))


class Builds(Several):
    def test_each_implementation_has_its_own_build(self) -> None:
        p = self.p
        self.designed("split", of("deployment-setup", "DS-01", "DS-03"), deployment_setup="rework")
        self.assertEqual(self.line("deployment-setup"), "Signed: r2. Built: r1. Rework: open, from [split](../decisions/split.md). Not finished in: setup-core, setup-app-b.")
        self.assertIn("the design 'split' isn't built in setup-core, setup-app-b", self.out("next", ok=True))
        f = self.build_file("core", ("deployment-setup", "setup-core"))
        self.assertIn("| deployment-setup | setup-core | r2 | split |", f.read_text())
        self.assertNotIn("setup-app-b", f.read_text())
        self.plan("core", story(1, "setup-core", "DS-01.1"))         # DS-03 is built elsewhere, so no story has to cover it
        g = self.build_file("deploy", ("deployment-setup", "setup-app-b"))
        self.assertIn("| deployment-setup | setup-app-b | r2 | split |", g.read_text())
        self.plan("deploy", story(1, "setup-app-b", "DS-03.1"))
        out = self.finish("core", "setup-core")
        self.assertNotIn("Not finished", out)
        self.assertEqual(self.line("deployment-setup"), "Signed: r2. Built: r1. Rework: open, from [split](../decisions/split.md). Not finished in: setup-app-b.")
        self.assertEqual(self.standing("deployment-setup"), (2, False))
        self.assertIn("Signed, and not built yet: [split]", (p.tmp / "docs/design/deployment-setup/work.md").read_text())
        self.finish("deploy", "setup-app-b")
        self.assertEqual((self.line("deployment-setup"), self.standing("deployment-setup")), ("Signed: r2. Built: r2.", (2, True)))
        self.assertNotIn("not built yet", (p.tmp / "docs/design/deployment-setup/work.md").read_text())
        p.run("design", "--lint")
        p.run("audit", "--allow-unsigned")

    def test_what_a_build_file_says_about_places(self) -> None:
        self.designed("split", of("deployment-setup", "DS-01", "DS-03"), deployment_setup="rework")
        f = self.build_file("core", ("deployment-setup", "setup-core"))
        good = f.read_text()
        row = "| deployment-setup | setup-core | r2 | split |"
        for new, says in ((row.replace("setup-core", "setup"), "'deployment-setup' has nothing that waits to be built in 'setup'. Its rows are:\n      " + row),
                          (f"{row}\n{row}", "'deployment-setup' (setup-core) is there twice"), (row.replace("| setup-core ", "| "), "must say the component, where it is built")):
            with self.subTest(new):
                f.write_text(good.replace(row, new))
                self.assertIn(says, self.out("check", "core"))
        f.write_text(good.replace(row, f"{row}\n{row.replace('setup-core', 'setup-app-b')}"))
        self.p.run("phase", "core", "accredit")
        reviews(self.p, "core")
        self.p.run("phase", "core", "scrum")
        self.p.write("specmaker/changes/core/backlog.md", backlog(story(1, "setup-core", "DS-01.1, DS-03.1")))
        commit(self.p)
        self.assertIn("no story about 'deployment-setup' changes a file in 'setup-app-b'", self.out("phase", "core", "sprint", "--agreed", "yes"))

    def test_one_change_builds_a_place_at_a_time(self) -> None:
        self.designed("split", of("deployment-setup", "DS-01", "DS-03"), deployment_setup="rework")
        self.build_file("core", ("deployment-setup", "setup-core"))
        self.plan("core", story(1, "setup-core", "DS-01.1"))
        p = self.p
        p.run("sprint-start", "core", "1")
        built(p, cid="core", backlog=(p.change("core") / "backlog.md").read_text().replace("- [ ]", "- [x]"), code={CODE["setup-core"]: "x\n", "tests/test_work.py": "# DS-01.1\n"})
        sign(p, "sprint", "1", cid="core")
        self.build_file("again", ("deployment-setup", "setup-core"))
        self.assertIn("'core' builds 'deployment-setup' (setup-core) already: one change builds it at a time", self.out("check", "again"))
        self.build_file("deploy", ("deployment-setup", "setup-app-b"))
        p.run("check", "deploy")

    def test_a_new_component_in_two_places(self) -> None:
        """All of it is designed first. Each build has what its implementation covers."""
        p = self.p
        new = ("## Page: lib-d/index.md\n\n## Component\n\n### Component: lib-d\nChange: added\n\n- Kind: library\n- Depends on: none\n\n"
               "## Page: lib-d/work.md\n\n## Overview\n\n### Purpose\nChange: added\n\nBehaviour of work, described for every part that relies on it.\n\n## Requirements\n\n"
               + requirement("LD-01") + "\n" + requirement("LD-02"))
        CODE.update({"d-one": "one/d.py", "d-two": "two/d.py"})
        self.addCleanup(lambda: [CODE.pop(x) for x in ("d-one", "d-two")])
        self.designed("more", new + on_page(place("d-one", "added", "`one`", "lib-d: LD-01"), place("d-two", "added", "`two`", "lib-d: LD-02")))
        self.assertEqual(self.line("lib-d"), "Signed: r1. Built: not yet. Not finished in: d-one, d-two.")
        p.run("design", "--lint")                        # their folders aren't there yet, and needn't be
        for cid, name, rid, line in (("first", "d-one", "LD-01", "Signed: r1. Built: not yet. Not finished in: d-two."), ("second", "d-two", "LD-02", "Signed: r1. Built: r1.")):
            self.build_file(cid, ("lib-d", name))
            self.plan(cid, story(1, name, f"{rid}.1"))
            self.finish(cid, name)
            self.assertEqual(self.line("lib-d"), line)
            p.run("design", "--lint")
        p.run("audit", "--allow-unsigned")

    def test_a_drop_takes_an_implementation_back(self) -> None:
        p = self.p
        before = {f: f.read_text() for f in (p.tmp / "docs/design").rglob("*.md")}
        self.begin("one", on_page(place("js", "modified", folders="`js`, `web`")), kind="design", lib_c="rework", same=True)
        p.run("set", "one", "skip_specs", "true")
        p.run("phase", "one", "accredit")
        reviews(p, "one")
        sign(p, "design", cid="one")
        self.assertIn("Not finished in: js.", self.line("lib-c"))
        sign(p, "drop", "--reason", "no", cid="one")
        self.assertEqual({f: f.read_text() for f in before}, before)


class Gates(Several):
    def gates(self, text: str) -> None:
        pm = self.p.tmp / "specmaker/project.md"
        pm.write_text(re.sub(r"(?s)## Quality Gates.*?(?=\n## |\Z)", "", pm.read_text()).rstrip() + f"\n\n## Quality Gates\n\n{text}")
        commit(self.p, "gates")
        self.p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")

    def test_gates_belong_to_an_implementation(self) -> None:
        p = self.p
        self.gates("- whole: `true`\n\n### py\n- unit: `test -f c.py`\n\n### js\n- unit: `test -f c.js`\n\n### setup-core\n- lint: `true`\n\n### app-b\n- unit: `test -f app.py`\n")
        p.run("design", "--lint")
        self.begin("one", of("lib-c", "LC-01"), "py", lib_c="rework")
        self.plan("one", story(1, "py", "LC-01.1"))
        p.run("sprint-start", "one", "1")
        p.write("py/c.py", "x = 1\n")
        said = p.run("gates", "one", "1", ok=None).stdout
        for x in ("py/unit", "js/unit", "app-b/unit"):        # both places of lib-c, each in its folder, and what depends on it
            self.assertIn(x, said)
        self.assertNotIn("setup-core/lint", said)
        rec = json.loads((p.change("one") / "reviews/sprint-01-gates.json").read_text())
        self.assertEqual({(r["component"], r["cwd"], r["exit"]) for r in rec["results"] if r["component"]}, {("py", "py", 0), ("js", "js", 0), ("app-b", "apps/app-b", 0)})

    def test_gates_under_the_component_are_refused(self) -> None:
        self.gates("### lib-c\n- unit: `true`\n")
        self.assertIn("has gates of 'lib-c', which is built in py, js: gates belong to the implementation", self.out("design", "--lint"))

    def test_gates_of_an_implementation_are_edited_alone(self) -> None:
        p = self.p
        self.gates("### py\n- unit: `true`\n")
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- unit: `true`", "- unit: `echo`"))
        p.write("py/c.py", "x = 5\n")
        commit(p)
        self.assertIn("gates of py: edited beside other work", self.out("audit", "--allow-unsigned", "--base", "main"))


if __name__ == "__main__":
    unittest.main()

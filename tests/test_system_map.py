"""The system map: kinds, deltas, ownership, per-component gates and contracts.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import os
import re
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    APP,
    BACKLOG,
    CHANGES,
    FULL,
    LITE,
    NO_TOPICS,
    RETRO,
    SPRINT,
    Project,
    commit,
    design,
    on_page,
    record,
    relist,
    requirement,
    reviews,
    set_gates,
    sign,
    unsigned,
    verify_sprint,
    without_shared,
    write_area,
)

from ayuna_specmaker.checks import backlog as backlog_checks
from ayuna_specmaker.checks.lite import check_lite_early
from ayuna_specmaker.checks.sprint import check_boundary
from ayuna_specmaker.cli import archive
from ayuna_specmaker.evidence import gates
from ayuna_specmaker.evidence.code import sprint_code
from ayuna_specmaker.git.states import Repo
from ayuna_specmaker.model import workspace
from ayuna_specmaker.model.building import base_hashes
from ayuna_specmaker.model.design_files import design_digests
from ayuna_specmaker.system import check as system_check
from ayuna_specmaker.system import delta as system_delta
from ayuna_specmaker.system import map as system_map

NEW_MAP = """\

## Page: script-d/index.md

## Component

### Component: script-d
Change: added

- Kind: script
- Path: setup.sh
- Supports: app
"""


MAP = """\
### Component: lib-a

- Kind: library
- Path: libs/lib-a
- Depends on: none

### Component: app-b

- Kind: application
- Path: apps/app-b
- Depends on: lib-a

### Component: tool-c

- Kind: tool
- Path: tools/tool-c
- Supports: app-b
"""


def put(p: Project, text: str, shared: str = "- `README.md`\n", gates: str = "") -> None:
    """Write these components to their pages, and the shared paths and gates of components to project.md."""
    for old in (p.tmp / "docs/design").glob("*/index.md"):
        old.unlink()
    for block in re.split(r"(?m)^(?=### Component: )", text)[1:]:
        name = re.match(r"### Component: (\S+)", block)[1]
        p.write(f"docs/design/{name}/index.md", f"# {name}\n\n## Component\n\n{block.rstrip()}\n")
    pm = p.tmp / "specmaker/project.md"
    said = re.sub(r"(?ms)^### [a-z-]+\n.*?(?=^#)", "", without_shared(pm.read_text()).rstrip() + "\n")
    if gates:
        said = re.sub(r"(?ms)(^## Quality Gates\n.*?)(?=^## )", lambda m: m[1] + gates + "\n", said)
    pm.write_text(said + f"\n## Shared Paths\n\n{shared}")
    relist(p)


WITH_CONTRACTS = (MAP.replace("- Path: libs/lib-a\n", "- Path: libs/lib-a\n- Contracts:\n  - api: `libs/lib-a/api`\n")
                  .replace("- Path: apps/app-b\n", "- Path: apps/app-b\n- Contracts:\n  - http: `apps/app-b/openapi.yaml`\n")
                  .replace("- Supports: app-b\n", "- Supports: app-b\n- Uses: app-b/http\n"))


def component(change: str, name: str, fields: str) -> str:
    """A component in section 8 of a record."""
    return f"### Component: {name}\nChange: {change}\n\n{fields}\n"


SCRIPT_D = "- Kind: script\n- Path: seed.sh\n- Supports: app-b\n"
TOOL_C = "- Kind: tool\n- Path: tools/tool-c\n- Supports: app-b, lib-a\n"
GONE = "- Reason: unused\n- Migration: none\n"


class SystemMap(unittest.TestCase):
    """The system map: component kinds, map rules, system deltas, ownership and archive."""

    def setUp(self) -> None:
        self.p = Project()
        self.p.run("init")
        unsigned(self.p)
        self.body = {**LITE}

    def tearDown(self) -> None:
        self.p.cleanup()

    def section(self, n: int, text: str) -> None:
        """Change one section of the record of x."""
        self.body[n] = text
        record(self.p, "x", self.body)

    def components(self, *blocks: str) -> None:
        """Section 8 of the record of x changes these components."""
        self.section(8, NO_TOPICS + self.pages(*blocks))

    def pages(self, *blocks: str) -> str:
        return "\n".join(f"## Page: {re.match(r'### Component: (.+)', b)[1]}/index.md\n\n## Component\n\n{b}" for b in blocks)

    def living_repo(self) -> None:
        p = self.p
        for d in ("libs/lib-a", "apps/app-b", "tools/tool-c"):
            p.write(f"{d}/README", "x\n")
        p.write("README.md", "# r\n")
        put(p, MAP)
        write_area(p, "area-x/core", "AXC", of="lib-a")
        write_area(p, "area-x/api", "AXA", of="app-b")

    def lint(self, text: str, ok: bool, **more: str) -> str:
        put(self.p, text, **more)
        return self.p.run("design", "--lint", ok=ok).stdout

    # ---- format and kinds

    def test_shared_paths_format(self) -> None:
        self.living_repo()
        out = self.lint(MAP, ok=False, shared="- `README.md`\n- `docs/` - guides\n- README\n")
        self.assertIn("'- README' in the shared paths must read '- `<path>`'", out)
        self.assertNotIn("docs/' in the", out)

    def test_before_the_first_component(self) -> None:
        p = self.p
        self.assertIn("no component is described yet", p.run("design", "--map").stdout)
        self.assertIn("no component is described yet", p.run("doctor").stdout)
        p.run("new", "x", "--track", "lite")
        self.assertEqual(system_check.check_system(workspace.Workspace(p.tmp / "specmaker").change("x")).errors, [])

    def test_kind_rules(self) -> None:
        self.living_repo()
        self.assertIn("PASS", self.p.run("design", "--lint").stdout)
        p = self.p
        p.write("tools/tool-c/run.sh", "x\n")
        cases = [
            ("- Kind: library\n- Path: libs/lib-a", "- Kind: service\n- Path: libs/lib-a", "must be library, application"),
            ("- Path: libs/lib-a\n- Depends on: none", "- Path: libs/lib-a\n- Depends on: none\n- Supports: app-b",
             "only tools and scripts support"),
            ("- Kind: tool\n- Path: tools/tool-c", "- Kind: script\n- Path: tools/tool-c", "must be one file"),
            ("- Kind: tool\n- Path: tools/tool-c", "- Kind: tool\n- Path: tools/tool-c/run.sh", "must be a folder"),
            ("- Path: apps/app-b", "- Path: apps/app-b/../x", "must not contain '..'"),
            ("- Path: apps/app-b", "- Path: libs/lib-a/sub", "overlap"),
            ("- Path: apps/app-b", "- Path: apps/app-b\n- Capabilities: area-x/api, area-x/nope", "has no page app-b/area-x/nope.md in the master"),
            ("- Path: tools/tool-c", "- Path: tools/missing", "does not exist"),
            ("- Supports: app-b", "- Supports: ghost", "unknown component 'ghost'"),
            ("- Supports: app-b", "- Supports: app-b\n- Gates:\n    - test: `true`", "under '### tool-c' in '## Quality Gates'"),
        ]
        for old, new, msg in cases:
            self.assertEqual(MAP.count(old), 1, old)
            out = self.lint(MAP.replace(old, new), ok=False)
            self.assertIn(msg, out, (new, out))
        self.assertIn("doesn't name area-x/api under Capabilities", self.lint(MAP.replace("- Path: apps/app-b", "- Path: apps/app-b\n- Capabilities: none"), ok=True))
        put(p, MAP)
        f = p.tmp / "docs/design/tool-c/index.md"
        good = f.read_text()
        f.write_text(good.replace("## Component\n", "## Parts\n"))
        self.assertIn("is no group of this page", p.run("design", "--lint", ok=False).stdout)
        f.write_text(good.replace("## Component\n", "## Overview\n"))
        self.assertIn("needs the block '### Component: tool-c' under 'Component'", p.run("design", "--lint", ok=False).stdout)
        self.assertIn("is not a component field", self.lint(MAP.replace(
            "- Supports: app-b", "- Supports: app-b\n- Owner: team"), ok=True))

    def test_cycles(self) -> None:
        self.living_repo()
        self.p.write("libs/lib-z/x", "x\n")
        lib_z = "\n### Component: lib-z\n- Kind: library\n- Path: libs/lib-z\n- Depends on: lib-a\n"
        write_area(self.p, "area-x/z", "AXZ", of="lib-z", fields="- Kind: library\n- Path: libs/lib-z\n")
        text = MAP + lib_z
        self.lint(text, ok=True)
        out = self.lint(text.replace("- Depends on: none", "- Depends on: lib-z", 1), ok=False)
        self.assertIn("lib-a -> lib-z -> lib-a: these components need each other through Depends on and Uses", out)
        out = self.lint(text.replace("- Supports: app-b", "- Supports: tool-c"), ok=False)
        self.assertIn("supports itself", out)

    def test_owner_lookup(self) -> None:
        self.living_repo()
        out = self.p.run("design", "--owner", "libs/lib-a/x.go", "README.md", "docs/x.md", ok=False).stdout
        self.assertIn("libs/lib-a/x.go: lib-a", out)
        self.assertIn("README.md: shared", out)
        self.assertIn("docs/x.md: UNOWNED", out)
        rows = json.loads(self.p.run("design", "--map", "--json").stdout)
        self.assertEqual(rows["components"]["app-b"]["depends_on"], ["lib-a"])

    # ---- deltas

    def delta(self, *blocks: str, ok: bool) -> str:
        p = self.p
        if not (p.change("x") / "change.json").is_file():
            p.run("new", "x", "--track", "lite")
        self.components(*blocks)
        return p.run("check", "x", "system", ok=ok).stdout + p.run("check", "x", "record", ok=None).stdout

    def test_delta_rules(self) -> None:
        self.living_repo()
        self.delta(component("added", "script-d", SCRIPT_D), ok=True)
        self.assertIn("script-d", self.p.run("design", "--map", "--change", "x").stdout)
        self.assertIn("is in lib-a/index.md already", self.delta(component("added", "lib-a", SCRIPT_D), ok=False))
        self.assertIn("so it can't be modified", self.delta(component("modified", "script-d", SCRIPT_D), ok=False))
        self.assertIn("needs the line 'Reason: ...'", self.delta(component("removed", "tool-c", ""), ok=True))
        # removing a component leaves its capability's requirements behind
        out = self.delta(component("removed", "app-b", GONE), ok=False)
        self.assertIn("leaves capability 'app-b/area-x/api' with requirements AXA-01", out)
        self.assertIn("unknown component 'app-b'", out)      # tool-c still supports it
        # an application without behaviour is refused
        bare = component("added", "app-e", "- Kind: application\n- Path: apps/app-e\n")
        self.assertIn("application 'app-e' needs at least one capability: a page app-e/<capability>.md", self.delta(bare, ok=False))
        self.section(8, NO_TOPICS + self.pages(bare) + on_page("area-y", requirement("AY-01"), new=True).replace(APP, "").replace("app/area-y", "app-e/area-y"))
        self.assertIn("system: PASS", self.p.run("check", "x", "system").stdout)

    def test_components_are_locked_and_checked_for_drift(self) -> None:
        self.living_repo()
        p = self.p
        p.run("new", "x", "--track", "lite")
        c = workspace.Workspace(p.tmp / "specmaker").change("x")
        before = design_digests(c)
        self.components(component("modified", "tool-c", TOOL_C))
        self.assertNotEqual(design_digests(c), before)
        self.assertIn("tool-c/index.md#tool-c", base_hashes(c))

    # ---- ownership and the lifecycle

    def test_lifecycle_creates_map(self) -> None:
        p = self.p
        set_gates(p)
        p.write(".gitignore", "results.xml\n")
        p.write("README.md", "# r\n")
        p.write("setup.sh", "echo setup\n")
        p.write("src/app.py", "print('hi')\n")
        commit(p)
        p.sh("git branch -M main && git checkout -qb feat")
        p.run("new", "session-expiry")
        changes = CHANGES.replace("- Structure: N/A: the middleware is there already\n", "").replace("- Path: .\n", "- Path: src\n")
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(without_shared(pm.read_text()) + "\n## Shared Paths\n\n- `tests/`\n- `README.md`\n")
        commit(p, "shared")
        boundary = FULL[7].replace("`src/session.py` and", "`src/session.py`, `setup.sh` and")
        plan = BACKLOG.replace("files: src/session.py", "files: src/session.py, setup.sh")
        impact = FULL[2].replace("in `src/`", "in `src/`, `setup.sh`")
        design(p, {2: impact, 7: boundary, 8: changes + NEW_MAP})
        p.run("check", "session-expiry", "design")
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        p.run("phase", "session-expiry", "scrum")
        p.write("specmaker/changes/session-expiry/backlog.md", plan)
        record(p, sections={2: impact, 7: boundary, 8: changes + NEW_MAP + "\n" + self.pages(component("added", "late", "- Kind: tool\n- Path: late\n"))})
        self.assertIn("was edited after its last review", p.run("ask", "session-expiry", "design", ok=False).stdout)
        record(p, sections={2: impact, 7: boundary, 8: changes + NEW_MAP})
        # a task file outside every component is refused
        p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG.replace(
            "files: src/session.py", "files: src/session.py, lib/helper.py"))
        self.assertIn("'lib/helper.py' is in no component", p.run("check", "session-expiry", "backlog",
                                                                  ok=False).stdout)
        p.write("specmaker/changes/session-expiry/backlog.md", plan)
        sign(p, "design")
        p.run("phase", "session-expiry", "sprint")
        commit(p)
        p.run("sprint-start", "session-expiry", "1")
        p.write("specmaker/changes/session-expiry/sprints/sprint-01.md", SPRINT.replace(
            "## Deviations\n", "## Deviations\n- [x] `other/x.py` - needed (L-001)\n"))
        p.write("src/session.py", "x = 1\n")
        p.write("setup.sh", "echo ready\n")
        p.write("tests/test_session.py", "# covers: AUTH-01.1\n# covers: AUTH-01.2\n")
        p.write("other/x.py", "x = 1\n")
        p.write("specmaker/changes/session-expiry/backlog.md", plan.replace("- [ ]", "- [x]"))
        commit(p, "build")
        verify_sprint(p)
        out = p.run("ask", "session-expiry", "sprint", "1", ok=False).stdout
        self.assertIn("other/x.py changed but belongs to no component", out)
        p.sh("git rm -q other/x.py && git commit -qm drop")
        verify_sprint(p)
        sign(p, "sprint", "1")
        impact = p.run("impact", "session-expiry").stdout
        self.assertIn("- Touched: app, script-d", impact)
        # retro checks the paths on disk
        os.rename(p.tmp / "setup.sh", p.tmp / "setup.txt")
        self.assertIn("setup.sh does not exist", p.run("phase", "session-expiry", "retro", ok=False).stdout)
        os.rename(p.tmp / "setup.txt", p.tmp / "setup.sh")
        p.run("phase", "session-expiry", "retro")
        p.write("specmaker/changes/session-expiry/retro.md", RETRO)
        commit(p)
        out = p.run("archive", "session-expiry").stdout
        self.assertIn("app/index.md: Component: app", out)
        living = (p.tmp / "docs/design/script-d/index.md").read_text()
        self.assertIn("### Component: script-d", living)
        self.assertNotIn("Change:", living)
        self.assertIn("PASS", p.run("design", "--lint").stdout)
        self.assertIn("2 component(s)", p.run("doctor").stdout)

    def test_archive_changes_only_the_named_component(self) -> None:
        self.living_repo()
        p = self.p
        p.run("new", "x", "--track", "lite")
        self.components(component("modified", "tool-c", TOOL_C))
        texts, log = archive.master_update(workspace.Workspace(p.tmp / "specmaker").change("x"))
        text = texts[p.tmp / "docs/design/tool-c/index.md"]
        self.assertEqual(log, ["modified tool-c/index.md: Component: tool-c"])
        self.assertIn("- Supports: app-b, lib-a\n\nLast changed by [x](../decisions/x.md)", text)
        self.assertEqual({f.relative_to(p.tmp).as_posix() for f in texts}, {"docs/design/tool-c/index.md", "zensical.toml"})

    def test_removed_component_files_may_be_deleted(self) -> None:
        self.living_repo()
        p = self.p
        p.run("new", "x", "--track", "lite")
        self.components(component("removed", "tool-c", GONE))
        c = workspace.Workspace(p.tmp / "specmaker").change("x")
        self.assertEqual(system_delta.change_unowned(c, ["tools/tool-c/README"], must_be_gone=False), [])   # backlog task
        self.assertEqual(system_delta.change_unowned(c, ["tools/tool-c/README"], must_be_gone=True),         # still on disk
                         ["tools/tool-c/README"])
        self.assertIn("still exists at tools/tool-c", "\n".join(system_check.check_system(c, disk=True).errors))
        shutil.rmtree(p.tmp / "tools")
        self.assertEqual(system_delta.change_unowned(c, ["tools/tool-c/README"], must_be_gone=True), [])
        self.assertEqual(system_check.check_system(c, disk=True).errors, [])

    # ---- review fixes

    def test_change_answers_only_for_its_components(self) -> None:
        self.living_repo()
        p = self.p
        shutil.rmtree(p.tmp / "tools")                                   # living-map drift nobody planned
        self.assertIn("tools/tool-c does not exist", p.run("design", "--lint", ok=False).stdout)
        p.run("new", "x", "--track", "lite")
        c = workspace.Workspace(p.tmp / "specmaker").change("x")
        rep = system_check.check_system(c, disk=True)                               # no delta: a warning only
        self.assertEqual(rep.errors, [])
        self.assertTrue(any("does not exist" in w and "not part of this change" in w for w in rep.warnings))
        # a delta that touches tool-c answers for it
        self.components(component("modified", "tool-c", TOOL_C))
        shutil.rmtree(p.tmp / "tools", ignore_errors=True)               # `record` put a file there, as evidence for its rows
        self.assertIn("tools/tool-c does not exist", "\n".join(system_check.check_system(c, disk=True).errors))
        # removing a library others depend on is the change's problem, though app-b is untouched
        self.components(component("removed", "lib-a", GONE))
        self.assertIn("depends on unknown component 'lib-a'", "\n".join(system_check.check_system(c).errors))

    def test_shared_patterns_match_one_level(self) -> None:
        so = system_map.shared_owns
        self.assertTrue(so("README.md", ["*.md"]))
        self.assertFalse(so("docs/new/guide.md", ["*.md"]))
        self.assertTrue(so("docs/guide.md", ["docs/*.md"]))
        self.assertTrue(so(".github/workflows/ci.yml", [".github"]))
        self.assertTrue(so("docs/a/b.md", ["d*"]))                      # a matching folder covers its contents

    def test_broken_delta_skips_ownership(self) -> None:
        self.living_repo()
        p = self.p
        p.run("new", "x", "--track", "lite")
        self.components(component("modified", "tool-x", "- Kind: tool\n- Path: tools/tool-x\n"))
        c = workspace.Workspace(p.tmp / "specmaker").change("x")
        self.assertIsNone(system_delta.change_unowned(c, ["tools/tool-x/run.sh"], must_be_gone=False))
        p.write("specmaker/changes/x/backlog.md", BACKLOG.replace("files: src/session.py", "files: tools/tool-x/run.sh"))
        out = p.run("check", "x", "backlog", ok=False).stdout
        self.assertIn("not checked against the system map", out)
        self.assertNotIn("'tools/tool-x/run.sh' is in no component", out)

    def test_root_component_and_shared(self) -> None:
        p = self.p
        p.write("README.md", "# r\n")
        put(p, "### Component: app\n- Kind: application\n- Path: .\n")
        write_area(p, "area-x/core", "AXC")
        p.run("design", "--lint")
        self.assertIn("README.md: shared", p.run("design", "--owner", "README.md", "src/x.go").stdout)
        self.assertIn("src/x.go: app", p.run("design", "--owner", "src/x.go").stdout)

    def test_a_component_owns_the_pages_in_its_folder(self) -> None:
        self.living_repo()
        self.assertIn("app-b  (application, apps/app-b)\n  signed r1, built r1, complete\n  capabilities: area-x/api\n", self.p.run("design", "--map").stdout)
        said = json.loads(self.p.run("design", "--map", "--json").stdout)["components"]
        self.assertEqual([said[x]["capabilities"] for x in ("lib-a", "app-b", "tool-c")], [["lib-a/area-x/core"], ["app-b/area-x/api"], []])
        self.p.run("new", "x")
        out = self.p.run("impact", "x", "--reqs", "AXC-01").stdout
        self.assertIn("- Touched: lib-a\n- Depend on them (re-run their gates, check their scenarios): app-b\n", out)

    def test_gate_names_and_json(self) -> None:
        self.living_repo()
        commit(self.p)
        own = "### tool-c\n\n- test: `true`\n- lint: `true`\n"
        self.lint(MAP, ok=True, gates=own)
        listed = json.loads(self.p.run("design", "--map", "--json").stdout)["components"]["tool-c"]["gates"]
        self.assertEqual(listed, [{"name": "test", "command": "true", "results": ""}, {"name": "lint", "command": "true", "results": ""}])
        self.assertIn("more than one gate named 'test'", self.lint(MAP, ok=False, gates=own.replace("- lint:", "- test:")))
        self.assertIn("has gates of 'tool-q', which is no component", self.lint(MAP, ok=True, gates=own.replace("tool-c", "tool-q")))
        for bad, says in (("### Tool C\n\n- test: `true`\n", "must read '### <component>'"), (own + own, "have '### tool-c' twice"),
                          (own.replace("lint", "lint (always)"), "only a gate of the project can be '(always)'"),
                          (own.replace("- lint: `true`", "- lint: true"), "'- lint: true' in the gates of 'tool-c' must read")):
            self.p.sh("git checkout -q specmaker/project.md")
            put(self.p, MAP, gates=bad)
            self.assertIn(says, self.p.run("design", "--lint", ok=False).stderr)

    # ---- phase 2: gates per component

    def begin(self) -> None:
        """Sprint 1 of x starts at the commit checked out."""
        head = self.p.sh("git rev-parse HEAD").strip()
        self.p.edit(lambda st: st["sprints"].update({"1": {
            "status": "active", "run": 1, "started": "2026-01-01T00:00:00+00:00", "stories": ["S1"], "base_sha": head,
            "began": {"commit": head, "on_main": True}}}), "x")

    def scoped(self, gated: str) -> object:
        """A living map whose components in `gated` have a gate that passes only inside their own folder."""
        self.living_repo()
        p = self.p
        set_gates(p, "echo project-gate")
        put(p, MAP, gates="".join(f"### {name}\n\n- test: `test -f README`\n\n" for name in gated.split()))
        p.run("new", "x", "--track", "lite")
        p.sh("git add -A && git commit -qm base && git branch -M main")
        self.begin()
        return workspace.Workspace(p.tmp / "specmaker").change("x")

    def test_gates_follow_the_components_touched(self) -> None:
        p = self.p
        c = self.scoped("lib-a app-b tool-c")
        p.write("apps/app-b/main.go", "x\n")
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertEqual([(g["component"], g["cwd"]) for g in plan if g["name"] != "security"], [("app-b", "apps/app-b"), ("tool-c", "tools/tool-c")])
        self.assertIn("components in scope: app-b, tool-c", notes)
        p.write("libs/lib-a/a.go", "x\n")                                   # a library pulls in what depends on it
        self.assertEqual([g["component"] for g in gates.gate_plan(c, 1)[0] if g["name"] != "security"], ["app-b", "lib-a", "tool-c"])
        p.sh("git add -A && git commit -qm work")
        out = p.run("gates", "x", "1", ok=None).stdout                                # each gate runs in its folder
        self.assertIn("--> lib-a/test: test -f README (in libs/lib-a)", out)
        self.assertNotIn("project-gate", out)
        self.assertEqual(gates.check_gates_evidence(c, 1, Repo(c.ws)).errors, [])
        p.write("libs/lib-a/a.go", "y\n")                                   # edited after the run, not committed
        self.assertIn("the code changed since the gates ran",
                      "\n".join(gates.check_gates_evidence(c, 1, Repo(c.ws)).errors))
        p.sh("git checkout -q -- libs/lib-a/a.go")
        p.write("README.md", "# changed\n")                                 # a shared path brings the project gates
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertEqual(plan[0]["component"], None)
        self.assertTrue(any("README.md is shared" in n for n in notes))
        self.assertIn("gate 'test' was not run", "\n".join(gates.check_gates_evidence(c, 1, Repo(c.ws)).errors))

    def test_always_gates_run_in_every_sprint(self) -> None:
        p = self.p
        c = self.scoped("lib-a app-b tool-c")                                # every component has gates
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- test: `echo project-gate`",
                                             "- test: `echo project-gate`\n- guard (always): `echo whole-repo`"))
        p.write("apps/app-b/main.go", "x\n")
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertEqual([(g["component"], g["name"]) for g in plan if g["name"] != "security"],
                         [(None, "guard"), ("app-b", "test"), ("tool-c", "test")])   # not the plain project gate
        self.assertIn("project.md gates marked (always) run too: guard, security", notes)
        p.write("README.md", "# changed\n")                                 # a shared file: every project gate, once
        names = [g["name"] for g in gates.gate_plan(c, 1)[0] if g["component"] is None and g["name"] != "security"]
        self.assertEqual(names, ["test", "guard"])

    def test_component_without_gates_falls_back(self) -> None:
        p = self.p
        c = self.scoped("app-b")
        p.write("tools/tool-c/run.sh", "x\n")
        plan, notes, uncovered = gates.gate_plan(c, 1)
        self.assertEqual(([g["component"] for g in plan if g["name"] != "security"], uncovered), ([None], []))
        self.assertTrue(any("no gates of their own: tool-c" in n for n in notes))
        # a gate whose command changed after the run needs a new run
        p.run("gates", "x", "1", ok=None)
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("echo project-gate", "echo other"))
        self.assertIn("ran `echo project-gate` but is now `echo other`", "\n".join(gates.check_gates_evidence(c, 1, Repo(c.ws)).errors))
        # with no project.md gates, nothing covers tool-c: say so
        pm.write_text(pm.read_text().replace("- test: `echo other`\n", ""))
        plan, notes, uncovered = gates.gate_plan(c, 1)
        self.assertEqual(([g["name"] for g in plan], uncovered), (["security"], ["tool-c"]))
        self.assertTrue(any("no gate covers tool-c" in w for w in gates.check_gates_evidence(c, 1, Repo(c.ws)).warnings))

    def test_unknown_scope_runs_every_gate(self) -> None:
        p = self.p
        c = self.scoped("lib-a app-b")
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- test: `echo project-gate`\n", ""))
        c.state["sprints"] = {}                                              # no git base
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertEqual([g["component"] for g in plan if g["name"] != "security"], ["app-b", "lib-a"])
        self.assertIn("can't tell what this sprint changed", notes[0])
        self.assertIn("no gate covers tool-c", "\n".join(gates.check_gates_evidence(c, 1, Repo(c.ws)).warnings))
        self.assertIn("no gate run that can be read is recorded", "\n".join(gates.check_gates_evidence(c, 1, Repo(c.ws)).errors))
        c = workspace.Workspace(p.tmp / "specmaker").change("x")               # a delta that does not merge
        self.components(component("modified", "nope", "- Kind: tool\n- Path: tools/nope\n"))
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertEqual([g["component"] for g in plan if g["name"] != "security"], ["app-b", "lib-a"])
        self.assertIn("does not merge", notes[0])

    # ---- phase 3: contracts

    def contract_repo(self, declared: str = "") -> object:
        """lib-a exposes api (used by its dependent app-b); app-b exposes http, used by tool-c."""
        self.scoped("lib-a app-b tool-c")
        p = self.p
        p.write("libs/lib-a/api/types.go", "x\n")
        p.write("apps/app-b/openapi.yaml", "x\n")
        put(p, WITH_CONTRACTS, gates="".join(f"### {name}\n\n- test: `test -f README`\n\n" for name in ("lib-a", "app-b", "tool-c")))
        self.section(7, LITE[7] + "\n### Contracts\n- auth/login: prose about an endpoint, not a declaration\n" + declared)
        p.sh("git add -A && git commit -qm contracts")
        self.begin()
        return workspace.Workspace(p.tmp / "specmaker").change("x")

    def test_a_changed_contract_needs_the_full_track(self) -> None:
        c = self.contract_repo("- lib-a/api: compatible\n")
        c.state.update(track="lite", phase="propose", approval=None)
        self.assertIn("because it changes the contract lib-a/api", " ".join(check_lite_early(c).errors))

    def test_contract_map_rules(self) -> None:
        self.contract_repo()
        p = self.p
        out = p.run("design", "--map").stdout
        self.assertIn("contract api: libs/lib-a/api (used by app-b)", out)
        self.assertIn("contract http: apps/app-b/openapi.yaml (used by tool-c)", out)
        js = json.loads(p.run("design", "--map", "--json").stdout)["components"]
        self.assertEqual(js["tool-c"]["uses"], ["app-b/http"])
        self.assertIn("PASS", p.run("design", "--lint").stdout)
        text = WITH_CONTRACTS
        for old, new, msg in (
                ("  - api: `libs/lib-a/api`", "  - api: `apps/app-b/api`", "must lie inside the component"),
                ("- Uses: app-b/http", "- Uses: app-b/grpc", "'app-b' has no contract named 'grpc'"),
                ("- Uses: app-b/http", "- Uses: app-b", "must name a contract as <component>/<contract>"),
                ("  - api: `libs/lib-a/api`", "  - api: `libs/lib-a/gone`", "contract 'api' (libs/lib-a/gone) does not exist"),
                ("- Contracts:\n  - api: `libs/lib-a/api`", "- Contracts: libs/lib-a/api", "list contracts as nested bullets")):
            self.assertIn(msg, self.lint(text.replace(old, new), ok=False), msg)
        # a contract library (a .proto set, say) owns no capability; its dependents are its users
        (p.tmp / "docs/design/lib-a/area-x/core.md").unlink()
        self.lint(text, ok=True)
        self.assertIn("contract api: libs/lib-a/api (used by app-b)", p.run("design", "--map").stdout)
        bare = text.replace("- Contracts:\n  - api: `libs/lib-a/api`\n", "", 1)
        self.assertIn("or, as a library of shared definitions, its Contracts", self.lint(bare, ok=False))
        (p.tmp / "docs/design/app-b/area-x/api.md").unlink()
        self.assertIn("application 'app-b' needs at least one capability", self.lint(text, ok=False))

    def test_contract_declarations(self) -> None:
        c = self.contract_repo("- lib-a/api: compatible\n- app-b/http: breaking\n- app-b/nope: compatible\n")
        errs = "\n".join(system_check.check_system(c).errors)
        self.assertIn("breaking contract 'app-b/http' needs its decision", errs)
        self.assertIn("declares contract 'app-b/nope', which is in no component's Contracts", errs)
        self.assertNotIn("auth/login", errs)
        self.section(7, self.body[7].replace("- app-b/http: breaking\n- app-b/nope: compatible\n", "- app-b/http: breaking (D2)\n"))
        self.assertIn("names D2, which is no decision in section 6", "\n".join(system_check.check_system(c).errors))
        self.section(6, "### D2: New HTTP API\n- Why: x\n- Decided by: Ravi\n- Costly to reverse: no\n\n" + self.body[6])
        self.assertEqual([e for e in system_check.check_system(c).errors if "contract" in e], [])
        # a delta that moves a contract must declare it
        self.components(component("modified", "lib-a", "- Kind: library\n- Path: libs/lib-a\n"
                                  "- Contracts:\n    - api: `libs/lib-a/api/v2`\n"))
        self.section(7, self.body[7].replace("- lib-a/api: compatible\n", ""))
        self.assertIn("section 8 moves or removes contract 'lib-a/api'", "\n".join(system_check.check_system(c).errors))

    def test_breaking_contract_users_need_tasks(self) -> None:
        p = self.p
        c = self.contract_repo("- app-b/http: breaking (D1)\n")
        p.write("specmaker/changes/x/backlog.md", BACKLOG.replace("tests/test_session.py", "apps/app-b/openapi.yaml")
                .replace("src/session.py", "apps/app-b/main.go"))
        errs = "\n".join(backlog_checks.check_backlog(c)[0].errors)
        self.assertIn("'tool-c' uses 'app-b/http', which this change breaks, but no task changes 'tool-c'", errs)
        p.write("specmaker/changes/x/backlog.md", BACKLOG.replace("tests/test_session.py", "apps/app-b/openapi.yaml")
                .replace("src/session.py", "tools/tool-c/run.sh"))
        self.assertNotIn("which this change breaks", "\n".join(backlog_checks.check_backlog(c)[0].errors))
        self.assertIn("app-b/http (breaking, D1): used by tool-c", p.run("impact", "x").stdout)

    def test_changed_contract_must_be_declared(self) -> None:
        p = self.p
        c = self.contract_repo()
        p.write("apps/app-b/openapi.yaml", "changed\n")
        p.write("specmaker/changes/x/backlog.md", BACKLOG.replace("tests/test_session.py", "apps/app-b/openapi.yaml"))
        b = backlog_checks.check_backlog(c)[1]
        errs = "\n".join(check_boundary(c, 1, b, sprint_code(c, Repo(c.ws), c.state["sprints"]["1"], Repo(c.ws).files_on_disk())).errors)
        self.assertIn("contract 'app-b/http' changed, but the record does not declare it", errs)
        self.assertEqual([g["component"] for g in gates.gate_plan(c, 1)[0] if g["name"] != "security"], ["app-b", "tool-c"])  # its user joins
        self.assertIn("S1 changes contract 'app-b/http', which the record does not declare",   # caught at scrum
                      "\n".join(backlog_checks.check_backlog(c)[0].errors))
        self.section(7, self.body[7] + "- **app-b/http**: compatible\n")                  # bold is fine
        self.assertNotIn("does not declare", "\n".join(check_boundary(c, 1, b, sprint_code(c, Repo(c.ws), c.state["sprints"]["1"], Repo(c.ws).files_on_disk())).errors))
        self.assertNotIn("does not declare", "\n".join(backlog_checks.check_backlog(c)[0].errors))

    def test_new_contract_needs_no_declaration(self) -> None:
        p = self.p
        c = self.contract_repo()
        self.components(component("added", "app-c", "- Kind: application\n- Path: apps/app-c\n"
                                  "- Contracts:\n    - http: `apps/app-c/openapi.yaml`\n"))
        p.write("apps/app-c/openapi.yaml", "x\n")
        p.write("specmaker/changes/x/backlog.md", BACKLOG.replace("tests/test_session.py", "apps/app-c/openapi.yaml"))
        b = backlog_checks.check_backlog(c)[1]
        self.assertNotIn("does not declare", "\n".join(check_boundary(c, 1, b, sprint_code(c, Repo(c.ws), c.state["sprints"]["1"], Repo(c.ws).files_on_disk())).errors))
        self.assertNotIn("does not declare", "\n".join(backlog_checks.check_backlog(c)[0].errors))
        impact = p.run("impact", "x").stdout                       # no requirement changes: task files count
        self.assertIn("- Touched: app-c", impact)
        self.assertIn("  - app-c/http (new): used by nobody", impact)          # not "undeclared"
        p.write("apps/app-b/openapi.yaml", "y\n")                                 # an existing one is
        p.write("specmaker/changes/x/backlog.md", BACKLOG.replace("tests/test_session.py", "apps/app-b/openapi.yaml"))
        self.assertIn("  - app-b/http (undeclared): used by tool-c", p.run("impact", "x").stdout)

    def test_gates_skip_missing_and_invalid_paths(self) -> None:
        p = self.p
        c = self.scoped("app-b")
        # a tool this change adds in a later sprint: in scope as app-b's support, but no folder yet
        self.components(component("added", "tool-d", "- Kind: tool\n- Path: tools/tool-d\n- Supports: app-b\n"))
        p.write("apps/app-b/main.go", "x\n")
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertEqual([g["component"] for g in plan if g["name"] != "security"], [None, "app-b"])  # tool-c has no gates
        self.assertTrue(any("skipped (path invalid or not a folder yet): tool-d" in n for n in notes))
        p.run("gates", "x", "1", ok=None)
        # a hand-edited living map path outside the project is never used as a working folder
        sm = p.tmp / "docs/design/app-b/index.md"
        sm.write_text(sm.read_text().replace("- Path: apps/app-b", "- Path: /tmp/app-b"))
        p.write("libs/lib-a/a.go", "x\n")                                   # app-b in scope as lib-a's dependent
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertNotIn("app-b", [g["component"] for g in plan if g["name"] != "security"])
        self.assertTrue(any("app-b" in n and "skipped" in n for n in notes))


if __name__ == "__main__":
    unittest.main()

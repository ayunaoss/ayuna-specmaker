"""The system map: kinds, deltas, ownership, per-component gates and contracts.

Run: python3 -m unittest discover -s tests -v   (or: python3 -m unittest tests.<module>)
"""

import json
import os
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (  # noqa: E402
    REPO, lld, ADR, BACKLOG, SPRINT, Project, chat_gates, set_gates, design, reviews, living_spec, ADD_REQUIREMENT,
)
from specmaker_core import backlog, gates, merge, phases, workspace  # noqa: E402
from specmaker_core.system import check as system_check  # noqa: E402
from specmaker_core.system import delta as system_delta  # noqa: E402
from specmaker_core.system import map as system_map  # noqa: E402


MAP_DELTA = """\
---
schema: 1
shared:
  - tests/
  - README.md
---
## ADDED Components

### Component: app-s
- Kind: application
- Path: src
- Capabilities: identity/session
- Depends on: none
- Gates:
  - test: `true`

### Component: script-d
- Kind: script
- Path: setup.sh
- Supports: app-s
"""


LIVING_MAP = """\
---
schema: 1
shared:
  - README.md
---
# System map

Intro text that archive keeps.

## Components

### Component: lib-a
- Kind: library
- Path: libs/lib-a
- Capabilities: area-x/core
- Depends on: none

### Component: app-b
- Kind: application
- Path: apps/app-b
- Capabilities: area-x/api
- Depends on: lib-a

### Component: tool-c
- Kind: tool
- Path: tools/tool-c
- Supports: app-b

## Notes

Trailer text that archive keeps.
"""


class SystemMap(unittest.TestCase):
    """The optional system map: component kinds, map rules, system deltas, ownership and archive."""

    def setUp(self) -> None:
        self.p = Project()
        self.p.run("init")
        chat_gates(self.p)

    def tearDown(self) -> None:
        self.p.cleanup()

    def living_repo(self) -> None:
        p = self.p
        for d in ("libs/lib-a", "apps/app-b", "tools/tool-c"):
            p.write(f"{d}/README", "x\n")
        p.write("README.md", "# r\n")
        p.write("specmaker/specs/area-x/core/spec.md", living_spec("area-x/core", "AXC"))
        p.write("specmaker/specs/area-x/api/spec.md", living_spec("area-x/api", "AXA"))
        p.write("specmaker/system.md", LIVING_MAP)

    def lint(self, text: str, ok: bool) -> str:
        self.p.write("specmaker/system.md", text)
        return self.p.run("system", "--lint", ok=ok).stdout

    # ---- format and kinds

    def test_front_matter_subset(self) -> None:
        parse = system_map.parse_front_matter
        s, rep, n = parse("---\nschema: 1\nshared:\n  - a/\n  - 'b c'\n---\n# x\n")
        self.assertEqual((s, rep.ok, n), ({"schema": "1", "shared": ["a/", "b c"]}, True, 6))
        for bad, msg in (("shared: [a, b]", "is a list"), ("owner: me", "unknown front matter key"),
                         ("shared:\n  - &x a", "YAML syntax"), ("schema:\n  nested: 1", "only 'key: value'")):
            rep = parse(f"---\n{bad}\n---\n")[1]
            self.assertTrue(any(msg in e for e in rep.errors), (bad, rep.errors))
        self.assertIn("never closed", parse("---\nschema: 1\n")[1].errors[0])
        self.assertEqual(parse("# no front matter\n")[2], 0)

    def test_no_map_changes_nothing(self) -> None:
        p = self.p
        self.assertIn("one component", p.run("system").stdout)
        self.assertIn("no system map", p.run("doctor").stdout)
        p.run("new", "x", "--track", "lite")
        self.assertEqual(system_check.check_system(workspace.Workspace(p.tmp / "specmaker").change("x")).errors, [])

    def test_kind_rules(self) -> None:
        self.living_repo()
        self.assertIn("PASS", self.p.run("system", "--lint").stdout)
        p = self.p
        p.write("tools/tool-c/run.sh", "x\n")
        cases = [
            ("- Kind: library\n- Path: libs/lib-a\n- Capabilities: area-x/core",
             "- Kind: library\n- Path: libs/lib-a\n- Capabilities: none", "must own at least one capability"),
            ("- Kind: library\n- Path: libs/lib-a", "- Kind: service\n- Path: libs/lib-a", "must be library, application"),
            ("- Depends on: lib-a", "- Depends on: tool-c", "only libraries can be code dependencies"),
            ("- Kind: library\n- Path: libs/lib-a\n- Capabilities: area-x/core\n- Depends on: none",
             "- Kind: library\n- Path: libs/lib-a\n- Capabilities: area-x/core\n- Depends on: none\n- Supports: app-b",
             "only tools and scripts support"),
            ("- Kind: tool\n- Path: tools/tool-c", "- Kind: script\n- Path: tools/tool-c", "must be one file"),
            ("- Kind: tool\n- Path: tools/tool-c", "- Kind: tool\n- Path: tools/tool-c/run.sh", "must be a folder"),
            ("- Path: apps/app-b", "- Path: apps/app-b/../x", "must not contain '..'"),
            ("- Path: apps/app-b", "- Path: libs/lib-a/sub", "overlap"),
            ("- Capabilities: area-x/api", "- Capabilities: area-x/core", "owned by both"),
            ("- Capabilities: area-x/api", "- Capabilities: area-x/nope", "has no living spec"),
            ("- Path: tools/tool-c", "- Path: tools/missing", "does not exist"),
            ("- Supports: app-b", "- Supports: ghost", "unknown component 'ghost'"),
            ("### Component: tool-c", "### Component: Tool_C", "kebab-case"),
            ("- Supports: app-b", "- Supports: app-b\n- Gates: `true`", "nested bullets"),
        ]
        for old, new, msg in cases:
            self.assertEqual(LIVING_MAP.count(old), 1, old)
            out = self.lint(LIVING_MAP.replace(old, new), ok=False)
            self.assertIn(msg, out, (new, out))
        self.assertIn("needs front matter", self.lint(LIVING_MAP.split("---\n", 2)[2], ok=False))
        self.assertIn("belongs in a change's system delta",
                      self.lint(LIVING_MAP.replace("## Components", "## ADDED Components"), ok=False))
        self.assertIn("is not a component field", self.lint(LIVING_MAP.replace(
            "- Supports: app-b", "- Supports: app-b\n- Owner: team"), ok=True))

    def test_cycles(self) -> None:
        self.living_repo()
        self.p.write("libs/lib-z/x", "x\n")
        self.p.write("specmaker/specs/area-x/z/spec.md", living_spec("area-x/z", "AXZ"))
        lib_z = ("### Component: lib-z\n- Kind: library\n- Path: libs/lib-z\n- Capabilities: area-x/z\n"
                 "- Depends on: lib-a\n\n## Notes")
        text = LIVING_MAP.replace("## Notes", lib_z)
        self.lint(text, ok=True)
        out = self.lint(text.replace("- Depends on: none", "- Depends on: lib-z", 1), ok=False)
        self.assertIn("Depends on cycle: lib-a -> lib-z -> lib-a", out)
        out = self.lint(text.replace("- Supports: app-b", "- Supports: tool-c"), ok=False)
        self.assertIn("supports itself", out)

    def test_owner_lookup(self) -> None:
        self.living_repo()
        out = self.p.run("system", "--owner", "libs/lib-a/x.go", "README.md", "docs/x.md", ok=False).stdout
        self.assertIn("libs/lib-a/x.go: lib-a", out)
        self.assertIn("README.md: shared", out)
        self.assertIn("docs/x.md: UNOWNED", out)
        rows = json.loads(self.p.run("system", "--json").stdout)
        self.assertEqual(rows["components"]["app-b"]["depends_on"], ["lib-a"])

    # ---- deltas

    def delta(self, text: str, ok: bool) -> str:
        p = self.p
        if not (p.change("x") / "change.json").is_file():
            p.run("new", "x", "--track", "lite")
        p.write("specmaker/changes/x/system.md", text)
        return p.run("check", "x", "system", ok=ok).stdout

    def test_delta_rules(self) -> None:
        self.living_repo()
        add = "## ADDED Components\n\n### Component: script-d\n- Kind: script\n- Path: seed.sh\n- Supports: app-b\n"
        self.delta(add, ok=True)
        self.assertIn("script-d", self.p.run("system", "--change", "x").stdout)
        self.assertIn("already exists", self.delta(add.replace("script-d", "lib-a"), ok=False))
        self.assertIn("not in the system map", self.delta(add.replace("ADDED", "MODIFIED"), ok=False))
        self.assertIn("needs a '- Reason: ...'", self.delta(
            "## REMOVED Components\n\n### Component: tool-c\n", ok=False))
        self.assertIn("only for the change that creates the map", self.delta("---\nschema: 1\n---\n" + add, ok=False))
        self.assertIn("outside an ADDED, MODIFIED or REMOVED", self.delta(
            "## Components\n\n### Component: z\n- Kind: tool\n- Path: z\n", ok=False))
        # removing a component leaves its capability's requirements behind
        out = self.delta("## REMOVED Components\n\n### Component: app-b\n- Reason: merged into lib-a\n", ok=False)
        self.assertIn("leaves capability 'area-x/api' with requirements AXA-01", out)
        self.assertIn("unknown component 'app-b'", out)      # tool-c still supports it
        # a new capability nobody owns is system-level: allowed, with a warning
        self.p.write("specmaker/changes/x/specs/area-y/spec.md", ADD_REQUIREMENT.replace(
            "identity/session", "area-y").replace("AUTH-04", "AY-01").replace(
            "## ADDED", "## Purpose\n\nCross-cutting behaviour that no single component delivers on its own.\n\n## ADDED"))
        self.assertIn("owned by no component (system-level)", self.delta(add, ok=True))

    def test_delta_locked_and_base_drift(self) -> None:
        self.living_repo()
        p = self.p
        p.run("new", "x", "--track", "lite")
        p.write("specmaker/changes/x/system.md", "## MODIFIED Components\n\n### Component: tool-c\n- Kind: tool\n"
                "- Path: tools/tool-c\n- Supports: app-b, lib-a\n")
        c = workspace.Workspace(p.tmp / "specmaker").change("x")
        self.assertIn(c.p("system.md"), c.design_files())
        self.assertIn("component:tool-c", merge.base_hashes(c))

    # ---- ownership and the lifecycle

    def test_lifecycle_creates_map(self) -> None:
        p = self.p
        set_gates(p)
        p.write("setup.sh", "echo setup\n")
        p.run("new", "session-expiry")
        design(p)
        p.write("specmaker/changes/session-expiry/system.md", MAP_DELTA)
        p.run("phase", "session-expiry", "propose")
        p.run("check", "session-expiry", "design")
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        p.run("accredit", "session-expiry", "--verdict", "approved", "--by", "Ravi")
        self.assertIn("system.md", p.state()["accreditation"]["lock"])
        sm = p.change() / "system.md"
        sm.write_text(MAP_DELTA + "\n### Component: late\n- Kind: tool\n- Path: late\n")
        self.assertIn("system.md (modified)", p.run("phase", "session-expiry", "scrum", ok=False).stdout)
        sm.write_text(MAP_DELTA)
        p.run("phase", "session-expiry", "scrum")
        # a task file outside every component is refused
        p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG.replace(
            "files: src/session.py", "files: src/session.py, lib/helper.py"))
        self.assertIn("'lib/helper.py' is in no component", p.run("check", "session-expiry", "backlog",
                                                                  ok=False).stdout)
        p.write("specmaker/changes/session-expiry/backlog.md", BACKLOG)
        p.run("approve-plan", "session-expiry", "--by", "Ravi")
        p.run("phase", "session-expiry", "sprint")
        p.write("src/app.py", "print('hi')\n")
        p.sh("git add -A && git commit -qm base")
        p.run("sprint-start", "session-expiry", "1")
        p.write("specmaker/changes/session-expiry/sprints/sprint-01.md", SPRINT.replace(
            "## Deviations\n", "## Deviations\n- [x] `other/x.py` - needed (L-001)\n"))
        p.write("src/session.py", "def idle_ok(m):\n    return m < 30\n")
        p.write("tests/test_session.py", "# covers: AUTH-01.1\n# covers: AUTH-01.2\ndef test():\n    pass\n")
        p.write("other/x.py", "x = 1\n")
        bl = p.change() / "backlog.md"
        bl.write_text(bl.read_text().replace("- [ ]", "- [x]"))
        p.sh("git add -A && git commit -qm build")
        p.run("gates", "session-expiry", "1")
        p.write("specmaker/changes/session-expiry/reviews/sprint-01-verification.md", "# v\n\nVerdict: PASS\n")
        out = p.run("signoff", "session-expiry", "1", "--by", "Ravi", ok=False).stdout
        self.assertIn("other/x.py changed but belongs to no component", out)
        p.sh("git rm -q other/x.py && git commit -qm drop")
        p.run("gates", "session-expiry", "1")
        p.run("signoff", "session-expiry", "1", "--by", "Ravi")
        impact = p.run("impact", "session-expiry").stdout
        self.assertIn("- Touched: app-s", impact)
        self.assertIn("Tools and scripts that support them: script-d", impact)
        # retro checks the paths on disk
        os.rename(p.tmp / "setup.sh", p.tmp / "setup.txt")
        self.assertIn("setup.sh does not exist", p.run("phase", "session-expiry", "retro", ok=False).stdout)
        os.rename(p.tmp / "setup.txt", p.tmp / "setup.sh")
        p.run("phase", "session-expiry", "retro")
        p.write("specmaker/changes/session-expiry/retro.md", "# Retro\n")
        out = p.run("archive", "session-expiry").stdout
        self.assertIn("add     component app-s", out)
        self.assertIn("verified: system map has 2 component(s)", out)
        living = (p.tmp / "specmaker/system.md").read_text()
        self.assertTrue(living.startswith("---\nschema: 1\nshared:\n  - tests/"))
        self.assertIn("### Component: script-d", living)
        self.assertNotIn("ADDED", living)
        self.assertIn("PASS", p.run("system", "--lint").stdout)
        self.assertIn("2 component(s)", p.run("doctor").stdout)

    def test_archive_merge_keeps_untouched_text(self) -> None:
        self.living_repo()
        p = self.p
        p.run("new", "x", "--track", "lite")
        p.write("specmaker/changes/x/system.md",
                "## MODIFIED Components\n\n### Component: tool-c\n- Kind: tool\n- Path: tools/tool-c\n"
                "- Supports: app-b, lib-a\n\n## REMOVED Components\n\n### Component: script-q\n- Reason: x\n")
        self.assertIn("'script-q' is not in the system map", p.run("check", "x", "system", ok=False).stdout)
        p.write("specmaker/changes/x/system.md",
                "## MODIFIED Components\n\n### Component: tool-c\n- Kind: tool\n- Path: tools/tool-c\n"
                "- Supports: app-b, lib-a\n")
        c = workspace.Workspace(p.tmp / "specmaker").change("x")
        plan = {}
        log = system_delta.system_plan(c, plan)
        text = plan[p.tmp / "specmaker/system.md"]
        self.assertIn("modify  component tool-c", log)
        self.assertIn("Intro text that archive keeps.", text)
        self.assertIn("## Notes\n\nTrailer text that archive keeps.", text)
        self.assertIn("- Supports: app-b, lib-a", text)
        self.assertEqual(text.split("### Component: tool-c")[0], LIVING_MAP.split("### Component: tool-c")[0])

    def test_removed_component_files_may_be_deleted(self) -> None:
        self.living_repo()
        p = self.p
        p.run("new", "x", "--track", "lite")
        p.write("specmaker/changes/x/system.md", "## REMOVED Components\n\n### Component: tool-c\n- Reason: unused\n")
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
        self.assertIn("tools/tool-c does not exist", p.run("system", "--lint", ok=False).stdout)
        p.run("new", "x", "--track", "lite")
        c = workspace.Workspace(p.tmp / "specmaker").change("x")
        rep = system_check.check_system(c, disk=True)                               # no delta: a warning only
        self.assertEqual(rep.errors, [])
        self.assertTrue(any("does not exist" in w and "not part of this change" in w for w in rep.warnings))
        # a delta that touches tool-c answers for it
        p.write("specmaker/changes/x/system.md", "## MODIFIED Components\n\n### Component: tool-c\n- Kind: tool\n"
                "- Path: tools/tool-c\n- Supports: app-b\n")
        self.assertIn("tools/tool-c does not exist", "\n".join(system_check.check_system(c, disk=True).errors))
        # removing a library others depend on is the change's problem, though app-b is untouched
        p.write("specmaker/changes/x/system.md", "## REMOVED Components\n\n### Component: lib-a\n- Reason: x\n")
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
        p.write("specmaker/changes/x/system.md", "## MODIFIED Components\n\n### Component: tool-x\n- Kind: tool\n"
                "- Path: tools/tool-x\n")
        c = workspace.Workspace(p.tmp / "specmaker").change("x")
        self.assertIsNone(system_delta.change_unowned(c, ["tools/tool-x/run.sh"], must_be_gone=False))
        p.write("specmaker/changes/x/backlog.md", BACKLOG.replace("files: src/session.py", "files: tools/tool-x/run.sh"))
        out = p.run("check", "x", "backlog", ok=False).stdout
        self.assertIn("not checked against the system map", out)
        self.assertNotIn("'tools/tool-x/run.sh' is in no component", out)

    def test_root_component_and_shared(self) -> None:
        p = self.p
        p.write("specmaker/specs/area-x/core/spec.md", living_spec("area-x/core", "AXC"))
        p.write("README.md", "# r\n")
        p.write("specmaker/system.md", "---\nschema: 1\nshared:\n  - README.md\n---\n# System map\n\n## Components\n\n"
                "### Component: app\n- Kind: application\n- Path: .\n- Capabilities: area-x/core\n")
        p.run("system", "--lint")
        self.assertIn("README.md: shared", p.run("system", "--owner", "README.md", "src/x.go").stdout)
        self.assertIn("src/x.go: app", p.run("system", "--owner", "src/x.go").stdout)
        template = (REPO / "skills/specmaker/assets/templates/system.md").read_text()
        self.assertIn("  - AGENTS.md", template)

    def test_gate_names_and_json(self) -> None:
        self.living_repo()
        text = LIVING_MAP.replace("- Supports: app-b", "- Supports: app-b\n- Gates:\n  - test: `true`\n  - lint: `true`")
        self.lint(text, ok=True)
        listed = json.loads(self.p.run("system", "--json").stdout)["components"]["tool-c"]["gates"]
        self.assertEqual(listed, [{"name": "test", "command": "true"}, {"name": "lint", "command": "true"}])
        self.assertIn("more than one gate named 'test'", self.lint(text.replace("- lint:", "- test:"), ok=False))

    # ---- phase 2: gates per component

    def scoped(self, gated: str) -> object:
        """A living map whose components in `gated` have a gate that passes only inside their own folder."""
        self.living_repo()
        p = self.p
        set_gates(p, "echo project-gate")
        text = LIVING_MAP
        for name, path in (("lib-a", "libs/lib-a"), ("app-b", "apps/app-b"), ("tool-c", "tools/tool-c")):
            if name in gated:
                text = text.replace(f"- Path: {path}\n", f"- Path: {path}\n- Gates:\n  - test: `test -f README`\n")
        p.write("specmaker/system.md", text)
        p.run("new", "x", "--track", "lite")
        p.sh("git add -A && git commit -qm base")
        st = p.state("x")
        st.setdefault("sprints", {})["1"] = {"base_sha": p.sh("git rev-parse HEAD").strip()}
        (p.change("x") / "change.json").write_text(json.dumps(st))
        return workspace.Workspace(p.tmp / "specmaker").change("x")

    def test_gates_follow_the_components_touched(self) -> None:
        p = self.p
        c = self.scoped("lib-a app-b tool-c")
        p.write("apps/app-b/main.go", "x\n")
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertEqual([(g["component"], g["cwd"]) for g in plan], [("app-b", "apps/app-b"), ("tool-c", "tools/tool-c")])
        self.assertIn("components in scope: app-b, tool-c", notes)
        p.write("libs/lib-a/a.go", "x\n")                                   # a library pulls in what depends on it
        self.assertEqual([g["component"] for g in gates.gate_plan(c, 1)[0]], ["app-b", "lib-a", "tool-c"])
        p.sh("git add -A && git commit -qm work")
        out = p.run("gates", "x", "1").stdout                                # each gate runs in its folder
        self.assertIn("--> lib-a/test: test -f README (in libs/lib-a)", out)
        self.assertNotIn("project-gate", out)
        self.assertEqual(gates.check_gates_evidence(c, 1).errors, [])
        p.write("libs/lib-a/a.go", "y\n")                                   # edited after the run, not committed
        self.assertIn("uncommitted changes the gates never saw (libs/lib-a/a.go)",
                      "\n".join(gates.check_gates_evidence(c, 1).errors))
        p.sh("git checkout -q -- libs/lib-a/a.go")
        p.write("README.md", "# changed\n")                                 # a shared path brings the project gates
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertEqual(plan[0]["component"], None)
        self.assertTrue(any("README.md is shared" in n for n in notes))
        self.assertIn("gate 'test' was not run", "\n".join(gates.check_gates_evidence(c, 1).errors))

    def test_always_gates_run_in_every_sprint(self) -> None:
        p = self.p
        c = self.scoped("lib-a app-b tool-c")                                # every component has gates
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- test: `echo project-gate`",
                                             "- test: `echo project-gate`\n- guard (always): `echo whole-repo`"))
        p.write("apps/app-b/main.go", "x\n")
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertEqual([(g["component"], g["name"]) for g in plan],
                         [(None, "guard"), ("app-b", "test"), ("tool-c", "test")])   # not the plain project gate
        self.assertIn("project.md gates marked (always) run too: guard", notes)
        p.write("README.md", "# changed\n")                                 # a shared file: every project gate, once
        names = [g["name"] for g in gates.gate_plan(c, 1)[0] if g["component"] is None]
        self.assertEqual(names, ["test", "guard"])

    def test_component_without_gates_falls_back(self) -> None:
        p = self.p
        c = self.scoped("app-b")
        p.write("tools/tool-c/run.sh", "x\n")
        plan, notes, uncovered = gates.gate_plan(c, 1)
        self.assertEqual(([g["component"] for g in plan], uncovered), ([None], []))
        self.assertTrue(any("no gates of their own: tool-c" in n for n in notes))
        # a gate whose command changed after the run needs a new run
        p.run("gates", "x", "1")
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("echo project-gate", "echo other"))
        self.assertIn("ran `echo project-gate` but is now `echo other`", "\n".join(gates.check_gates_evidence(c, 1).errors))
        # with no project.md gates, nothing covers tool-c: say so
        pm.write_text(pm.read_text().replace("- test: `echo other`\n", ""))
        plan, notes, uncovered = gates.gate_plan(c, 1)
        self.assertEqual((plan, uncovered), ([], ["tool-c"]))
        self.assertTrue(any("no gate covers tool-c" in w for w in gates.check_gates_evidence(c, 1).warnings))

    def test_unknown_scope_runs_every_gate(self) -> None:
        p = self.p
        c = self.scoped("lib-a app-b")
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- test: `echo project-gate`\n", ""))
        c.state["sprints"] = {}                                              # no git base
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertEqual([g["component"] for g in plan], ["app-b", "lib-a"])
        self.assertIn("no git base", notes[0])
        self.assertIn("no gate covers tool-c", "\n".join(gates.check_gates_evidence(c, 1).warnings))
        self.assertIn("no gate run recorded", "\n".join(gates.check_gates_evidence(c, 1).errors))
        c = workspace.Workspace(p.tmp / "specmaker").change("x")               # a delta that does not merge
        p.write("specmaker/changes/x/system.md", "## MODIFIED Components\n\n### Component: nope\n- Kind: tool\n"
                "- Path: tools/nope\n")
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertEqual([g["component"] for g in plan], ["app-b", "lib-a"])
        self.assertIn("does not merge", notes[0])

    # ---- phase 3: contracts

    def contract_repo(self, lld_lines: str = "") -> object:
        """lib-a exposes api (used by its dependent app-b); app-b exposes http, used by tool-c."""
        c = self.scoped("lib-a app-b tool-c")
        p = self.p
        p.write("libs/lib-a/api/types.go", "x\n")
        p.write("apps/app-b/openapi.yaml", "x\n")
        sm = p.tmp / "specmaker/system.md"
        sm.write_text(sm.read_text()
                      .replace("- Path: libs/lib-a\n", "- Path: libs/lib-a\n- Contracts:\n  - api: `libs/lib-a/api`\n")
                      .replace("- Path: apps/app-b\n", "- Path: apps/app-b\n- Contracts:\n  - http: `apps/app-b/openapi.yaml`\n")
                      .replace("- Supports: app-b\n", "- Supports: app-b\n- Uses: app-b/http\n"))
        p.write("specmaker/changes/x/lld.md", "# LLD\n\n## 4. Interfaces and Contracts\n\n"
                "- auth/login: prose about an endpoint, not a declaration\n" + lld_lines)
        p.sh("git add -A && git commit -qm contracts")
        st = p.state("x")
        st["sprints"]["1"]["base_sha"] = p.sh("git rev-parse HEAD").strip()
        (p.change("x") / "change.json").write_text(json.dumps(st))
        return workspace.Workspace(p.tmp / "specmaker").change("x")

    def test_contract_map_rules(self) -> None:
        self.contract_repo()
        p = self.p
        out = p.run("system").stdout
        self.assertIn("contract api: libs/lib-a/api (used by app-b)", out)
        self.assertIn("contract http: apps/app-b/openapi.yaml (used by tool-c)", out)
        js = json.loads(p.run("system", "--json").stdout)["components"]
        self.assertEqual(js["tool-c"]["uses"], ["app-b/http"])
        self.assertIn("PASS", p.run("system", "--lint").stdout)
        text = (p.tmp / "specmaker/system.md").read_text()
        for old, new, msg in (
                ("  - api: `libs/lib-a/api`", "  - api: `apps/app-b/api`", "must lie inside the component"),
                ("- Uses: app-b/http", "- Uses: app-b/grpc", "'app-b' has no contract named 'grpc'"),
                ("- Uses: app-b/http", "- Uses: app-b", "must name a contract as <component>/<contract>"),
                ("  - api: `libs/lib-a/api`", "  - api: `libs/lib-a/gone`", "contract 'api' (libs/lib-a/gone) does not exist"),
                ("- Contracts:\n  - api: `libs/lib-a/api`", "- Contracts: libs/lib-a/api", "list contracts as nested bullets")):
            self.assertIn(msg, self.lint(text.replace(old, new), ok=False), msg)
        # a contract library (a .proto set, say) owns no capability; its dependents are its users
        lib = text.replace("- Capabilities: area-x/core\n", "- Capabilities: none\n", 1)
        self.assertNotIn("must own at least one capability", self.lint(lib, ok=True))
        self.assertIn("contract api: libs/lib-a/api (used by app-b)", p.run("system").stdout)
        bare = lib.replace("- Contracts:\n  - api: `libs/lib-a/api`\n", "", 1)
        self.assertIn("or, as a library of shared definitions, list them under Contracts", self.lint(bare, ok=False))
        app = text.replace("- Capabilities: area-x/api\n", "- Capabilities: none\n", 1)
        self.assertIn("application 'app-b' must own at least one capability", self.lint(app, ok=False))

    def test_contract_declarations(self) -> None:
        p = self.p
        c = self.contract_repo("- lib-a/api: compatible\n- app-b/http: breaking\n- app-b/nope: compatible\n")
        errs = "\n".join(system_check.check_system(c).errors)
        self.assertIn("breaking contract 'app-b/http' needs its ADR", errs)
        self.assertIn("declares contract 'app-b/nope', which is in no component's Contracts", errs)
        self.assertNotIn("auth/login", errs)
        lld = p.change("x") / "lld.md"
        lld.write_text(lld.read_text().replace("- app-b/http: breaking\n- app-b/nope: compatible\n",
                                               "- app-b/http: breaking (ADR 0002)\n"))
        self.assertIn("names ADR 0002, which is not in this change's adrs/", "\n".join(system_check.check_system(c).errors))
        p.write("specmaker/changes/x/adrs/0002-new-http.md", ADR)
        self.assertEqual([e for e in system_check.check_system(c).errors if "contract" in e], [])
        # a delta that moves a contract must declare it
        p.write("specmaker/changes/x/system.md", "## MODIFIED Components\n\n### Component: lib-a\n- Kind: library\n"
                "- Path: libs/lib-a\n- Capabilities: area-x/core\n- Contracts:\n  - api: `libs/lib-a/api/v2`\n")
        lld.write_text(lld.read_text().replace("- lib-a/api: compatible\n", ""))
        self.assertIn("the system delta moves or removes contract 'lib-a/api'", "\n".join(system_check.check_system(c).errors))

    def test_breaking_contract_users_need_tasks(self) -> None:
        p = self.p
        c = self.contract_repo("- app-b/http: breaking (ADR 0001)\n")
        p.write("specmaker/changes/x/adrs/0001-http-v2.md", ADR)
        p.write("specmaker/changes/x/backlog.md", BACKLOG.replace("tests/test_session.py", "apps/app-b/openapi.yaml")
                .replace("src/session.py", "apps/app-b/main.go"))
        errs = "\n".join(backlog.check_backlog(c)[0].errors)
        self.assertIn("'tool-c' uses 'app-b/http', which this change breaks, but no task changes 'tool-c'", errs)
        p.write("specmaker/changes/x/backlog.md", BACKLOG.replace("tests/test_session.py", "apps/app-b/openapi.yaml")
                .replace("src/session.py", "tools/tool-c/run.sh"))
        self.assertNotIn("which this change breaks", "\n".join(backlog.check_backlog(c)[0].errors))
        self.assertIn("app-b/http (breaking, ADR 0001): used by tool-c", p.run("impact", "x").stdout)

    def test_changed_contract_must_be_declared(self) -> None:
        p = self.p
        c = self.contract_repo()
        p.write("apps/app-b/openapi.yaml", "changed\n")
        p.write("specmaker/changes/x/backlog.md", BACKLOG.replace("tests/test_session.py", "apps/app-b/openapi.yaml"))
        b = backlog.check_backlog(c)[1]
        errs = "\n".join(phases.check_boundary(c, 1, b).errors)
        self.assertIn("contract 'app-b/http' changed, but lld.md does not declare it", errs)
        self.assertEqual([g["component"] for g in gates.gate_plan(c, 1)[0]], ["app-b", "tool-c"])  # its user joins
        self.assertIn("S1 changes contract 'app-b/http', which lld.md does not declare",   # caught at scrum
                      "\n".join(backlog.check_backlog(c)[0].errors))
        lld = p.change("x") / "lld.md"
        lld.write_text(lld.read_text() + "- **app-b/http**: compatible\n")                  # bold is fine
        self.assertNotIn("does not declare", "\n".join(phases.check_boundary(c, 1, b).errors))
        self.assertNotIn("does not declare", "\n".join(backlog.check_backlog(c)[0].errors))

    def test_new_contract_needs_no_declaration(self) -> None:
        p = self.p
        c = self.contract_repo()
        p.write("specmaker/changes/x/system.md", "## ADDED Components\n\n### Component: app-c\n"
                "- Kind: application\n- Path: apps/app-c\n- Capabilities: area-x/core2\n- Contracts:\n"
                "  - http: `apps/app-c/openapi.yaml`\n")
        p.write("apps/app-c/openapi.yaml", "x\n")
        p.write("specmaker/changes/x/backlog.md", BACKLOG.replace("tests/test_session.py", "apps/app-c/openapi.yaml"))
        b = backlog.check_backlog(c)[1]
        self.assertNotIn("does not declare", "\n".join(phases.check_boundary(c, 1, b).errors))
        self.assertNotIn("does not declare", "\n".join(backlog.check_backlog(c)[0].errors))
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
        p.write("specmaker/changes/x/system.md", "## ADDED Components\n\n### Component: tool-d\n- Kind: tool\n"
                "- Path: tools/tool-d\n- Supports: app-b\n- Gates:\n  - test: `true`\n")
        p.write("apps/app-b/main.go", "x\n")
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertEqual([g["component"] for g in plan], [None, "app-b"])  # tool-c has no gates
        self.assertTrue(any("skipped (path invalid or not a folder yet): tool-d" in n for n in notes))
        p.run("gates", "x", "1")
        # a hand-edited living map path outside the project is never used as a working folder
        sm = p.tmp / "specmaker/system.md"
        sm.write_text(sm.read_text().replace("- Path: apps/app-b", "- Path: /tmp/app-b"))
        p.write("libs/lib-a/a.go", "x\n")                                   # app-b in scope as lib-a's dependent
        plan, notes, _ = gates.gate_plan(c, 1)
        self.assertNotIn("app-b", [g["component"] for g in plan])
        self.assertTrue(any("app-b" in n and "skipped" in n for n in notes))


if __name__ == "__main__":
    unittest.main()

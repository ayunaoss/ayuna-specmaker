"""A repository that holds only the design (design 4.7): nothing of it is built here, and every component names who builds it.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from planning import milestone, plan, roadmap, row
from repositories import (
    SIGNED,
    build,
    design_change,
    designed,
    finish,
    linked,
    name_repositories,
    page,
    report,
    sample,
    sprint,
    story,
    take,
)
from support import FULL, LITE, NO_TOPICS, Project, commit, ready, record, reviews, start, unsigned
from test_rework import backlog

BETTER = page("lib-a", "The system SHALL work well.", "modified")
NOT_BUILT = "the design 'first-design' isn't built in libs"


def first(p: Project) -> None:
    """The first design, in a repository that `init` set up and nobody changed: no gates, no code."""
    p.run("init", "--tools", "claude")
    unsigned(p)
    name_repositories(p)
    p.sh("git branch -M main && git checkout -qb feat")
    design_change(p, "first-design", sample(), contract=SIGNED)


class Base(unittest.TestCase):
    def project(self, make, design: Project | None = None) -> Project:
        p = ready(make) if design is None else Project()
        self.addCleanup(p.cleanup)
        if design:
            make(p, design)
        return p

    def waits(self, p: Project, name: str) -> str:
        return p.run("design", "--map").stdout.split(f"{name}  (")[1].split("capabilities")[0]


class DesignOnly(Base):
    def test_a_design_is_written_changed_and_audited_without_any_code(self) -> None:
        p = self.project(first)
        design_change(p, "better-a", BETTER)
        self.assertIn("signed r2, built not yet", self.waits(p, "lib-a"))
        for args in (("design", "--lint"), ("next",), ("audit", "--allow-unsigned"), ("audit", "--allow-unsigned", "--base", "main~2"), ("doctor",)):
            p.run(*args)
        self.assertEqual([f for f in p.sh("git ls-files").split() if f.startswith(("src/", "tests/"))], [])

    def test_designs_follow_each_other_before_anything_is_built(self) -> None:
        """The roadmap has to name the design that waits to be built, and that doesn't hold up the next design."""
        p = self.project(first)
        p.run("new", "better-a", "--track", "lite", "--kind", "design")
        plan(p, roadmap(milestone("m1", row("better-a"))))
        design_change(p, "better-a", BETTER)
        better = page("lib-b", "The system SHALL work well.", "modified")
        p.run("new", "better-b", "--track", "lite", "--kind", "design")
        plan(p, roadmap(milestone("m1", row("better-a"), row("better-b"))))
        record(p, "better-b", {7: "None: nothing has to be moved.\n", 8: NO_TOPICS + better}, base=LITE)
        self.assertIn("roadmap.md: 'lib-b' needs 'lib-a', and 'better-a' changes that: name 'better-a' under `Needs` of 'better-b'",
                      p.run("check", "better-b", "design", ok=False).stdout)
        plan(p, roadmap(milestone("m1", row("better-a"), row("better-b", needs="better-a"))))
        design_change(p, "better-b", better)
        self.assertRegex(p.run("roadmap").stdout, r"better-b\s+designed")

    def test_nobody_is_asked_about_rework_of_what_isnt_built(self) -> None:
        p = self.project(first)
        p.run("new", "better-a", "--track", "lite", "--kind", "design")
        record(p, "better-a", {7: "None: nothing has to be moved.\n", 8: NO_TOPICS + BETTER}, base=LITE)
        self.assertNotIn("table of components", p.run("check", "better-a", "design").stdout)
        self.assertNotIn("| Component | Implementation |", p.record("better-a").read_text())

    def test_the_person_who_signs_sees_what_follows(self) -> None:
        p = self.project(first)
        design_change(p, "better-a", BETTER, archive=False)
        asked = (p.change("better-a") / "approvals/001-design.json").read_text()
        self.assertIn('"unbuilt": true', asked)
        self.assertNotIn("has rework for it", p.run("design", "--map").stdout)

    def test_the_map_speaks_of_building_and_not_of_rework(self) -> None:
        p = self.project(first)
        design_change(p, "better-a", BETTER)
        for name in ("lib-a", "lib-b"):
            self.assertIn(NOT_BUILT, self.waits(p, name))
        self.assertNotIn("rework", p.run("design", "--map").stdout)
        self.assertNotIn("Rework", "".join(f.read_text() for f in (p.tmp / "docs/design").glob("*/index.md")))

    def test_doctor_asks_for_no_gates(self) -> None:
        out = self.project(first).run("doctor").stdout
        self.assertIn("none needed here: every component is built in another project", out)
        self.assertNotIn("placeholder test command", out)
        self.assertNotIn("security gate", out)

    def test_a_repository_with_code_still_needs_gates(self) -> None:
        def here(p: Project) -> None:
            start(p)
            design_change(p, "first-design", sample(here=True), contract=SIGNED)
        self.assertNotIn("none needed here", self.project(here).run("doctor").stdout)


class Later(Base):
    """What the design repository didn't ask about isn't lost where the code is."""

    def test_code_that_was_built_and_not_reported_has_rework(self) -> None:
        d = self.project(designed)
        lib = self.project(lambda p, design: linked(p, "lib-repo", design), d)
        build(lib, "build-libs", "libs")
        design_change(d, "better-a", BETTER)            # the design repository knows nothing of that code
        take(lib, d)
        self.assertIn("rework from 'better-a' is open in libs", self.waits(lib, "lib-b"))
        self.assertIn("the design 'better-a' isn't built in libs", self.waits(lib, "lib-a"))
        out = report(d, lib, ok=False)
        self.assertIn("work left there from better-a", out)

    def test_who_builds_it_first_builds_the_latest_design(self) -> None:
        d = self.project(designed)
        design_change(d, "better-a", BETTER)
        lib = self.project(lambda p, design: linked(p, "lib-repo", design), d)
        build(lib, "build-libs", "libs")
        self.assertIn("first-design, better-a", next(lib.tmp.glob("specmaker/archive/*-build-libs/build.md")).read_text())
        report(d, lib)
        for p in (lib, d):
            self.assertIn("built r1, complete", self.waits(p, "lib-b"))
            self.assertIn("built r2, complete", self.waits(p, "lib-a"))

    def test_once_it_is_built_the_table_asks_again(self) -> None:
        d = self.project(designed)
        lib = self.project(lambda p, design: linked(p, "lib-repo", design), d)
        build(lib, "build-libs", "libs")
        report(d, lib)
        d.run("new", "better-a", "--track", "lite", "--kind", "design")
        record(d, "better-a", {2: "LA-01 changes.\n\n| Component | Implementation | Because | Outcome | What, or why not |\n|---|---|---|---|---|\n\n### Must keep working\nNone.\n",
                               7: "None: nothing has to be moved.\n", 8: NO_TOPICS + BETTER}, base=LITE)
        out = d.run("check", "better-a", "design", ok=False).stdout
        self.assertIn("lacks 2 row(s)", out)            # lib-a and lib-b; app-b isn't built
        self.assertNotIn("| app-b |", out)

    def test_a_change_with_code_passes_its_rework_to_the_first_build(self) -> None:
        """One repository: lib-c is built, a later change alters it, and app-b, which needs it, isn't built yet."""
        p = self.project(lambda p: designed(p, here=True))
        build(p, "build-c", "py", "js")
        p.outcomes = {"lib_c": "rework"}
        p.run("new", "better-c", "--track", "lite")
        files = "".join(f"- `{x}`\n" for x in ("src/py/c.py", "src/js/c.js", "tests/test_work.py"))
        record(p, "better-c", {2: "LC-01 changes, in `src/py/`, `src/js/` and `tests/`.\n\n### Must keep working\nNone: no test covers what was there.\n",
                               7: FULL[7].split("### File boundary")[0] + f"### File boundary\n{files}",
                               8: NO_TOPICS + page("lib-c", "The system SHALL work well.", "modified")}, base=LITE)
        self.assertNotIn("| app-b |", p.record("better-c").read_text())
        p.run("phase", "better-c", "accredit")
        reviews(p, "better-c")
        p.run("phase", "better-c", "scrum")
        p.write("specmaker/changes/better-c/backlog.md", backlog(story(1, "py"), story(2, "js"), sprints=("S1, S2",)))
        commit(p)
        p.run("phase", "better-c", "sprint", "--agreed", "yes")
        commit(p)
        sprint(p, "better-c", "py", "js")
        finish(p, "better-c")
        self.assertNotIn("rework", self.waits(p, "app-b"))
        build(p, "build-rest", "libs", "app")
        self.assertIn("better-c", next(p.tmp.glob("specmaker/archive/*-build-rest/build.md")).read_text())
        self.assertIn("complete", self.waits(p, "app-b"))
        self.assertNotIn("not complete", p.run("design", "--map").stdout)


if __name__ == "__main__":
    unittest.main()

"""Rework: what a changed design means for components that are built, and when a component may be built (design 4.7).

The project has a chain: app-b uses a contract of lib-b, and lib-b depends on lib-a. lib-c stands alone.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    CHANGES,
    FULL,
    LITE,
    NAMED_LINES,
    RETRO,
    Project,
    approved,
    built,
    commit,
    design,
    docs_to_retro,
    ready,
    record,
    relist,
    requirement,
    reviews,
    sign,
    start,
    without_shared,
    write_area,
    write_sections,
)

CID = "session-expiry"
IMPACT = "Of LA-01, LB-01, AB-01 and LC-01 those that section 8 names change, in `libs/`, `apps/app-b/` and `tests/`.\n\n### Must keep working\nNone: no test covers what was there.\n"
HEAD = "\n| Component | Implementation | Because | Outcome | What, or why not |\n|---|---|---|---|---|\n"
TOPICS = CHANGES.split("## Page")[0]
FILES = {"lib-a": "libs/lib-a/a.py", "lib-b": "libs/lib-b/b.py", "app-b": "apps/app-b/app.py", "lib-c": "libs/lib-c/c.py"}
IDS = {"lib-a": "LA", "lib-b": "LB", "app-b": "AB", "lib-c": "LC"}
FIELDS = {"lib-a": "- Kind: library\n- Path: libs/lib-a\n- Depends on: none\n",
          "lib-b": "- Kind: library\n- Path: libs/lib-b\n- Depends on: lib-a\n- Contracts:\n  - calls: `libs/lib-b/calls.json`\n",
          "app-b": "- Kind: application\n- Path: apps/app-b\n- Uses: lib-b/calls\n",
          "lib-c": "- Kind: library\n- Path: libs/lib-c\n- Depends on: none\n"}


def chain(p: Project) -> None:
    start(p)
    for name, f in FILES.items():
        p.write(f, "x = 0\n")
        write_area(p, "work", IDS[name], of=name, fields=FIELDS[name])
    p.write("libs/lib-b/calls.json", "{}\n")
    pm = p.tmp / "specmaker/project.md"
    pm.write_text(without_shared(pm.read_text()).rstrip() + "\n\n## Shared Paths\n\n- `tests/**`\n- `.gitignore`\n- `mkdocs.yml`\n- `zensical.toml`\n")
    commit(p, "the components")
    p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")


def changed(name: str, title: str = "Works better", extra: str = "") -> str:
    """Section 8 with one changed requirement of a component."""
    rid = f"{IDS[name]}-01"
    return (f"{TOPICS}## Page: {name}/work.md\n\n{extra}## Requirements\n\n### Requirement: [{rid}] {title}\nChange: modified\n\n"
            f"The system SHALL work well.\n\n#### Scenario: [{rid}.1] It works\n- **WHEN** called\n- **THEN** it works well\n")


def sections(*names: str, **more) -> dict[int, str]:
    files = " and ".join(f"`{x}`" for x in (*(FILES[n] for n in names), "tests/test_work.py"))
    return {2: IMPACT, 7: FULL[7].split("### File boundary")[0] + f"### File boundary\n{files}\n", 8: more.get("text") or changed(names[0])}


def story(n: int, name: str, design: str = "Build", depends: str = "none", covers: str = "", done: bool = False) -> str:
    said = f"- **Covers**: {covers}\n" if covers else "- **Type**: enabler\n"
    x = "x" if done else " "
    return (f"#### S{n} - Story {n}\n{said}- **Design**: {design}\n- **Size**: S\n- **Priority**: Must\n- **Depends**: {depends}\n"
            f"- [{x}] T{n}.1 Build it - files: {FILES[name]}, tests/test_work.py - needs: none\n\n")


def backlog(*stories: str, sprints: tuple[str, ...] = ("S1",)) -> str:
    rows = "".join(f"| {n} | It works | {ids} | 2 |\n" for n, ids in enumerate(sprints, 1))
    return (f"# Backlog: x\n\n> **TL;DR** x\n\n## E1 - It works\n\n### F1 - It works\n\n{''.join(stories)}"
            f"## Sprint Plan\n\n| Sprint | Goal | Stories | Points |\n|---|---|---|---|\n{rows}")


def library(p: Project, **outcomes: str) -> None:
    """The change of lib-a, signed, in phase sprint. It builds lib-a alone."""
    p.outcomes = outcomes
    approved(p, sections("lib-a"), backlog(story(1, "lib-a", "Build, D1", covers="LA-01.1")))


def small(p: Project, name: str, cid: str = "other", outcomes: dict | None = None) -> None:
    """A lite change of another component, agreed, in phase sprint."""
    p.outcomes = outcomes or {}
    if not p.change(cid).is_dir():
        p.run("new", cid, "--track", "lite")
    record(p, cid, sections(name), base=LITE)
    p.run("phase", cid, "accredit")
    reviews(p, cid)
    p.run("phase", cid, "scrum")
    p.write(f"specmaker/changes/{cid}/backlog.md", backlog(story(1, name, covers=f"{IDS[name]}-01.1")))
    commit(p)
    p.run("phase", cid, "sprint", "--agreed", "yes")
    commit(p)


def finish(p: Project, cid: str, *names: str) -> None:
    """Build and sign sprint 1, which is active, and archive the change."""
    f = p.change(cid) / "backlog.md"
    code = {FILES[n]: f"x = '{cid}'  # {IDS[n]}-01.1\n" for n in names}
    built(p, cid=cid, backlog=f.read_text().replace("- [ ]", "- [x]"), code={**code, "tests/test_work.py": f"# {' '.join(x + '-01.1' for x in IDS.values())}\n"})
    sign(p, "sprint", "1", cid=cid)
    p.run("phase", cid, "retro")
    p.write(f"specmaker/changes/{cid}/retro.md", RETRO)
    commit(p)
    p.run("archive", cid)
    commit(p, "archived")


class Case(unittest.TestCase):
    def setUp(self) -> None:
        self.p = ready(chain)
        self.addCleanup(self.p.cleanup)

    def out(self, *args: str, ok: bool | None = False) -> str:
        r = self.p.run(*args, ok=ok)
        return r.stdout + r.stderr

    def standing(self, name: str) -> tuple[int, bool]:
        x = json.loads(self.p.run("design", "--map", "--json").stdout)["components"][name]
        return x["revision"], x["complete"]


class Ready(Case):
    def test_a_component_waits_for_what_it_needs(self) -> None:
        """L2 and L3: through the whole chain, also when the component between is complete."""
        p = self.p
        self.assertEqual([self.standing(x) for x in FILES], [(1, True)] * 4)
        p.run("new", CID)
        library(p, lib_a="rework")
        self.assertEqual((self.standing("lib-a"), self.standing("lib-b")), ((2, False), (1, True)))
        small(p, "app-b")
        said = self.out("sprint-start", "other", "1")
        self.assertIn(f"'app-b' needs 'lib-a' (through lib-b), and '{CID}' changes its design, and isn't finished", said)
        self.assertIn("Before sprint 1 can start: 'app-b' needs 'lib-a'", self.out("next", "other", ok=True))
        self.assertIn("component lib-a: signed r2, built r1, not complete", self.out("next", ok=True))
        p.run("sprint-start", CID, "1")                      # lib-a itself waits for nothing
        finish(p, CID, "lib-a")
        self.assertEqual(self.standing("lib-a"), (2, True))
        p.run("sprint-start", "other", "1")
        finish(p, "other", "app-b")
        self.assertEqual(self.standing("app-b"), (2, True))

    def test_what_stands_alone_waits_for_nothing(self) -> None:
        p = self.p
        p.run("new", CID)
        library(p, lib_a="rework")
        small(p, "lib-c")
        p.run("sprint-start", "other", "1")
        finish(p, "other", "lib-c")

    def test_rework_that_is_signed_during_a_build_stops_it(self) -> None:
        """L4: the next question and the next sprint refuse, and then the archive."""
        p = self.p
        small(p, "app-b")
        p.run("sprint-start", "other", "1")
        commit(p)
        p.run("new", CID)
        library(p, lib_a="rework")
        built(p, cid="other", backlog=(p.change("other") / "backlog.md").read_text().replace("- [ ]", "- [x]"),
              code={FILES["app-b"]: "x = 1  # AB-01.1\n", "tests/test_work.py": "# AB-01.1\n"})
        self.assertIn("'app-b' needs 'lib-a' (through lib-b)", self.out("ask", "other", "sprint", "1"))
        self.assertIn("Before sprint 1 can be signed", self.out("next", "other", ok=True))

    def test_open_rework_keeps_a_component_incomplete(self) -> None:
        """A finished change can leave rework to a later one. Nothing that needs the component is built before that."""
        p = self.p
        p.run("new", CID)
        library(p, lib_a="rework", lib_b="rework")
        p.run("sprint-start", CID, "1")
        f = p.change(CID) / "backlog.md"
        built(p, backlog=f.read_text().replace("- [ ]", "- [x]"), code={FILES["lib-a"]: "x = 1  # LA-01.1\n", "tests/test_work.py": "# LA-01.1\n"})
        sign(p, "sprint", "1")
        p.run("phase", CID, "retro")
        p.write(f"specmaker/changes/{CID}/retro.md", RETRO)
        commit(p)
        self.assertIn("rework stays open: lib-b (libs/lib-b)", self.out("archive", CID, ok=True))
        commit(p)
        self.assertEqual((self.standing("lib-a"), self.standing("lib-b")), ((2, True), (1, False)))
        small(p, "app-b")
        self.assertIn(f"rework from '{CID}' is open", self.out("sprint-start", "other", "1"))
        small(p, "lib-b", "follow", {"lib_b": "rework"})
        self.assertIn(f"open rework from {CID}", p.record("follow").read_text())
        p.run("sprint-start", "follow", "1")
        finish(p, "follow", "lib-b")
        self.assertEqual(self.standing("lib-b"), (2, True))
        p.run("sprint-start", "other", "1")


class Table(Case):
    def checked(self, rows: str, ok: bool = False) -> str:
        """The check of a design of lib-a with this table."""
        body = {**LITE, **sections("lib-a"), 2: IMPACT + HEAD + rows}
        write_sections(self.p.record(CID), body)
        if ok:
            record(self.p, sections={n: body[n] for n in (2, 7, 8)})
        return self.out("check", CID, "record", ok=ok)

    def test_what_a_row_must_say(self) -> None:
        """L6 and L7: dependents are listed before the signature, and each row has an outcome and its evidence."""
        p = self.p
        p.run("new", CID, "--track", "lite")
        a, b = "| lib-a | libs/lib-a | section 8 changes its design | rework | S1 |\n", "| lib-b | libs/lib-b | depends on lib-a | not affected | code:libs/lib-b/b.py:1 never calls it |\n"
        said = self.checked("")
        self.assertIn("| lib-a | libs/lib-a | section 8 changes its design | | |", said)
        self.assertIn("| lib-b | libs/lib-b | depends on lib-a | | |", said)
        self.assertNotIn("lib-c", said)
        self.assertNotIn("| app-b |", said)            # lib-b isn't reworked, so what it offers stays
        self.checked(a + b, ok=True)
        for bad, why in ((b.replace("not affected", " "), "doesn't say: Outcome"), (b.replace("not affected", "maybe"), "has the outcome 'maybe'"),
                         (b.replace("code:libs/lib-b/b.py:1 never calls it", "it never calls it"), "says 'not affected' without evidence"),
                         (b.replace("b.py:1", "gone.py:1"), "libs/lib-b/gone.py:1: no file is there"), (b.replace("b.py:1", "b.py"), "libs/lib-b/b.py: names no line"), (b + b, "is there twice"),
                         (b + b.replace("lib-b |", "lib-q |", 1), "'lib-q' is no component"), (b.replace("| libs/lib-b |", "| elsewhere |"), "is the Path of the component")):
            self.assertIn(why, self.checked(a + bad), bad)

    def test_reworked_components_that_change_add_their_dependents(self) -> None:
        p = self.p
        p.run("new", CID, "--track", "lite")
        both = changed("lib-a") + "\n" + changed("lib-b").removeprefix(TOPICS)
        record(p, sections={**sections("lib-a", "lib-b", text=both), 2: IMPACT + HEAD})
        self.assertIn("| app-b | apps/app-b | uses `lib-b/calls` | | |", self.out("check", CID, "record"))

    def test_a_block_applies_to_the_components_it_names(self) -> None:
        p = self.p
        p.run("new", CID, "--track", "lite")
        block = ("\n## Page: index.md\n\n## Cross-cutting\n\n### Time\nChange: added\n\nAll times are UTC.\n\nApplies to: {}\n")
        for names, listed in (("lib-c", ["lib-a", "lib-b", "lib-c"]), ("all", ["app-b", "lib-a", "lib-b", "lib-c"])):
            record(p, sections={**sections("lib-a", text=changed("lib-a") + block.format(names)), 2: IMPACT + HEAD})
            self.assertEqual(re.findall(r"(?m)^ +\| ([a-z-]+) \| (?:libs|apps)/", self.out("check", CID, "record")), listed)
        record(p, sections=sections("lib-a", text=changed("lib-a") + block.format("lib-q")))
        self.assertIn("'Time' applies to 'lib-q', which is no component", self.out("check", CID, "record"))

    def test_a_person_sees_the_whole_table(self) -> None:
        p = self.p
        p.run("new", CID)
        p.outcomes = {"lib_a": "rework", "lib_b": "rework"}
        design(p, sections("lib-a"))
        self.assertIn("## Rework table for section 2", self.out("impact", CID, "--reqs", "LA-01", ok=True))
        p.run("phase", CID, "accredit")
        reviews(p)
        p.run("phase", CID, "scrum")
        p.write(f"specmaker/changes/{CID}/backlog.md", backlog(story(1, "lib-a", "Build, D1", covers="LA-01.1")))
        commit(p)
        said = self.out("ask", CID, "design", ok=True)
        for line in ("design of lib-a: revision 2; it isn't complete until this change is archived", "rework: lib-a (libs/lib-a), section 8 changes its design",
                     "rework: lib-b (libs/lib-b), depends on lib-a: code:libs/lib-b/b.py:1 shows it - NOT in this plan: it stays open"):
            self.assertIn(line, said)

    def test_work_in_progress_has_a_row(self) -> None:
        """A change that is being built on the same component is asked too. `rework` means that it amends first."""
        p = self.p
        p.run("new", CID)
        library(p, lib_a="rework")
        docs_to_retro(p, "words", f"{TOPICS}## Page: lib-a/work.md\n\n## Interfaces\n\n### Call\nChange: added\n\nA call takes a name.\n\n## Requirements\n\n" + requirement("LA-02"), {2: IMPACT})
        self.assertIn(f"| lib-a | change {CID} | it is being built, and works on lib-a | rework |", p.record("words").read_text())
        said = self.out("sprint-start", CID, "1")
        self.assertIn("'words' changed a design that this change relies on, and its signed table says that this change has to follow", said)
        self.assertIn("Before sprint 1 can start: 'words' changed a design", self.out("next", CID, ok=True))


class Reopened(Case):
    DESIGN = FULL[6].replace("Keep last-seen in the session cookie store", "Keep a list")

    def amended(self, design_line: str, old: str, new: str, rows: str = "", section: int = 6, second: str = "none") -> None:
        """lib-a is built in sprint 1 of 2 and signed, and then the design changes."""
        p = self.p
        p.run("new", CID)
        p.outcomes = {"lib_a": "rework"}
        last = ", ".join(["Build", *(x for x in ("D1", "lib-a/work#Call") if x not in design_line)])
        plan = backlog(story(1, "lib-a", design_line, covers="LA-01.1"), story(2, "lib-c", depends=second), story(3, "lib-c", last), sprints=("S1", "S2", "S3"))
        self.parts = {**sections("lib-a", "lib-c", text=changed("lib-a", extra="## Interfaces\n\n### Call\nChange: added\n\nA call takes a name.\n\n")), 6: self.DESIGN}
        approved(p, self.parts, plan)
        for n, name in ((1, "lib-a"), (2, "lib-c")):
            p.run("sprint-start", CID, str(n))
            plan = plan.replace(f"- [ ] T{n}.1", f"- [x] T{n}.1")
            built(p, n, backlog=plan, code={FILES[name]: f"x = {n}  # LA-01.1\n", "tests/test_work.py": f"# LA-01.1 {n}\n"})
            sign(p, "sprint", str(n))
        p.run("cr", "add", CID, "--title", "It was wrong", "--by", "Ravi")
        sign(p, "request", "CR-001", "--outcome", "amend", "--reason", "it was wrong")
        p.run("amend", CID, "--cr", "CR-001", "--to", "propose", "--reason", "it was wrong")
        self.assertIn(old, self.parts[section])
        self.parts[section] = self.parts[section].replace(old, new)
        self.again(rows)
        p.run("phase", CID, "scrum")

    def again(self, rows: str = "") -> None:
        p = self.p
        record(p, sections=self.parts)
        if rows:
            f = p.record(CID)
            f.write_text(re.sub(r"(?m)^(\| lib-a \| libs/lib-a \|.*\n)", lambda m: m[1] + rows, f.read_text(), count=1))
            p.run("impact", CID, "--confirm", "yes, still")
        if p.state()["phase"] == "propose":
            p.run("phase", CID, "accredit")
        reviews(p)
        commit(p)

    def statuses(self) -> list[str]:
        return [self.p.state()["sprints"][n]["status"] for n in ("1", "2")]

    def test_a_changed_interface_opens_the_sprint_that_built_it(self) -> None:
        """L5: a changed block, not a requirement."""
        self.amended("LA-01, lib-a/work#Call", "takes a name", "takes a name and an age", section=8)
        self.assertIn("opens again: sprint 1, because lib-a/work#Call changed", self.out("ask", CID, "design", ok=True))
        sign(self.p, "design")
        self.assertEqual(self.statuses(), ["reopened", "signed-off"])
        self.assertIn("- [ ] T1.1", (self.p.change(CID) / "backlog.md").read_text())

    def test_a_changed_decision_opens_it_and_what_depends_on_it(self) -> None:
        self.amended("D1", "one extra write per request", "two extra writes per request", second="S1")
        sign(self.p, "design")
        self.assertEqual(self.statuses(), ["reopened", "reopened"])

    def test_a_row_can_say_that_a_story_stays(self) -> None:
        self.amended("D1", "one extra write per request", "an extra write per request", "| lib-a | S1 | D1 changes | not affected | only the reason reads differently |\n")
        self.assertNotIn("opens again", self.out("ask", CID, "design", ok=True))
        sign(self.p, "design")
        self.assertEqual(self.statuses(), ["signed-off", "signed-off"])

    def test_a_change_that_no_story_names_is_refused(self) -> None:
        """L5: a changed interface can't pass with the old code."""
        self.amended("LA-01", "takes a name", "takes a name and an age", section=8)
        f = self.p.change(CID) / "backlog.md"
        f.write_text(f.read_text().replace(", lib-a/work#Call", ""))
        self.assertRegex(self.out("ask", CID, "design"), "lib-a/work.md#call .*no story names it")

    def test_a_story_that_drops_a_changed_requirement_hides_nothing(self) -> None:
        """The sprint was signed with that requirement, whatever the plan says of it now."""
        self.amended("LA-01", "it works well", "it works very well", section=8)
        f = self.p.change(CID) / "backlog.md"
        f.write_text(f.read_text().replace("**Covers**: LA-01.1", "**Type**: enabler", 1).replace("#### S3 - Story 3\n- **Type**: enabler", "#### S3 - Story 3\n- **Covers**: LA-01.1"))
        said = self.out("ask", CID, "design", ok=None)
        self.assertRegex(said, r"sprint 1, because LA-01 changed|sprint 1 was signed")
        self.assertNotIn("Traceback", said)

    def test_a_name_that_is_taken_out_hides_no_change(self) -> None:
        self.amended("D1", "one extra write per request", "two extra writes per request")
        f = self.p.change(CID) / "backlog.md"
        f.write_text(f.read_text().replace("**Design**: D1", "**Design**: Build").replace("**Design**: Build, lib-a/work#Call\n- **Size**: S\n- **Priority**: Must\n- **Depends**: none\n- [ ] T3.1", "**Design**: D1, lib-a/work#Call\n- **Size**: S\n- **Priority**: Must\n- **Depends**: none\n- [ ] T3.1"))
        self.assertIn("opens again: sprint 1, because D1 changed", self.out("ask", CID, "design", ok=True))

    def test_an_untouched_design_opens_nothing(self) -> None:
        self.amended("D1", "No data moves", "No data is moved", section=7)
        sign(self.p, "design")
        self.assertEqual(self.statuses(), ["signed-off", "signed-off"])


class Free(Case):
    def test_an_edit_of_the_landing_page_needs_no_signature(self) -> None:
        """L20: the page that people write themselves counts for no revision, and opens nothing."""
        p = self.p
        p.run("new", CID)
        library(p, lib_a="rework")
        before = [self.standing(x) for x in FILES]
        home = p.tmp / "docs/index.md"
        home.write_text(home.read_text() + "\nWelcome.\n")
        commit(p)
        self.assertEqual([self.standing(x) for x in FILES], before)
        p.run("sprint-start", CID, "1")

    def test_any_kind_can_be_needed_and_no_circle(self) -> None:
        """L10: an application depends on a deployment setup; a circle through Uses is refused."""
        p = self.p
        f = p.tmp / "docs/design/lib-c/index.md"
        f.write_text(f.read_text().replace("Kind: library", "Kind: deployment setup").replace("Kind: deployment setup", "Kind: tool").replace("- Depends on: none\n", ""))
        g = p.tmp / "docs/design/app-b/index.md"
        g.write_text(g.read_text().replace("- Uses:", "- Depends on: lib-c\n- Uses:"))
        relist(p)
        self.out("design", "--lint", ok=True)
        h = p.tmp / "docs/design/lib-a/index.md"
        h.write_text(h.read_text().replace("- Depends on: none", "- Uses: lib-b/calls"))
        relist(p)
        self.assertIn("lib-a -> lib-b -> lib-a: these components need each other through Depends on and Uses", self.out("design", "--lint"))

    def test_wording_keeps_the_number(self) -> None:
        p = self.p
        p.run("new", CID)
        library(p, lib_a="rework")
        f = p.record(CID)
        f.write_text(f.read_text().replace("SHALL work well", "SHALL work very well").replace("it works well", "it works very well"))
        reviews(p, wording=True)
        sign(p, "design", "--wording-only")
        self.assertEqual(self.standing("lib-a"), (2, False))

    def test_one_repository_needs_no_step_more(self) -> None:
        """L15: a small change of one component takes the steps and signatures that it took before."""
        p = self.p
        small(p, "lib-c")
        p.run("sprint-start", "other", "1")
        finish(p, "other", "lib-c")
        folder = next((p.tmp / "specmaker/archive").glob("*-other"))
        self.assertEqual(len(list((folder / "approvals").glob("*.json"))), 1)
        docs_to_retro(p, "words", changed("lib-c", "Works best").replace("work well", "work best"), {2: IMPACT, 7: LITE[7], 6: "None - no choice.\n\n" + NAMED_LINES})
        p.run("archive", "words")
        self.assertEqual(self.standing("lib-c")[0], 3)

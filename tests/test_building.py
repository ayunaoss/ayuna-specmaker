"""The signed design in docs/design/, and changes that only design or only build (design 3.7, 4.8).

The project is the one of test_rework.py: app-b uses a contract of lib-b, lib-b depends on lib-a, and lib-c stands alone.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from planning import milestone, planned, roadmap, row
from support import (
    FULL,
    LITE,
    NO_TOPICS,
    RETRO,
    Project,
    commit,
    design,
    docs_to_retro,
    ready,
    record,
    requirement,
    reviews,
    sign,
)
from test_rework import CID, FILES, IMPACT, Case, backlog, chain, changed, finish, library, sections, small, story

MARK = "Signed, and not built yet: [{0}](../decisions/{0}.md)"


def designed(p: Project, cid: str, text: str, archive: bool = True, track: str = "lite", **outcomes: str) -> None:
    """A change of kind `design`, signed, and finished unless told otherwise."""
    p.outcomes = outcomes
    p.run("new", cid, "--track", track, "--kind", "design")
    record(p, cid, {2: IMPACT, 7: "None: nothing has to be moved.\n", 8: text}, base=LITE)
    p.run("phase", cid, "accredit")
    reviews(p, cid)
    sign(p, "design", cid=cid)
    if archive:
        done(p, cid)


def done(p: Project, cid: str) -> None:
    p.run("phase", cid, "retro")
    p.write(f"specmaker/changes/{cid}/retro.md", RETRO)
    commit(p)
    p.run("archive", cid)
    commit(p, "archived")


def build_file(p: Project, cid: str, *names: str) -> Path:
    """Starts a `build` change, and completes its build file for these components."""
    p.run("new", cid, "--track", "lite", "--kind", "build")
    f = p.change(cid) / "build.md"
    files = "".join(f"| `{x}` | M | 1 | |\n" for x in (*(FILES[n] for n in names), "tests/test_work.py"))
    text = re.sub(r"(?s)### Test strategy.*", f"### Test strategy\n\nOne test for each scenario.\n\n### File boundary\n\n| Path | C/M/D | Phase | Note |\n|---|---|---|---|\n{files}", f.read_text())
    f.write_text(re.sub(r"(?m)^\| (lib-\w|app-\w) \|.*\n", lambda m: m[0] if m[1] in names else "", text))
    return f


def to_sprint(p: Project, cid: str, *names: str, ids: str = "") -> None:
    p.run("phase", cid, "accredit")
    reviews(p, cid)
    p.run("phase", cid, "scrum")
    covers = {"lib-a": "LA-01.1", "lib-b": "LB-01.1", "app-b": "AB-01.1", "lib-c": "LC-01.1"}
    p.write(f"specmaker/changes/{cid}/backlog.md", backlog(*(story(k + 1, n, covers=ids or covers[n]) for k, n in enumerate(names))))
    commit(p)
    p.run("phase", cid, "sprint", "--agreed", "yes")
    commit(p)


class Shown(Case):
    def page(self, name: str = "lib-a/work.md") -> str:
        return (self.p.tmp / "docs/design" / name).read_text()

    def test_a_signature_writes_the_design_and_the_archive_marks_it_built(self) -> None:
        p = self.p
        self.assertIn("Signed: r1. Built: r1.", self.page("lib-a/index.md"))
        p.run("new", CID)
        library(p, lib_a="rework")
        self.assertIn("The system SHALL work well.", self.page())
        self.assertIn(MARK.format(CID), self.page())
        self.assertIn("Signed: r2. Built: r1.", self.page("lib-a/index.md"))
        self.assertIn("| [lib-a](lib-a/index.md) | none | r2 | r1 |", self.page("index.md"))
        self.assertIn("| [lib-a](design/lib-a/index.md) | none | r2 | r1 |", (p.tmp / "docs/index.md").read_text())
        p.run("design", "--lint")
        self.assertEqual(p.sh("git status --porcelain"), "")
        p.run("sprint-start", CID, "1")
        finish(p, CID, "lib-a")
        self.assertIn(f"Last changed by [{CID}](../decisions/{CID}.md)", self.page())
        self.assertIn("Signed: r2. Built: r2.", self.page("lib-a/index.md"))
        p.run("audit", "--allow-unsigned", "--base", "main")

    def test_the_command_after_sign_names_every_file(self) -> None:
        p = self.p
        p.run("new", "words", "--track", "lite", "--kind", "docs")
        record(p, "words", {2: IMPACT, 8: changed("lib-c", "Works best")})
        p.run("phase", "words", "accredit")
        reviews(p, "words")
        p.run("ask", "words", "design")
        commit(p)
        out = p.run("sign", "words", "--approve", "--by", "Ravi").stdout
        command = re.search(r"(?m)^  (git add .*)$", out)[1]
        for x in ("docs/design/lib-c/work.md", "docs/design/lib-c/index.md", "docs/design/index.md", "docs/index.md"):
            self.assertIn(x, command)
        self.assertIn("1 design file(s) are locked", out)
        p.sh(command)
        self.assertEqual(p.sh("git status --porcelain"), "")

    def test_a_drop_puts_the_earlier_text_back(self) -> None:
        p = self.p
        before = {f: f.read_text() for f in (p.tmp / "docs/design").rglob("*.md")}
        p.run("new", CID)
        library(p, lib_a="rework")
        self.assertNotEqual(before[p.tmp / "docs/design/lib-a/work.md"], self.page())
        out = p.run("ask", CID, "drop", "--reason", "not needed").stdout
        self.assertIn("goes back to the text before this design: lib-a/work.md: LA-01", out)
        self.assertIn("was designed with it, so check: lib-b: depends on lib-a", out)
        sign(p, "drop", "--reason", "not needed")
        self.assertEqual({f: f.read_text() for f in before}, before)
        p.run("design", "--lint")
        p.run("audit", "--allow-unsigned", "--base", "main")

    def test_a_drop_is_refused_when_a_later_design_stands_on_it(self) -> None:
        p = self.p
        designed(p, "one", changed("lib-c"), archive=False)
        docs_to_retro(p, "two", changed("lib-c", "Works best").replace("work well", "work best"), {2: IMPACT})
        out = p.run("ask", "one", "drop", "--reason", "x", ok=False).stdout
        self.assertIn("a later design changed what this one signed: lib-c/work.md: 'Requirement: [LC-01] Works best'", out)

    def test_nobody_edits_what_was_replaced(self) -> None:
        p = self.p
        designed(p, "one", changed("lib-c"), archive=False)
        f = p.change("one") / "replaced.json"
        f.write_text(f.read_text().replace("SHALL work.", "SHALL rest."))
        commit(p)
        self.assertIn("replaced.json: isn't what the last signed design covers", p.run("audit", "--allow-unsigned", ok=False).stdout)

    def test_the_audit_repeats_signed_designs(self) -> None:
        p = self.p
        designed(p, "one", changed("lib-c"), archive=False)
        p.run("audit", "--allow-unsigned", "--base", "main")
        page = p.tmp / "docs/design/lib-c/work.md"
        good = page.read_text()
        for old, new, says in (("work well", "work badly", "isn't the text that 'one' signed"), ("Behaviour of work", "The ways of work", "differs from what the signed designs say")):
            with self.subTest(new):
                page.write_text(good.replace(old, new))
                commit(p)
                self.assertIn(says, p.run("audit", "--allow-unsigned", "--base", "main", ok=False).stdout)
        page.write_text(good.replace("Signed, and not built yet:", "Last changed by"))
        commit(p)
        self.assertIn("docs/design: lib-c/work.md: the lines about what is built are out of date", p.run("audit", "--allow-unsigned", "--base", "main").stdout)
        self.assertIn(MARK.format("one"), good)

    def test_an_amended_design_is_compared_with_what_was_there_first(self) -> None:
        p = self.p
        designed(p, "one", changed("lib-c"), archive=False)
        p.run("cr", "add", "one", "--title", "say best", "--by", "Ravi")
        sign(p, "request", "CR-001", "--outcome", "amend", "--reason", "yes", cid="one")
        p.run("amend", "one", "--cr", "CR-001", "--reason", "yes")
        self.assertIn("work well", self.page("lib-c/work.md"))             # the signed one is shown until the next signature
        record(p, "one", {2: IMPACT, 7: "None: nothing has to be moved.\n", 8: changed("lib-c").replace("work well", "work best")}, base=LITE)
        p.run("phase", "one", "accredit")
        reviews(p, "one")
        sign(p, "design", cid="one")
        self.assertIn("work best", self.page("lib-c/work.md"))
        self.assertEqual(self.standing("lib-c"), (3, False))
        p.run("audit", "--allow-unsigned", "--base", "main")
        sign(p, "drop", "--reason", "no", cid="one")
        self.assertIn("The system SHALL work.\n", self.page("lib-c/work.md"))


class Designs(Case):
    def test_a_design_is_built_by_a_build_change(self) -> None:
        p = self.p
        designed(p, "two-libs", changed("lib-a") + changed("lib-c").split("## Page")[1].join(["\n## Page", ""]), lib_b="not affected")
        self.assertEqual((self.standing("lib-a"), self.standing("lib-c")), ((2, False), (2, False)))
        self.assertIn("component lib-a: signed r2, built r1, not complete: the design 'two-libs' isn't built", self.out("next", ok=True))
        text = (p.tmp / "docs/design/lib-a/work.md").read_text()
        self.assertIn(MARK.format("two-libs"), text)
        f = build_file(p, "libs", "lib-a")
        self.assertIn("| lib-a | libs/lib-a | r2 | two-libs |", f.read_text())
        self.assertFalse(p.record("libs").exists())
        to_sprint(p, "libs", "lib-a")
        p.run("sprint-start", "libs", "1")
        finish(p, "libs", "lib-a")
        self.assertEqual((self.standing("lib-a"), self.standing("lib-c")), ((2, True), (2, False)))
        self.assertIn("Last changed by [two-libs]", (p.tmp / "docs/design/lib-a/work.md").read_text())
        self.assertIn(MARK.format("two-libs"), (p.tmp / "docs/design/lib-c/work.md").read_text())
        p.run("audit", "--allow-unsigned", "--base", "main")
        p.run("design", "--lint")

    def test_what_a_design_may_not_say(self) -> None:
        p = self.p
        p.outcomes = {}
        p.run("new", "one", "--track", "lite", "--kind", "design")
        self.assertNotIn("### File boundary", p.record("one").read_text())
        record(p, "one", {2: IMPACT, 7: "### File boundary\n\n| Path | C/M/D |\n|---|---|\n| `libs/lib-c/c.py` | M |\n", 8: changed("lib-c")}, base=LITE)
        self.assertIn("'### File boundary' in section 7 belongs to the `build` change", self.out("check", "one"))
        gone = NO_TOPICS + "## Page: lib-c/index.md\n\n## Component\n\n### Component: lib-c\nChange: removed\n\nReason: x\n\nMigration: none\n"
        record(p, "one", {2: IMPACT, 7: "None: nothing has to be moved.\n", 8: gone}, base=LITE)
        self.assertIn("removes the component 'lib-c', which is built: a change of kind `code` does that", self.out("check", "one"))

    def test_a_full_design_has_its_challenger_and_no_plan(self) -> None:
        p = self.p
        p.run("new", "one", "--kind", "design")
        self.assertEqual(p.state("one")["phase"], "ideate")
        record(p, "one", {**{n: FULL[n] for n in range(1, 6)}, 2: IMPACT, 6: "", 7: "", 8: ""})
        self.assertIn("challenger", p.run("check", "one", "--prepare-review").stdout)

    def test_a_build_decides_nothing(self) -> None:
        p = self.p
        self.assertIn("no finished design waits to be built", self.out("new", "libs", "--kind", "build"))
        designed(p, "one", changed("lib-c"))
        f = build_file(p, "libs", "lib-c")
        good = f.read_text()
        for old, new, says in (("| lib-c | libs/lib-c | r2 | one |", "| lib-c | libs/lib-c | r3 | one |", "It must be:\n      | lib-c | libs/lib-c | r2 | one |"),
                               ("| lib-c | libs/lib-c | r2 | one |", "| lib-a | libs/lib-a | r1 | one |", "'lib-a' has no finished design that waits to be built"),
                               ("| lib-c | libs/lib-c | r2 | one |\n", "", "names no component. These designs wait to be built:"),
                               ("## 7. Build", "## 6. Decisions\n\n### D1: Use a list\n\n## 7. Build", "a build file has no section 6, because it decides nothing")):
            with self.subTest(new):
                f.write_text(good.replace(old, new))
                self.assertIn(says, self.out("check", "libs"))
        f.write_text(good)
        self.assertIn("no other kind becomes one", self.out("set", "libs", "kind", "code"))
        to_sprint(p, "libs", "lib-c")
        self.assertEqual(json.loads(p.run("status", "libs", "--json").stdout)["kind"], "build")

    def test_a_full_build_with_a_breaking_contract_builds_its_user_too(self) -> None:
        """The table says that app-b is reworked, so it waits for the same `build` change."""
        p = self.p
        p.outcomes = {"app_b": "rework"}
        p.run("new", CID, "--kind", "design")
        p.write(f"specmaker/changes/{CID}/contracts/lib-b/calls.json", '{"v": 2}\n')
        design(p, {2: IMPACT.replace("None: no test", "None: lib-b/calls changes, and no test"), 8: changed("lib-b"),
                   7: "### Migration and rollout\nNone: both parts are released together.\n\n### Contracts\n- lib-b/calls: breaking (D1)\n"})
        p.run("phase", CID, "accredit")
        reviews(p)
        self.assertIn("design of lib-b: revision 2; it isn't complete until a `build` change builds it", p.run("ask", CID, "design").stdout)
        sign(p, "design")
        done(p, CID)
        self.assertEqual((p.tmp / "docs/design/index.md").read_text().count("rework open"), 1)
        self.assertIn("Rework: open, from [session-expiry](../decisions/session-expiry.md).", (p.tmp / "docs/design/app-b/index.md").read_text())
        p.run("new", "libs", "--kind", "build")
        self.assertEqual(p.state("libs")["phase"], "propose")
        f = p.change("libs") / "build.md"
        text = f.read_text()
        self.assertIn("| lib-b | libs/lib-b | r2 | session-expiry |\n| app-b | apps/app-b | r1 | session-expiry |", text)
        f.write_text(text.split("### Test strategy")[0] + "### Test strategy\n\nOne test for each scenario.\n\n### Phases\n\n| Phase | Delivers |\n|---|---|\n| 1 | All |\n\n"
                     "### File boundary\n\n| Path | C/M/D |\n|---|---|\n| `libs/lib-b/b.py` | M |\n| `apps/app-b/app.py` | M |\n| `tests/test_work.py` | M |\n")
        self.assertIn("Complete build.md", p.run("next", "libs").stdout)
        p.run("phase", "libs", "accredit")
        reviews(p, "libs")
        p.run("phase", "libs", "scrum")
        p.write("specmaker/changes/libs/backlog.md", backlog(story(1, "lib-b", f"{CID}/D1, lib-b/calls", covers="LB-01.1"), story(2, "app-b", depends="S1"), sprints=("S1, S2",)))
        out = p.run("ask", "libs", "design").stdout
        self.assertIn("builds lib-b r2, from session-expiry", out)
        sign(p, "design", cid="libs")
        p.run("phase", "libs", "sprint")
        commit(p)
        p.run("sprint-start", "libs", "1")
        finish(p, "libs", "lib-b", "app-b")
        self.assertEqual((self.standing("lib-b"), self.standing("app-b")), ((2, True), (1, True)))
        self.assertNotIn("rework open", (p.tmp / "docs/design/index.md").read_text())
        p.run("audit", "--allow-unsigned", "--base", "main")

    def test_a_later_design_stops_the_build(self) -> None:
        p = self.p
        designed(p, "one", changed("lib-c"))
        build_file(p, "libs", "lib-c")
        to_sprint(p, "libs", "lib-c")
        designed(p, "two", changed("lib-c", "Works best").replace("work well", "work best"), archive=False, lib_c="rework")
        self.assertIn("'two' changes the design of 'lib-c', and isn't finished", self.out("sprint-start", "libs", "1"))
        done(p, "two")
        self.assertIn("It must be:\n      | lib-c | libs/lib-c | r3 | one, two |", self.out("sprint-start", "libs", "1"))

    def test_other_changes_wait_for_the_build(self) -> None:
        p = self.p
        designed(p, "one", changed("lib-a"))
        small(p, "lib-b")
        self.assertIn("'lib-b' needs 'lib-a', and the design 'one' isn't built", self.out("sprint-start", "other", "1"))
        p.run("new", "mine", "--track", "lite")
        record(p, "mine", sections("lib-a", text=changed("lib-a", "Works best")), base=LITE)
        p.run("phase", "mine", "accredit")
        reviews(p, "mine")
        p.run("phase", "mine", "scrum")
        p.write("specmaker/changes/mine/backlog.md", backlog(story(1, "lib-a", covers="LA-01.1")))
        commit(p)
        self.assertIn("the design 'one' of 'lib-a' isn't built yet", self.out("phase", "mine", "sprint", "--agreed", "yes"))

    def test_a_new_component_is_signed_and_not_built(self) -> None:
        p = self.p
        page = ("## Page: lib-d/index.md\n\n## Component\n\n### Component: lib-d\nChange: added\n\n- Kind: library\n- Path: libs/lib-d\n- Depends on: lib-a\n\n"
                "## Page: lib-d/work.md\n\n## Overview\n\n### Purpose\nChange: added\n\nBehaviour of work, described for every part that relies on it.\n\n"
                "## Requirements\n\n" + requirement("LD-01"))
        designed(p, "more", NO_TOPICS + page)
        self.assertIn("Signed: r1. Built: not yet.", (p.tmp / "docs/design/lib-d/index.md").read_text())
        self.assertIn("| [lib-d](lib-d/index.md) | lib-a | r1 | not yet |", (p.tmp / "docs/design/index.md").read_text())
        p.run("design", "--lint")                            # its folder isn't there yet, and needn't be
        self.assertNotIn("LD-01.1", p.run("trace").stdout)
        p.run("audit", "--allow-unsigned", "--base", "main")


class Milestones(unittest.TestCase):
    def setUp(self) -> None:
        self.p = ready(chain)
        self.addCleanup(self.p.cleanup)

    def test_a_build_starts_when_the_milestone_is_designed(self) -> None:
        p = self.p
        planned(p, "the-plan", roadmap(milestone("m1-a", row("one"), row("two")), milestone("m2-b", row("three"))))
        designed(p, "one", changed("lib-c"))
        self.assertRegex(p.run("roadmap").stdout, r"one\s+designed")
        self.assertNotIn("new one", p.run("next").stdout)
        build_file(p, "libs", "lib-c")
        to_sprint(p, "libs", "lib-c")
        said = p.run("sprint-start", "libs", "1", ok=False).stdout
        self.assertIn("milestone 'm1-a' isn't designed completely: 'two' has no signed design", said)
        self.assertIn("'two' has no signed design", p.run("next", "libs").stdout)
        designed(p, "two", changed("lib-a"), archive=False)
        p.run("sprint-start", "libs", "1")
        finish(p, "libs", "lib-c")
        self.assertRegex(p.run("roadmap").stdout, r"one\s+archived")


if __name__ == "__main__":
    unittest.main()

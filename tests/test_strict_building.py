"""Nothing is built before what it needs, and nothing counts as built that isn't (design 4.7, 7).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
import repositories as r
from planning import milestone, roadmap, row
from support import BACKLOG, LITE, Project, approved, built, commit, design, ready, record, reviews, set_gates, sign, start
from test_rework import CID, FILES, TOPICS, backlog, changed, library, sections, small, story
from test_rework import Case as Chain

from ayuna_specmaker.documents import wide_pattern


class Order(Chain):
    """app-b needs lib-b, which needs lib-a."""

    def setUp(self) -> None:
        super().setUp()
        self.p.run("new", CID)
        library(self.p, lib_a="rework")                     # lib-a has a new design, and nothing has built it

    def sprint(self, *also: str, deviation: str = "") -> None:
        """A sprint of lib-c, that also changes these files."""
        p = self.p
        small(p, "lib-c")
        p.run("sprint-start", "other", "1")
        built(p, cid="other", backlog=(p.change("other") / "backlog.md").read_text().replace("- [ ]", "- [x]"), deviations=deviation,
              code={FILES["lib-c"]: "x = 1  # LC-01.1\n", "tests/test_work.py": "# LC-01.1\n", **dict.fromkeys(also, "y = 2\n")})

    def test_a_deviation_builds_no_component_that_waits(self) -> None:
        self.sprint(FILES["app-b"], deviation=f"- [x] `{FILES['app-b']}` - a small fix was needed\n")
        why = "'app-b' needs 'lib-a' (through lib-b)"
        self.assertIn(why, self.out("ask", "other", "sprint", "1"))
        self.assertIn(why, self.out("gates", "other", "1"))                 # before a verifier spends its time

    def test_a_pattern_is_no_deviation(self) -> None:
        self.sprint("libs/lib-c/hidden.py", deviation="- [x] `**` - helpers\n")
        self.assertIn("libs/lib-c/hidden.py changed but is outside the sprint's task files", self.out("ask", "other", "sprint", "1"))

    def test_the_signer_sees_each_file_beside_the_plan(self) -> None:
        self.sprint("libs/lib-c/more.py", deviation="- [x] `libs/lib-c/more.py` - helpers\n")
        self.assertIn("changed, and in no task of the plan: libs/lib-c/more.py", self.out("ask", "other", "sprint", "1", ok=True))


class Plans(Chain):
    def test_archive_asks_again(self) -> None:
        """What app-b needs gets a new design after the code of app-b was signed: what was built on the old one isn't archived."""
        p = self.p
        small(p, "app-b")
        p.run("sprint-start", "other", "1")
        built(p, cid="other", backlog=(p.change("other") / "backlog.md").read_text().replace("- [ ]", "- [x]"), code={FILES["app-b"]: "x = 1  # AB-01.1\n", "tests/test_work.py": "# AB-01.1\n"})
        sign(p, "sprint", "1", cid="other")
        p.run("phase", "other", "retro")
        commit(p)
        p.run("new", CID)
        library(p, lib_a="rework")
        self.assertIn(f"'app-b' needs 'lib-a' (through lib-b), and '{CID}' changes its design", self.out("archive", "other"))

    def test_what_others_need_comes_first(self) -> None:
        """One change reworks app-b and lib-a: the stories of lib-a are finished before one of app-b starts."""
        p = self.p
        p.run("new", CID)
        p.outcomes = {"lib_a": "rework", "lib_b": "rework", "app_b": "rework"}
        text = changed("lib-a") + "\n" + changed("app-b").removeprefix(TOPICS)
        body = sections("lib-a", "lib-b", "app-b", text=text)
        one, two = story(1, "app-b", "Build, D1", covers="AB-01.1"), story(2, "lib-a", covers="LA-01.1")
        with self.assertRaisesRegex(AssertionError, "S1 builds 'app-b', which needs 'lib-a', and S2 builds that: it must be finished first"):
            approved(p, body, backlog(one, two, sprints=("S1", "S2")))
        for good in (backlog(two, one, sprints=("S2", "S1")), backlog(one.replace("**Depends**: none", "**Depends**: S2"), two, sprints=("S1, S2",))):
            p.write(f"specmaker/changes/{CID}/backlog.md", good)
            self.assertNotIn("must be finished first", self.out("ask", CID, "design", ok=None))

    def test_a_component_that_nobody_builds_is_not_built(self) -> None:
        p = self.p
        p.run("new", CID)
        p.outcomes = {"lib_a": "rework"}
        idle = backlog(story(1, "lib-c", "Build, D1", covers="LA-01.1"))
        with self.assertRaisesRegex(AssertionError, "no story changes a file of 'lib-a', and this change would mark its design as built"):
            approved(p, sections("lib-a", "lib-c"), idle)

    def check(self, text: str) -> str:
        self.p.write(f"specmaker/changes/{CID}/backlog.md", text)
        return self.out("check", CID, "backlog", ok=None)

    def test_a_sprint_waits_for_the_features_it_needs(self) -> None:
        p = self.p
        p.run("new", CID)
        p.run("new", "other", "--track", "lite")
        p.write("docs/design/roadmap.md", roadmap(milestone("m1", row(CID), row("other", needs=CID))))
        library(p, lib_a="rework")
        small(p, "lib-c")                       # its component stands alone, and the roadmap says that the feature doesn't
        self.assertIn(f"'{CID}' isn't archived yet", self.out("sprint-start", "other", "1"))

    def agrees(self, *rows: str, name: str = "app-b", cid: str = "other") -> str:
        """What `check` says about the design of a lite change of this component, with these rows in the roadmap."""
        p = self.p
        p.write("docs/design/roadmap.md", roadmap(milestone("m1", *rows)))
        record(p, cid, sections(name), base=LITE)
        return self.out("check", cid, "design", ok=None)

    def test_the_roadmap_names_what_the_components_wait_for(self) -> None:
        p = self.p
        p.run("new", CID)
        p.run("new", "other", "--track", "lite")
        p.write("docs/design/roadmap.md", roadmap(milestone("m1", row(CID), row("other"))))
        library(p, lib_a="rework")
        why = f"'app-b' needs 'lib-a' (through lib-b), and '{CID}' changes that"
        add = f"ERROR   roadmap.md: {why}: name '{CID}' under `Needs` of 'other'"
        between = row("between", needs=CID)
        self.assertIn(add, self.agrees(row(CID), row("other"), between))
        self.assertIn(add, self.out("phase", "other", "accredit"))
        self.assertNotIn(why, self.agrees(row(CID), row("other", needs=CID), between))
        self.assertNotIn(why, self.agrees(row(CID), row("other", needs="between"), between))         # through another feature
        self.assertIn(f"{why}: add a row for 'other' with '{CID}' under `Needs`", self.agrees(row(CID), between))
        self.assertIn(f"WARN    roadmap.md: {why}. It has no row", self.agrees(row("other")))
        (p.tmp / "docs/design/roadmap.md").unlink()
        self.assertNotIn("roadmap.md", self.out("check", "other", "design", ok=None))                 # no roadmap, nothing to compare

    def test_a_need_without_a_component_is_free(self) -> None:
        p = self.p
        p.run("new", CID)
        p.run("new", "other", "--track", "lite")
        p.write("docs/design/roadmap.md", roadmap(milestone("m1", row(CID), row("other"))))
        library(p, lib_a="rework")
        for rows in ((row(CID), row("other")), (row(CID), row("other", needs=CID))):
            self.assertNotIn("roadmap.md", self.agrees(*rows, name="lib-c"))

    def test_a_story_that_wont_be_built_is_in_no_sprint(self) -> None:
        self.p.run("new", CID)
        library(self.p, lib_a="rework")
        text = (self.p.change(CID) / "backlog.md").read_text()
        self.assertIn("lists S1, which is marked Won't", self.check(text.replace("**Priority**: Must", "**Priority**: Won't", 1)))

    def test_a_size_says_what_there_is_to_review(self) -> None:
        self.p.run("new", CID)
        library(self.p, lib_a="rework")
        text = (self.p.change(CID) / "backlog.md").read_text()
        many = text.replace("files: libs/lib-a/a.py", "files: " + ", ".join(f"libs/lib-a/a{k}.py" for k in range(41)), 1)
        self.assertNotEqual(many, text)
        self.assertRegex(self.check(many), r"ERROR +backlog.md:\d+ S1: size \w+ is too small for 4\d file\(s\)")

    def test_a_pattern_names_its_folder(self) -> None:
        for p in ("**/app.py", "src/**/*.py", "*.py", "*/app.py", "src/gen/*.*", "src/gen/*.py"):
            self.assertTrue(wide_pattern(p), p)
        for p in ("src/gen/*.gen.go", "src/gen/*_pb2.py", "src/app/[id].tsx", "src/app.py"):
            self.assertEqual(wide_pattern(p), "", p)


class Parts(unittest.TestCase):
    def setUp(self) -> None:
        self.p = ready(start)
        self.addCleanup(self.p.cleanup)

    def no(self, *args: str) -> str:
        r = self.p.run(*args, ok=False)
        return r.stdout + r.stderr

    def to_plan(self, text: str = BACKLOG) -> None:
        p = self.p
        p.run("new", "session-expiry")
        design(p)
        p.run("phase", "session-expiry", "accredit")
        reviews(p)
        p.run("phase", "session-expiry", "scrum")
        p.write("specmaker/changes/session-expiry/backlog.md", text)

    def test_early_code_is_reverted_or_accepted(self) -> None:
        """Nothing is built before the design is signed."""
        p = self.p
        p.write("src/early.py", "x = 1\n")
        commit(p)
        self.to_plan()
        self.assertIn("this code was changed, and no signature covers it:\n    src/early.py", self.no("ask", "session-expiry", "design"))
        self.assertIn("early code, built before this approval: src/early.py", p.run("ask", "session-expiry", "design", "--accept", "early-code:all", "a trial").stdout)
        p.sh("git rm -q src/early.py && git commit -qm back")
        p.write("docs/handbook.md", "# How we work\n")
        p.write("requirements.txt", "x==1\n")
        commit(p)
        self.assertIn("covers it:\n    requirements.txt\n", self.no("ask", "session-expiry", "design"))      # documentation is shown, and needs no words
        p.sh("git rm -q requirements.txt && git commit -qm back")
        self.assertIn("early code, built before this approval: docs/handbook.md", p.run("ask", "session-expiry", "design").stdout)
        self.assertIn("early-code:all: there is none", self.no("ask", "session-expiry", "design", "--accept", "early-code:all", "a trial"))

    def test_a_failed_test_fails_the_gate_whatever_the_command_says(self) -> None:
        p = self.p
        xml = '<testsuite><testcase name="AUTH-01.1 AUTH-01.2"/><testcase name="login still works"><failure/></testcase></testsuite>'
        set_gates(p, f"echo '{xml}' > results.xml` -> `results.xml")
        commit(p)
        p.run("new", "session-expiry")
        approved(p)
        p.run("sprint-start", "session-expiry", "1")
        self.assertIn("1 test(s) failed: login still works", self.no("gates", "session-expiry", "1"))


class DesignOnly(unittest.TestCase):
    def test_a_design_change_has_no_code(self) -> None:
        p = Project()
        self.addCleanup(p.cleanup)
        r.designed(p)
        p.write("src/early.py", "x = 1\n")
        with self.assertRaisesRegex(AssertionError, "a design change builds nothing before it is signed: revert src/early.py"):
            r.design_change(p, "better-a", r.page("lib-a", "The system SHALL work well.", "modified"))


if __name__ == "__main__":
    unittest.main()

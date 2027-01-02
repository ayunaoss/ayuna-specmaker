"""Story sizes, sprint capacity, the appetite and the stop rule.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import csv
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from planning import milestone, roadmap, row
from support import BACKLOG, SPRINT, Project, approved, built, commit, design, ready, reviews, set_gates, sign, start

from ayuna_specmaker import sizing

CID = "session-expiry"
FLAT = BACKLOG.replace("## E1 - Idle sessions end\n\n### F1 - Expiry middleware\n\n", "").replace("- **Points**: 3", "- **Size**: M")


def to_scrum(p: Project, backlog: str = FLAT) -> None:
    start(p)
    p.run("new", CID)
    design(p)
    p.run("phase", CID, "accredit")
    reviews(p)
    p.run("phase", CID, "scrum")
    p.write(f"specmaker/changes/{CID}/backlog.md", backlog)
    commit(p)


def to_sprint(p: Project, backlog: str = FLAT) -> None:
    to_scrum(p, backlog)
    sign(p, "design")
    p.run("phase", CID, "sprint")
    commit(p)
    p.run("sprint-start", CID, "1")


class Base(unittest.TestCase):
    from_here = staticmethod(to_scrum)

    def setUp(self) -> None:
        self.p = ready(type(self).from_here)
        self.edit = self.p.edit

    def tearDown(self) -> None:
        self.p.cleanup()

    def backlog(self, text: str) -> None:
        self.p.write(f"specmaker/changes/{CID}/backlog.md", text)

    def build(self) -> None:
        built(self.p, backlog=(self.p.change() / "backlog.md").read_text().replace("- [ ]", "- [x]"))

    def asked(self, ok: bool = False) -> str:
        return self.p.run("ask", CID, "sprint", "1", ok=ok).stdout

    def setting(self, line: str) -> None:
        f = self.p.tmp / "specmaker/project.md"
        label = line.split(":")[0]
        f.write_text("\n".join(line if ln.startswith(label + ":") else ln for ln in f.read_text().splitlines()) + "\n")

    def check(self, ok: bool) -> str:
        return self.p.run("check", CID, "backlog", ok=ok).stdout


class SizesAndLimits(Base):
    def test_sizes_and_points(self) -> None:
        self.check(True)                                                     # no epic or feature needed
        for field, error in (("- **Size**: XL", "XL (8 points) is too large"), ("- **Points**: 8", "XL (8 points)"),
                             ("- **Points**: 13", "XL (13 points)"), ("- **Size**: big", "must be XS, S, M or L"),
                             ("- **Points**: 4", "must be one of"), ("- **Note**: x", "missing **Size**"),
                             ("- **Size**: M\n- **Points**: 5", "size M and 5 points disagree")):
            self.backlog(FLAT.replace("- **Size**: M", field))
            self.assertIn(error, self.check(False), field)
        for field in ("- **Points**: 3", "- **Points**: 5", "- **Size**: l", "- **Size**: M\n- **Points**: 3"):
            self.backlog(FLAT.replace("- **Size**: M", field))
            self.check(True)
        self.backlog(BACKLOG)                                                # grouped under an epic: still fine
        self.check(True)

    def test_capacity_and_appetite(self) -> None:
        story = FLAT[FLAT.index("#### S1"):FLAT.index("## Sprint Plan")].replace("- **Size**: M", "- **Size**: L")
        three = FLAT.replace(FLAT[FLAT.index("#### S1"):FLAT.index("## Sprint Plan")],
                             story + story.replace("S1", "S2").replace("T1.", "T2.") + story.replace("S1", "S3").replace("T1.", "T3."))
        self.backlog(three.replace("| S1 | 3 |", "| S1, S2, S3 | 15 |"))
        self.assertIn("sprint 1 holds 15 points, and its capacity is 8", self.check(False))
        self.setting("- Sprint capacity: 15 points")
        self.check(True)
        self.backlog(three.replace("| S1 | 3 |", "| S1, S2, S3 | 15 |").replace("## Sprint Plan", "- Capacity per sprint: 5\n\n## Sprint Plan"))
        self.assertIn("its capacity is 5", self.check(False))
        self.backlog(three.replace("| S1 | 3 |", "| S1, S2, S3 | 15 |").replace("## Sprint Plan", "- Capacity per sprint: 99\n\n## Sprint Plan"))
        self.assertIn("above the project's 15", self.check(False))
        self.backlog(three.replace("| S1 | 3 |", "| S1 | 5 |\n| 2 | b | S2 | 5 |\n| 3 | c | S3 | 5 |"))
        self.check(True)
        self.p.run("set", CID, "appetite", "2")
        self.assertIn("the plan has 3 sprints, and the agreed appetite is 2", self.check(False))

    def test_an_appetite_edited_by_hand_needs_a_signature(self) -> None:
        sign(self.p, "design")
        self.p.run("phase", CID, "sprint")
        commit(self.p)
        self.edit(lambda st: st.update(appetite=9))
        self.assertIn("9 sprint(s) instead of the 3", self.p.run("sprint-start", CID, "1", ok=False).stdout)
        self.edit(lambda st: (st.update(appetite=9), st["approval"].update(appetite=9)))
        self.p.run("audit", "--allow-unsigned", ok=False)

    def test_unreadable_limit_is_never_no_limit(self) -> None:
        for text in ("", "lots", "0", "-1", "1.5", None):
            self.assertIsNone(sizing.whole_number(text), text)
        self.assertEqual(sizing.whole_number("8 points (a guess)"), 8)

    def test_older_project_file_still_has_a_ceiling(self) -> None:
        f = self.p.tmp / "specmaker/project.md"
        f.write_text("\n".join(ln for ln in f.read_text().splitlines() if "Sprint capacity" not in ln) + "\n")
        self.backlog(FLAT.replace("## Sprint Plan", "- Capacity per sprint: 99\n\n## Sprint Plan"))
        self.assertIn("above the project's 8", self.check(False))
        self.backlog(FLAT.replace("## Sprint Plan", "- Capacity per sprint: <!-- points -->\n- Team: agent\n\n## Sprint Plan"))
        self.check(True)

    def test_export_has_both_numbers_and_the_milestone_as_epic(self) -> None:
        self.p.write("docs/design/roadmap.md", roadmap(milestone("m1-identity", row(CID), goal="safe sessions.")))
        rows = list(csv.DictReader(io.StringIO(self.p.run("export", CID, "--format", "csv").stdout)))
        self.assertEqual([(r["type"], r["id"], r["parent"], r["points"], r["size"]) for r in rows[:3]],
                         [("Epic", "m1-identity", "", "", ""), ("Feature", CID, "m1-identity", "", ""), ("Story", "S1", CID, "3", "M")])


class StopRule(Base):
    from_here = staticmethod(to_sprint)

    def test_three_failed_attempts(self) -> None:
        p = self.p
        p.run("attempt", CID, "S1")
        p.run("attempt", CID, "S1", "--failed", "one")
        p.run("attempt", CID, "S1", "--failed", "two")
        p.run("sprint-start", CID, "1")                                       # does not clear the counts
        self.assertIn("STOP: S1", p.run("attempt", CID, "S1", "--failed", "three", ok=False).stdout)
        self.assertIn("STOP: S1", p.run("attempt", CID, "S1", ok=False).stdout)
        self.assertIn("STOPPED: S1", p.run("status", CID).stdout)
        p.write(f"specmaker/changes/{CID}/sprints/sprint-01.md", SPRINT)
        self.assertIn("stopped (3 failed attempts)", self.asked())
        p.run("attempt", CID, "S1", "--resume", "use a fixed clock")
        self.assertIn("use a fixed clock", (p.change() / "ledger.md").read_text())
        self.assertNotIn("STOPPED", p.run("status", CID).stdout)
        self.assertIn("not a story of sprint 1", p.run("attempt", CID, "S9", ok=False).stderr)

    def test_a_stopped_story_can_leave_the_sprint(self) -> None:
        p = self.p
        self.edit(lambda st: st["sprints"]["1"].update(work={"S2": {"started": "x", "stopped": "3 failed attempts"}}))
        self.assertIn("S2: stopped", self.asked())
        p.run("attempt", CID, "S2", "--resume", "moved to sprint 2")
        self.edit(lambda st: st["sprints"]["1"]["work"]["S2"].update(started="2026-01-01T00:00:00+00:00"))
        self.backlog(FLAT + "| 2 | later | S2 | 1 |\n\n#### S2 - later\n- **Design**: Build\n- **Priority**: Must\n- **Size**: XS\n- **Type**: chore\n- [ ] T2.1 x - files: src/session.py\n")
        self.assertNotIn("STOPPED", p.run("status", CID).stdout)            # nobody works on it in this sprint
        self.assertNotIn("S2: stopped", self.asked())

    def test_only_stories_have_an_hours_limit(self) -> None:
        p = self.p
        p.run("attempt", CID, "verifier", "--failed", "one")
        self.edit(lambda st: st["sprints"]["1"]["work"]["verifier"].update(started="2026-01-01T00:00:00+00:00"))
        p.run("attempt", CID, "verifier", "--failed", "two")

    def test_an_overfilled_active_sprint_is_not_signed_off(self) -> None:
        self.setting("- Sprint capacity: 2 points")
        self.assertIn("sprint 1 holds 3 points", self.asked())

    def test_six_hours(self) -> None:
        p = self.p
        p.run("attempt", CID, "S1")
        self.edit(lambda st: st["sprints"]["1"]["work"]["S1"].update(started="2026-01-01T00:00:00+00:00"))
        self.assertIn("STOPPED: S1 (6 hours", p.run("status", CID).stdout)
        self.assertIn("6 hours", p.run("attempt", CID, "S1", ok=False).stdout)

    def test_waiting_for_a_person_does_not_count(self) -> None:
        p = self.p
        old = "2026-01-01T00:00:00+00:00"
        self.assertIn("waiting for: a key from Ravi", p.run("attempt", CID, "S1", "--wait", "a key from Ravi").stdout)
        self.edit(lambda st: (st["sprints"]["1"]["work"]["S1"].update(started=old),
                              st["sprints"]["1"]["work"]["S1"]["waiting"].update(at=old)))
        out = p.run("status", CID).stdout
        self.assertNotIn("STOPPED", out)
        self.assertIn("waiting: S1 (a key from Ravi)", out)
        p.run("attempt", CID, "S1", "--wait", "still the key")                # one wait, with the latest reason
        self.assertEqual(p.state()["sprints"]["1"]["work"]["S1"]["waiting"]["at"], old)
        p.run("attempt", CID, "S1", "--failed", "the key does not work")      # work goes on: the wait is subtracted
        w = p.state()["sprints"]["1"]["work"]["S1"]
        self.assertIsNone(w["waiting"])
        self.assertGreater(w["waited"], 100)
        self.assertNotIn("STOPPED", p.run("status", CID).stdout)
        self.edit(lambda st: st["sprints"]["1"]["work"]["S1"].update(waited=1))
        self.assertIn("STOP: S1", p.run("attempt", CID, "S1", "--wait", "x", ok=False).stdout)   # too late to stop the clock
        self.assertIn("only a story", p.run("attempt", CID, "gates", "--wait", "x", ok=False).stderr)

    def test_the_person_confirms_that_larger_stories_were_read(self) -> None:
        self.build()
        self.assertIn("a person reads the code of S1 (M): git diff", self.asked(ok=True))
        self.assertIn("--code-read", sign(self.p, "sprint", "1", read=False, ok=False).stderr)
        sign(self.p, "sprint", "1")
        said = json.loads((self.p.change() / "approvals/002-sprint.json").read_text())
        self.assertEqual(said["sprint"]["code_read"], ["S1 (M)"])
        small = ready(to_sprint, FLAT.replace("**Size**: M", "**Size**: S"))
        self.addCleanup(small.cleanup)
        built(small, backlog=FLAT.replace("**Size**: M", "**Size**: S").replace("- [ ]", "- [x]"))
        self.assertNotIn("a person reads", small.run("ask", CID, "sprint", "1").stdout)
        sign(small, "sprint", "1", read=False)

    def test_a_finished_story_has_no_hours_limit(self) -> None:
        self.p.run("attempt", CID, "S1")
        self.edit(lambda st: st["sprints"]["1"]["work"]["S1"].update(started="2026-01-01T00:00:00+00:00"))
        bl = self.p.change() / "backlog.md"
        bl.write_text(bl.read_text().replace("- [ ]", "- [x]"))
        self.p.run("attempt", CID, "S1", "--failed", "the reviewer asked for a fix after a night")
        self.p.run("gates", CID, "1")   # stops the clock of what is finished
        old = "2026-01-01T00:00:00+00:00"
        self.edit(lambda st: (st["sprints"]["1"]["work"]["S1"].update(started=old),
                              st["sprints"]["1"]["work"]["S1"]["waiting"].update(at=old)))
        self.assertNotIn("waiting", self.p.run("status", CID).stdout)
        bl.write_text(bl.read_text().replace("- [x]", "- [ ]", 1))             # reopened for a fix
        self.assertNotIn("STOPPED", self.p.run("status", CID).stdout)
        self.p.run("attempt", CID, "S1")

    def test_a_smaller_size_after_the_start_does_not_skip_the_reading(self) -> None:
        self.backlog(FLAT.replace("**Size**: M", "**Size**: S"))
        sign(self.p, "design")
        self.p.run("sprint-start", CID, "1")
        self.build()
        self.assertIn("a person reads the code of S1 (M)", self.asked(ok=True))

    def diff_to_read(self) -> str:
        line = next(ln for ln in self.asked(ok=True).splitlines() if "a person reads the code of S1 (M)" in ln)
        return line.split(": ", 1)[1]

    def test_the_diff_to_read_starts_before_the_first_code(self) -> None:
        def early(p: Project) -> None:
            start(p, branch="")
            p.write("src/session.py", "old = 1\n")
            commit(p)
            p.sh("git checkout -qb feat")
            p.run("new", CID)
            approved(p)
            p.write("src/session.py", "early = 1\n")                          # before the sprint, accepted by the user
            commit(p)
        self.p.cleanup()
        self.p = p = ready(early)
        p.run("sprint-start", CID, "1", "--accept", "early-code:all", "agreed")
        built(p)
        p.edit(lambda st: st["sprints"]["1"].update(status="interrupted"))     # as an amendment does: a second run
        p.run("sprint-start", CID, "1", "--accept", "early-code:all", "first run")
        built(p, code={"src/session.py": "x = 1\n", "tests/test_session.py": "# AUTH-01.1 AUTH-01.2\n"})
        diff = p.sh(self.diff_to_read())
        self.assertIn("-old = 1", diff)
        self.assertIn("+x = 1", diff)

    def test_the_diff_to_read_has_the_deviations(self) -> None:
        self.build()
        self.p.write(f"specmaker/changes/{CID}/sprints/sprint-01.md",
                     SPRINT.replace("## Deviations\n", "## Deviations\n- [x] `src/helper.py` - agreed; `--x`, `:y`, `../z`\n"
                                    "- [x] `Makefile`, `app/[...slug]/my page.ts` - agreed\n"))
        self.assertIn("-- Makefile 'app/[...slug]/my page.ts' src/helper.py src/session.py tests/test_session.py", self.diff_to_read())

    def test_odd_waiting_state_does_not_crash(self) -> None:
        for odd in ({"waited": None}, {"waiting": None}):
            for args in (("status", CID), ("attempt", CID, "S1", "--wait", "y"), ("attempt", CID, "S1")):
                with self.subTest(odd=odd, args=args):
                    self.edit(lambda st, odd=odd: st["sprints"]["1"].update(work={"S1": {"started": sizing.now(), **odd}}))
                    self.p.run(*args)
        for odd in ({"waited": "x"}, {"waiting": "x"}, {"waiting": {}}):                   # what no script writes is refused by name
            self.edit(lambda st, odd=odd: st["sprints"]["1"].update(work={"S1": odd}))
            r = self.p.run("status", CID, ok=False)
            self.assertIn("work.S1.wait", r.stdout + r.stderr)

    def test_the_same_gate_failing_three_times(self) -> None:
        p = self.p
        f = p.tmp / "specmaker/project.md"
        good = f.read_text()
        set_gates(p, "false")
        for _ in range(2):
            self.assertNotIn("STOP", p.run("gates", CID, "1", ok=False).stdout)
        self.assertIn("STOP: gates", p.run("gates", CID, "1", ok=False).stdout)
        f.write_text(good)
        self.assertIn("STOP: gates", p.run("gates", CID, "1", ok=False).stderr)
        p.run("attempt", CID, "gates", "--resume", "the gate command was wrong")
        self.assertIn("PASS - recorded", p.run("gates", CID, "1", ok=None).stdout)


class OlderChanges(Base):
    def test_a_change_of_0_x_is_refused_by_name(self) -> None:
        """It is finished with the version it was started with."""
        self.edit(lambda st: st.pop("format"))
        for args in (("status", CID), ("check", CID, "design"), ("sprint-start", CID, "1"), ("amend", CID, "--reason", "x")):
            r = self.p.run(*args, ok=False)
            self.assertIn("in the format of specmaker 0.x", r.stdout + r.stderr, args)


if __name__ == "__main__":
    unittest.main()

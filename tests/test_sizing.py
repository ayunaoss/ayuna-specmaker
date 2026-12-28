"""Story sizes, sprint capacity, the appetite and the stop rule; and that older changes keep their own rules.

Run: python3 -m unittest discover -s tests -v   (or: python3 -m unittest tests.<module>)
"""

import csv
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import BACKLOG, SPRINT, VERIFIED, Project, chat_gates, design, reviews, set_gates  # noqa: E402
from specmaker_core import sizing  # noqa: E402

CID = "session-expiry"
FLAT = BACKLOG.replace("## E1 - Idle sessions end\n\n### F1 - Expiry middleware\n\n", "").replace("- **Points**: 3", "- **Size**: M")


def build(p: Project) -> None:
    """Everything sprint 1 needs for its sign-off."""
    p.write(f"specmaker/changes/{CID}/sprints/sprint-01.md", SPRINT)
    p.write("src/session.py", "x = 1\n")
    p.write("tests/test_session.py", "# covers: AUTH-01.1\n# covers: AUTH-01.2\n")
    bl = p.change() / "backlog.md"
    bl.write_text(bl.read_text().replace("- [ ]", "- [x]"))
    p.sh("git add -A && git commit -qm build")
    p.run("gates", CID, "1")
    p.write(f"specmaker/changes/{CID}/reviews/sprint-01-verification.md", VERIFIED)


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.p = p = Project()
        p.run("init")
        chat_gates(p)
        set_gates(p)
        p.sh("git add -A && git commit -qm initial")

    def tearDown(self) -> None:
        self.p.cleanup()

    def to_scrum(self, backlog: str = FLAT, legacy: bool = False) -> None:
        p = self.p
        p.run("new", CID)
        if legacy:
            self.edit(lambda st: (st.pop("sizing"), st.pop("appetite")))
        design(p)
        p.run("phase", CID, "propose")
        p.run("phase", CID, "accredit")
        reviews(p)
        p.run("accredit", CID, "--verdict", "approved", "--by", "Ravi")
        p.run("phase", CID, "scrum")
        self.backlog(backlog)

    def to_sprint(self) -> None:
        self.to_scrum()
        self.p.run("approve-plan", CID, "--by", "Ravi")
        self.p.run("phase", CID, "sprint")
        self.p.sh("git add -A && git commit -qm plan")
        self.p.run("sprint-start", CID, "1")

    def backlog(self, text: str) -> None:
        self.p.write(f"specmaker/changes/{CID}/backlog.md", text)

    def edit(self, change) -> None:
        st = self.p.state()
        change(st)
        (self.p.change() / "change.json").write_text(json.dumps(st))

    def setting(self, line: str) -> None:
        f = self.p.tmp / "specmaker/project.md"
        label = line.split(":")[0]
        f.write_text("\n".join(line if ln.startswith(label + ":") else ln for ln in f.read_text().splitlines()) + "\n")

    def check(self, ok: bool) -> str:
        return self.p.run("check", CID, "backlog", ok=ok).stdout


class SizesAndLimits(Base):
    def test_sizes_and_points(self) -> None:
        self.to_scrum()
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
        self.to_scrum()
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
        self.edit(lambda st: st.update(appetite=2))                          # edited by hand after approval
        self.assertIn("appetite is 2, but 3 was approved", self.p.run("status", CID).stdout + self.p.run("check", CID, "sprint:1", ok=False).stdout
                      + self.p.run("approve-plan", CID, "--by", "Ravi", ok=False).stdout)
        self.edit(lambda st: st.update(appetite=3))
        self.assertNotEqual(self.p.run("set", CID, "appetite", "2", ok=False).returncode, 0)     # a human gate now
        self.p.run("set", CID, "appetite", "2", "--by", "Ravi")
        self.assertIn("the plan has 3 sprints, and the agreed appetite is 2", self.check(False))
        self.p.run("set", CID, "appetite", "3", "--by", "Ravi")
        self.p.run("approve-plan", CID, "--by", "Ravi")

    def test_unreadable_limit_is_never_no_limit(self) -> None:
        for text in ("", "lots", "0", "-1", "1.5", None):
            self.assertIsNone(sizing.whole_number(text), text)
        self.assertEqual(sizing.whole_number("8 points (a guess)"), 8)

    def test_older_project_file_still_has_a_ceiling(self) -> None:
        self.to_scrum()
        f = self.p.tmp / "specmaker/project.md"
        f.write_text("\n".join(ln for ln in f.read_text().splitlines() if "Sprint capacity" not in ln) + "\n")
        self.backlog(FLAT.replace("## Sprint Plan", "- Capacity per sprint: 99\n\n## Sprint Plan"))
        self.assertIn("above the project's 8", self.check(False))
        self.backlog(FLAT.replace("## Sprint Plan", "- Capacity per sprint: <!-- points -->\n- Team: agent\n\n## Sprint Plan"))
        self.check(True)

    def test_export_has_both_numbers_and_the_milestone_as_epic(self) -> None:
        self.to_scrum()
        self.p.write("specmaker/roadmap.md", f"# Roadmap\n\n## Milestone: m1-identity\n- Goal: safe sessions.\n- Changes: {CID}\n")
        rows = list(csv.DictReader(io.StringIO(self.p.run("export", CID, "--format", "csv").stdout)))
        self.assertEqual([(r["type"], r["id"], r["parent"], r["points"], r["size"]) for r in rows[:3]],
                         [("Epic", "m1-identity", "", "", ""), ("Feature", CID, "m1-identity", "", ""), ("Story", "S1", CID, "3", "M")])


class StopRule(Base):
    def test_three_failed_attempts(self) -> None:
        p = self.p
        self.to_sprint()
        p.run("attempt", CID, "S1")
        p.run("attempt", CID, "S1", "--failed", "one")
        p.run("attempt", CID, "S1", "--failed", "two")
        p.run("sprint-start", CID, "1")                                       # does not clear the counts
        self.assertIn("STOP: S1", p.run("attempt", CID, "S1", "--failed", "three", ok=False).stdout)
        self.assertIn("STOP: S1", p.run("attempt", CID, "S1", ok=False).stdout)
        self.assertIn("STOPPED: S1", p.run("status", CID).stdout)
        p.write(f"specmaker/changes/{CID}/sprints/sprint-01.md", SPRINT)
        self.assertIn("stopped (3 failed attempts)", p.run("signoff", CID, "1", "--by", "Ravi", ok=False).stdout)
        p.run("attempt", CID, "S1", "--resume", "use a fixed clock")
        self.assertIn("use a fixed clock", (p.change() / "ledger.md").read_text())
        self.assertNotIn("STOPPED", p.run("status", CID).stdout)
        self.assertIn("not a story of sprint 1", p.run("attempt", CID, "S9", ok=False).stderr)

    def test_a_stopped_story_can_leave_the_sprint(self) -> None:
        p = self.p
        self.to_sprint()
        self.edit(lambda st: st["sprints"]["1"].update(work={"S2": {"started": "x", "stopped": "3 failed attempts"}}))
        self.assertIn("S2: stopped", p.run("signoff", CID, "1", "--by", "Ravi", ok=False).stdout)
        p.run("attempt", CID, "S2", "--resume", "moved to sprint 2")
        self.edit(lambda st: st["sprints"]["1"]["work"]["S2"].update(started="2026-01-01T00:00:00+00:00"))
        self.backlog(FLAT + "| 2 | later | S2 | 1 |\n\n#### S2 - later\n- **Size**: XS\n- **Type**: chore\n- [ ] T2.1 x - files: src/session.py\n")
        self.assertNotIn("STOPPED", p.run("status", CID).stdout)            # nobody works on it in this sprint
        self.assertNotIn("S2: stopped", p.run("signoff", CID, "1", "--by", "Ravi", ok=False).stdout)

    def test_only_stories_have_an_hours_limit(self) -> None:
        p = self.p
        self.to_sprint()
        p.run("attempt", CID, "verifier", "--failed", "one")
        self.edit(lambda st: st["sprints"]["1"]["work"]["verifier"].update(started="2026-01-01T00:00:00+00:00"))
        p.run("attempt", CID, "verifier", "--failed", "two")

    def test_an_overfilled_active_sprint_is_not_signed_off(self) -> None:
        self.to_sprint()
        self.setting("- Sprint capacity: 2 points")
        self.assertIn("sprint 1 holds 3 points", self.p.run("signoff", CID, "1", "--by", "Ravi", ok=False).stdout)

    def test_six_hours(self) -> None:
        p = self.p
        self.to_sprint()
        p.run("attempt", CID, "S1")
        self.edit(lambda st: st["sprints"]["1"]["work"]["S1"].update(started="2026-01-01T00:00:00+00:00"))
        self.assertIn("STOPPED: S1 (6 hours", p.run("status", CID).stdout)
        self.assertIn("6 hours", p.run("attempt", CID, "S1", ok=False).stdout)

    def test_waiting_for_a_person_does_not_count(self) -> None:
        p = self.p
        old = "2026-01-01T00:00:00+00:00"
        self.to_sprint()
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
        self.assertNotIn("waiting", w)
        self.assertGreater(w["waited"], 100)
        self.assertNotIn("STOPPED", p.run("status", CID).stdout)
        self.edit(lambda st: st["sprints"]["1"]["work"]["S1"].update(waited=1))
        self.assertIn("STOP: S1", p.run("attempt", CID, "S1", "--wait", "x", ok=False).stdout)   # too late to stop the clock
        self.assertIn("only a story", p.run("attempt", CID, "gates", "--wait", "x", ok=False).stderr)

    def test_signoff_confirms_that_larger_stories_were_read(self) -> None:
        for size, read in (("M", ["S1 (M)"]), ("S", None)):
            with self.subTest(size):
                self.tearDown()
                self.setUp()
                p = self.p
                self.to_scrum(FLAT.replace("**Size**: M", f"**Size**: {size}"))
                p.run("approve-plan", CID, "--by", "Ravi")
                p.run("phase", CID, "sprint")
                p.sh("git add -A && git commit -qm plan")
                p.run("sprint-start", CID, "1")
                build(p)
                out = p.run("signoff", CID, "1", "--by", "Ravi").stdout
                self.assertEqual("has read the code of S1 (M)" in out, bool(read))
                self.assertEqual(p.state()["sprints"]["1"].get("code_read"), read)

    def test_a_finished_story_has_no_hours_limit(self) -> None:
        self.to_sprint()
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
        self.to_sprint()
        self.backlog(FLAT.replace("**Size**: M", "**Size**: S"))
        self.p.run("approve-plan", CID, "--by", "Ravi")
        self.p.run("sprint-start", CID, "1")
        build(self.p)
        self.assertIn("read the code of S1 (M)", self.p.run("signoff", CID, "1", "--by", "Ravi").stdout)

    def test_the_diff_to_read_starts_before_the_first_code(self) -> None:
        p = self.p
        p.write("src/session.py", "old = 1\n")
        p.sh("git add -A && git commit -qm old")
        self.to_scrum()
        p.run("approve-plan", CID, "--by", "Ravi")
        p.run("phase", CID, "sprint")
        p.write("src/session.py", "early = 1\n")                              # before the sprint, accepted by a person
        p.sh("git add -A && git commit -qm early")
        p.run("sprint-start", CID, "1", "--accept-prior", "agreed", "--by", "Ravi")
        build(p)
        self.edit(lambda st: st["sprints"]["1"].update(status="interrupted"))  # as an amendment does: a second run
        p.run("sprint-start", CID, "1", "--accept-prior", "first run", "--by", "Ravi")
        out = p.run("check", CID, "sprint:1").stdout
        line = next(ln for ln in out.splitlines() if "a person reads this code before sign-off, S1 (M)" in ln)
        diff = subprocess.run(line.split(": ", 1)[1], shell=True, cwd=p.tmp, capture_output=True, text=True).stdout
        self.assertIn("-old = 1", diff)
        self.assertIn("+x = 1", diff)

    def test_the_diff_to_read_has_the_deviations_and_survives_odd_state(self) -> None:
        self.to_sprint()
        build(self.p)
        self.p.write(f"specmaker/changes/{CID}/sprints/sprint-01.md",
                     SPRINT.replace("## Deviations\n", "## Deviations\n- [x] `src/helper.py` - agreed; `--x`, `:y`, `../z`\n"
                                    "- [x] `Makefile`, `app/[...slug]/my page.ts` - agreed\n"))
        good = self.p.state()
        for odd in ({}, {"history": ["x"]}, {"history": {"a": 1}}, {"sizes": ["x"]}, {"sizes": {"S1": []}}):
            with self.subTest(odd=odd):
                self.edit(lambda st: (st.clear(), st.update(json.loads(json.dumps(good))), st["sprints"]["1"].update(odd)))
                out = self.p.run("check", CID, "sprint:1").stdout
                self.assertIn("-- Makefile 'app/[...slug]/my page.ts' src/helper.py src/session.py tests/test_session.py\n", out)
        self.edit(lambda st: st.update(accepted_prior=["x"]))
        self.p.run("check", CID, "sprint:1")

    def test_odd_waiting_state_does_not_crash(self) -> None:
        self.to_sprint()
        for odd in ({"waited": None}, {"waited": "x"}, {"waited": []}, {"waiting": "x"}, {"waiting": {}}, {"waiting": None}):
            for args in (("status", CID), ("attempt", CID, "S1", "--wait", "y"), ("attempt", CID, "S1")):
                with self.subTest(odd=odd, args=args):
                    self.edit(lambda st: st["sprints"]["1"].update(work={"S1": {"started": sizing.now(), **odd}}))
                    self.p.run(*args)

    def test_the_same_gate_failing_three_times(self) -> None:
        p = self.p
        self.to_sprint()
        f = p.tmp / "specmaker/project.md"
        good = f.read_text()
        self.assertIn("python3 -c 'pass'", good)
        f.write_text(good.replace("python3 -c 'pass'", "false"))
        for _ in range(2):
            self.assertNotIn("STOP", p.run("gates", CID, "1", ok=False).stdout)
        self.assertIn("STOP: gates", p.run("gates", CID, "1", ok=False).stdout)
        f.write_text(good)
        self.assertIn("STOP: gates", p.run("gates", CID, "1", ok=False).stderr)
        p.run("attempt", CID, "gates", "--resume", "the gate command was wrong")
        p.run("gates", CID, "1")


class OlderChanges(Base):
    """A change created before 0.5.0 has no `sizing` in change.json: nothing about it changes."""

    def test_older_change_keeps_points_epics_and_no_limits(self) -> None:
        p = self.p
        self.to_scrum(BACKLOG, legacy=True)
        self.setting("- Sprint capacity: 1 points")
        self.assertIn("0 error(s), 0 warning(s)", self.check(True))
        self.backlog(BACKLOG.replace("- **Points**: 3", "- **Points**: 13"))
        self.assertIn("13 points: consider splitting", self.check(True))
        self.backlog(FLAT.replace("- **Size**: M", "- **Points**: 3"))
        self.assertIn("full track needs at least one epic", self.check(False))
        self.backlog(BACKLOG)
        self.assertNotIn("appetite", p.run("status", CID).stdout)
        p.run("approve-plan", CID, "--by", "Ravi")
        p.run("phase", CID, "sprint")
        p.run("sprint-start", CID, "1")
        for _ in range(4):
            p.run("attempt", CID, "S1", "--failed", "again")                  # not counted, nothing recorded
        p.run("attempt", CID, "S1", "--wait", "an answer")
        self.assertNotIn("work", p.state()["sprints"]["1"])
        self.assertNotIn("STOPPED", p.run("status", CID).stdout)
        self.assertNotIn("appetite", json.dumps(p.state()))
        build(p)
        self.assertNotIn("has read the code", p.run("signoff", CID, "1", "--by", "Ravi").stdout)
        self.assertNotIn("code_read", json.dumps(p.state()))


if __name__ == "__main__":
    unittest.main()

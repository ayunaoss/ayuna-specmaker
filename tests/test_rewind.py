"""Taking work back, and a starting point that is lost (design 8.3, 8.4).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import re
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import BACKLOG, Project, approved, built, commit, ready, sign, start

CID = "session-expiry"
TWO = BACKLOG.replace("| 1 | Idle sessions expire | S1 | 3 |", "| 1 | Idle sessions expire | S1 | 3 |\n| 2 | More | S2 | 2 |").replace(
    "\n## Sprint Plan", "\n#### S2 - As a user, I want it logged\n- **Points**: 2\n- **Type**: chore\n- [ ] T2.1 x - files: src/session.py\n\n## Sprint Plan")
ONE_DONE = TWO.replace("- [ ] T1", "- [x] T1")


def two_signed(p: Project) -> None:
    start(p, branch="")
    p.write("src/session.py", "old = 1\n")
    commit(p)
    p.sh("git checkout -qb feat")
    p.run("new", CID)
    approved(p, backlog=TWO)
    p.run("sprint-start", CID, "1")
    built(p, backlog=ONE_DONE)
    sign(p, "sprint", "1")
    p.run("sprint-start", CID, "2")
    built(p, 2, backlog=TWO.replace("- [ ]", "- [x]"), code={"src/session.py": "two = 2\n", "src/log.py": "l = 1\n"})
    sp = p.change() / "sprints/sprint-02.md"
    sp.write_text(sp.read_text().replace("## Deviations\n", "## Deviations\n- [x] src/log.py - its own file\n"))
    sign(p, "sprint", "2")


class Rewind(unittest.TestCase):
    def setUp(self) -> None:
        self.p = ready(two_signed)

    def tearDown(self) -> None:
        self.p.cleanup()

    def rewind(self, to: str, *more: str) -> str:
        """Ask and sign; the script commits both the files and the decision itself. Returns the backup branch."""
        self.p.run("ask", CID, "rewind", "--to", to, *more)
        out = self.p.run("sign", CID, "--approve", "--by", "Ravi").stdout
        self.assertEqual(self.p.sh("git status --porcelain"), "")
        self.p.run("audit", "--allow-unsigned")
        return re.search(r"backup branch: (\S+)", out)[1]

    def refused(self, *args: str) -> str:
        r = self.p.run("ask", CID, "rewind", *args, ok=False)
        return r.stdout + r.stderr

    def text(self, f: str) -> str | None:
        x = self.p.tmp / f
        return x.read_text() if x.is_file() else None

    def test_before_one_sprint(self) -> None:
        p = self.p
        backup = self.rewind("sprint:2")
        self.assertEqual((self.text("src/session.py"), self.text("src/log.py")), ("x = 1  # AUTH-01.1\n", None))
        self.assertEqual(p.sh(f"git show {backup}:src/log.py"), "l = 1\n")
        st = p.state()
        self.assertEqual([st["sprints"][n]["status"] for n in "12"], ["signed-off", "rewound"])
        text = (p.change() / "backlog.md").read_text()
        self.assertIn("- [x] T1.1", text)
        self.assertIn("- [ ] T2.1", text)
        p.run("phase", CID, "retro", ok=False)
        p.run("sprint-start", CID, "2")                                        # and it is built again
        built(p, 2, backlog=TWO.replace("- [ ]", "- [x]"), code={"src/session.py": "again = 2\n"})
        sign(p, "sprint", "2")
        p.run("audit", "--allow-unsigned")
        p.run("phase", CID, "retro")

    def test_the_whole_change(self) -> None:
        self.rewind("change")
        self.assertEqual((self.text("src/session.py"), self.text("src/log.py"), self.text("tests/test_session.py")), ("old = 1\n", None, None))
        self.assertEqual({s["status"] for s in self.p.state()["sprints"].values()}, {"rewound"})
        self.assertIn("has work to take back", self.refused("--to", "change"))

    def test_one_sprint_and_then_the_whole_change(self) -> None:
        sign(self.p, "rewind", "--to", "sprint:2")
        time.sleep(1.1)         # a backup branch is named by the second
        sign(self.p, "rewind", "--to", "change")
        self.assertEqual(self.p.sh("cat src/session.py"), "old = 1\n")
        self.assertFalse((self.p.tmp / "tests/test_session.py").exists())

    def test_only_uncommitted_work(self) -> None:
        p = self.p
        self.assertIn("nothing to take back", self.refused("--to", "head"))
        p.write("src/session.py", "wip = 1\n")
        p.write("src/new.py", "n = 1\n")
        backup = self.rewind("head")
        self.assertEqual((self.text("src/session.py"), self.text("src/new.py")), ("two = 2\n", None))
        self.assertEqual(p.sh(f"git show {backup}:src/new.py"), "n = 1\n")
        self.assertEqual({s["status"] for s in p.state()["sprints"].values()}, {"signed-off"})

    def test_what_teammates_did_stays(self) -> None:
        p = self.p
        p.sh("git checkout -q main")
        p.write("src/mate.py", "m = 1\n")
        commit(p, "mate")
        p.sh("git checkout -q feat && git merge -q --no-edit main")
        self.rewind("change")
        self.assertEqual((self.text("src/mate.py"), self.text("src/session.py")), ("m = 1\n", "old = 1\n"))

    def test_a_file_that_a_teammate_changed_too_stops_it(self) -> None:
        p = self.p
        p.sh("git checkout -q main")
        p.write("src/session.py", "old = 1\nmate = 1\n")
        commit(p, "mate")
        p.sh("git checkout -q feat && git merge -q -X ours --no-edit main || (git checkout --ours src/session.py && git add -A && git commit -qm m)")
        r = self.p.run("ask", CID, "rewind", "--to", "change", ok=None)
        if r.returncode:
            self.assertIn("src/session.py", r.stdout)
        else:                                                                  # then it restores the file as main has it
            self.rewind("change")
            self.assertEqual(self.text("src/session.py"), "old = 1\nmate = 1\n")

    def test_merged_work_is_not_taken_back(self) -> None:
        self.p.sh("git checkout -q main && git merge -q --no-edit feat && git checkout -q feat")
        for to in ("sprint:2", "change"):
            self.assertIn("merged already: undo it with a new sprint, or drop the change", self.refused("--to", to))

    def test_what_it_refuses(self) -> None:
        self.assertIn("no sprint 9 has work to take back", self.refused("--to", "sprint:9"))
        self.assertIn("--to takes head, sprint:<N> or change", self.refused("--to", "x"))
        self.assertIn("unknown request CR-009", self.refused("--to", "change", "--cr", "CR-009"))

    def test_a_rejected_rewind_touches_nothing(self) -> None:
        p = self.p
        p.write("src/session.py", "wip = 1\n")
        p.run("ask", CID, "rewind", "--to", "change")
        p.run("sign", CID, "--reject", "keep it", "--by", "Ravi")
        self.assertEqual(self.text("src/session.py"), "wip = 1\n")
        self.assertEqual(p.sh("git branch --list 'specmaker-backup/*'"), "")
        commit(p)
        p.run("audit", "--allow-unsigned")


class Baseline(unittest.TestCase):
    def test_a_lost_starting_point_is_renewed_by_a_person(self) -> None:
        p = ready(two_signed)
        self.addCleanup(p.cleanup)
        self.assertIn("is there, so nothing is lost", p.run("ask", CID, "baseline", "--reason", "x", ok=False).stdout)
        # the history is rewritten from its first commit, and the old commits are gone
        p.sh("git reset -q --soft $(git rev-list --max-parents=0 HEAD) && git commit -qm all && git branch -qf main HEAD~"
             " && git reflog expire --expire=now --all && git gc -q --prune=now")
        self.assertIn("with `ask <id> baseline`", p.run("phase", CID, "retro", ok=False).stdout)
        sign(p, "baseline", "--reason", "the history was rewritten")
        p.run("audit", "--allow-unsigned")
        p.write("src/log.py", "changed = 1\n")
        commit(p)
        out = p.run("phase", CID, "retro", ok=False).stdout
        self.assertIn("nobody signed the content of src/log.py: ", out, "signed files aren't listed, a changed one is")
        p.write("src/log.py", "l = 1\n")
        commit(p)
        p.run("phase", CID, "retro")

    def test_a_new_starting_point_does_not_hide_that_a_teammates_change_was_dropped(self) -> None:
        p = ready(two_signed)
        self.addCleanup(p.cleanup)
        p.sh("git reset -q --soft $(git rev-list --max-parents=0 HEAD) && git commit -qm all && git branch -qf main HEAD~"
             " && git reflog expire --expire=now --all && git gc -q --prune=now")
        sign(p, "baseline", "--reason", "the history was rewritten")
        p.sh("git checkout -q main && mkdir -p src && echo theirs > src/log.py && git add -A && git commit -qm theirs"
             " && git checkout -q feat && git merge -q -X ours -m merge main")
        self.assertEqual(p.sh("cat src/log.py"), "l = 1\n")
        self.assertIn("nobody signed the content of src/log.py: ", p.run("phase", CID, "retro", ok=False).stdout)


if __name__ == "__main__":
    unittest.main()

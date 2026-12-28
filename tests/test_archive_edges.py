"""Archive, drop and starting again when something is unusual: interruptions, reverts, merged work, edited files."""

from __future__ import annotations

import json
import re
import shutil
import unittest

import test_archive
from support import ADD_REQUIREMENT, LITE, NAMED_LINES, NO_TOPICS, docs_only_to_retro, on_page, record, requirement
from test_archive import BACKLOG

DROP = ("--dropped", "no need", "--by", "Ravi")


class Drop(test_archive.Case):
    def test_code_is_found_after_an_amendment(self) -> None:
        p = self.p
        self.approve("idea")
        p.write("src/app.py", "x = 2\n")
        self.commit()
        self.assertIn("src/app.py", p.run("archive", "idea", *DROP, ok=False).stderr)
        p.run("amend", "idea", "--reason", "r", "--to", "propose")
        self.assertIn("src/app.py", p.run("archive", "idea", *DROP, ok=False).stderr)

    def merged_sprint(self) -> None:
        """Sprint 1 built src/session.py on a branch, it was merged, and main went on."""
        p = self.p
        charter = p.tmp / "specmaker/project.md"
        charter.write_text(re.sub(r"(?m)^- test: `.*`$", "- test: `true`", charter.read_text()))
        self.approve("idea", {7: LITE[7], 8: ADD_REQUIREMENT})
        p.run("phase", "idea", "scrum")
        p.write("specmaker/changes/idea/backlog.md", BACKLOG.replace("AUTH-01.1, AUTH-01.2", "AUTH-04.1"))
        p.run("phase", "idea", "sprint")
        p.sh("git add -A && git commit -qm x && git checkout -qb work")
        p.run("sprint-start", "idea", "1")
        p.write("src/session.py", "y = 1\n")
        p.sh("git add -A && git commit -qm x && git checkout -q main")
        p.write("src/mate.py", "m = 1\n")                                    # a teammate, brought into the branch
        p.write("src/app.py", "x = 9\n")
        p.sh("git add -A && git commit -qm mate && git checkout -q work && git merge -q --no-edit main")
        p.run("gates", "idea", "1")
        p.sh("git add -A && git commit -qm x && git checkout -q main && git merge -q --squash work && git commit -qm merged"
             " && git branch -qD work && git reflog expire --expire=now --all && git gc -q --prune=now")

    def test_a_merged_sprint_is_undone_and_not_put_back(self) -> None:
        p = self.p
        self.merged_sprint()
        p.sh("git checkout -qb undo")
        p.run("rewind", "idea", "--to", "change", "--by", "Ravi")
        self.assertFalse((p.tmp / "src/session.py").exists())
        out = p.run("archive", "idea", *DROP, ok=False).stderr                # rewind took the teammate's work too
        self.assertIn("  src/app.py\n  src/mate.py\n", out)
        self.assertNotIn("src/session.py", out)
        p.sh("git checkout -q main -- src/app.py src/mate.py")
        p.run("archive", "idea", *DROP, "--dry-run")
        p.sh("git checkout -q main -- src")
        self.assertIn("src/session.py", p.run("archive", "idea", *DROP, ok=False).stderr)
        p.sh("git rm -qf src/session.py")
        p.run("archive", "idea", *DROP)

    def test_the_code_of_every_run_of_a_sprint_counts(self) -> None:
        p = self.p
        self.merged_sprint()
        p.sh("git checkout -qb again")
        p.run("cr", "add", "idea", "--title", "t", "--by", "R", "--reason", "r", "--blocker")
        p.run("cr", "decide", "idea", "CR-001", "--outcome", "amend", "--reason", "r", "--by", "Ravi")
        p.run("amend", "idea", "--cr", "CR-001", "--to", "propose", "--reason", "r")
        p.run("phase", "idea", "accredit")
        for f in (p.change("idea") / "reviews").glob("accredit-r1-*.md"):
            f.with_name(f.name.replace("r1", "r2")).write_text(f.read_text())
        self.commit_here()
        p.run("accredit", "idea", "--verdict", "approved", "--by", "Ravi")
        for phase in ("scrum", "sprint"):
            p.run("phase", "idea", phase)
        p.run("sprint-start", "idea", "1")
        self.commit_here()
        p.write("src/two.py", "z = 1\n")
        self.commit_here()
        p.run("gates", "idea", "1")
        self.commit_here()
        p.sh("git checkout -q main && git merge -q --squash again && git commit -qm merged && git checkout -qb undo")
        p.run("rewind", "idea", "--to", "change", "--by", "Ravi")            # it goes back to the second run only
        self.assertIn("  src/session.py\n", p.run("archive", "idea", *DROP, ok=False).stderr)
        p.sh("git rm -qf src/session.py")
        p.run("archive", "idea", *DROP)

    def commit_here(self) -> None:
        self.p.sh("git add -A && git commit -qm x --allow-empty")

    def test_a_draft_on_main_says_what_changed_there(self) -> None:
        p = self.p
        p.run("new", "idea", "--track", "lite")
        p.write("src/app.py", "x = 2\n")
        self.commit()
        for more in (["--dry-run"], []):
            self.assertIn("note: src/app.py changed on main since this draft began", p.run("archive", "idea", "--dropped", "x", *more).stdout)

    def test_a_decision_of_a_person_is_never_deleted(self) -> None:
        p = self.p
        p.run("new", "idea", "--track", "lite")
        p.run("cr", "add", "idea", "--title", "t", "--by", "R", "--reason", "r")
        p.run("cr", "decide", "idea", "CR-001", "--outcome", "reject", "--reason", "no", "--by", "Ravi")
        self.assertIn("--by must name", p.run("archive", "idea", "--dropped", "x", ok=False).stderr)
        p.run("archive", "idea", *DROP)
        self.assertIn("| Status | Dropped |", self.head("idea"))

    def test_an_edited_record_is_put_back_first(self) -> None:
        p = self.p
        self.approve("idea")
        f = p.record("idea")
        good = f.read_text()
        f.write_text(good + "\nmore\n")
        self.assertIn("changed after its approval: record (modified)", p.run("archive", "idea", *DROP, ok=False).stderr)
        f.write_text(good)
        p.run("archive", "idea", *DROP)
        p.run("verify")

    def test_a_drop_that_fails_leaves_no_trace(self) -> None:
        p = self.p
        self.approve("idea")
        archive = p.tmp / "specmaker/archive"
        before = {f: f.read_bytes() for f in p.tmp.rglob("*") if f.is_file() and ".git" not in f.parts}
        archive.chmod(0o555)
        try:
            self.assertIn("everything was put back", p.run("archive", "idea", *DROP, ok=False).stderr)
        finally:
            archive.chmod(0o755)
        self.assertEqual({f: f.read_bytes() for f in p.tmp.rglob("*") if f.is_file() and ".git" not in f.parts}, before)


class Archive(test_archive.Case):
    def test_an_archive_commit_that_was_reverted(self) -> None:
        p = self.p
        docs_only_to_retro(p, "two", ADD_REQUIREMENT)
        self.commit()
        p.run("archive", "two")
        self.commit()
        p.sh("git revert --no-edit HEAD")
        p.run("archive", "two")
        self.assertTrue(next((p.tmp / "specmaker/archive").glob("*-two/change.json")).is_file())

    def test_only_a_line_feed_ends_a_line_and_line_endings_stay(self) -> None:
        p = self.p
        old = self.page.read_text().replace("SHALL", "SHALL\f\u2028", 1)
        self.page.write_bytes(old.replace("\n", "\r\n").encode())
        docs_only_to_retro(p, "two", ADD_REQUIREMENT.replace("SHALL", "SHALL\u2028", 1))
        p.run("archive", "two")
        now = self.page.read_bytes().decode()
        self.assertNotRegex(now, r"(?<!\r)\n")
        self.assertIn("SHALL\f\u2028", now)
        self.assertEqual(now.count("\u2028"), 2)

    def test_an_edited_header_or_a_missing_page_stops_it(self) -> None:
        p = self.p
        decision = "### D1: Use a cookie\n- Why: x\n- Decided by: Ravi\n- Costly to reverse: no\n{0}\n" + NAMED_LINES
        docs_only_to_retro(p, "one", ADD_REQUIREMENT, {6: decision.format("")})
        p.run("archive", "one")
        docs_only_to_retro(p, "two", ADD_REQUIREMENT.replace("AUTH-04", "AUTH-05"), {6: decision.format("- Supersedes: one/D1\n")})
        f = p.record("one")
        good = f.read_text()
        f.write_text(good.replace("| Status | ", "|  Status | ", 1))
        self.assertIn("was edited by hand", p.run("archive", "two", ok=False).stderr)
        f.unlink()
        self.assertIn("is missing", p.run("archive", "two", ok=False).stderr)
        f.write_text(good)
        readme = p.tmp / "docs/design/README.md"
        text = readme.read_text()
        readme.unlink()
        self.assertIn("README.md: is missing", p.run("archive", "two", ok=False).stdout)
        readme.write_text(text)
        p.run("archive", "two")

    def test_a_later_attempt_names_the_feature_too(self) -> None:
        p = self.p
        self.approve("idea")
        p.run("archive", "idea", *DROP)
        p.run("new", "idea", "--again", "--track", "lite")
        docs_only_to_retro(p, "next", on_page_only("AUTH-08"))
        p.run("set", "next", "depends_on", "idea-2")
        self.assertIn("change 'idea-2' must be archived first", p.run("archive", "next", ok=False).stdout)

    def test_an_indented_heading_is_no_way_around_the_checks(self) -> None:
        p = self.p
        p.run("new", "idea", "--track", "lite")
        record(p, "idea", {8: ADD_REQUIREMENT + "\n ### Requirement: [AUTH-01] Works\n\nx\n"})
        self.assertIn("is indented", p.run("check", "idea", "record", ok=False).stdout)


def on_page_only(rid: str) -> str:
    return NO_TOPICS + on_page("identity/session", requirement(rid))


class StartingAgain(test_archive.Case):
    def lose_workspace(self) -> None:
        p = self.p
        docs_only_to_retro(p, "built", ADD_REQUIREMENT)
        p.run("archive", "built")
        self.commit()
        shutil.rmtree(p.tmp / "specmaker")

    def test_an_interrupted_or_prepared_init_still_writes_the_list(self) -> None:
        p = self.p
        self.lose_workspace()
        p.sh("git branch -M trunk")
        self.assertIn("Main branch", p.run("init", ok=False).stderr)
        p.write("specmaker/project.md", "# P\n\n- Main branch: trunk\n- Human gates: chat\n")
        p.run("init")
        self.assertIn("built", json.loads((p.tmp / "specmaker/old-records.json").read_text()))
        p.run("spec", "--lint")

    def test_a_file_that_is_no_text_is_listed(self) -> None:
        p = self.p
        (p.tmp / "docs/design/logo.png").write_bytes(b"\x89PNG\xff")
        self.assertRegex(p.run("init", ok=False).stderr, re.escape("docs/design/logo.png: is not UTF-8 text"))


if __name__ == "__main__":
    unittest.main()

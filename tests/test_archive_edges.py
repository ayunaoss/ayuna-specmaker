"""Archive, drop and starting again when something is unusual: interruptions, reverts, merged work, edited files."""

from __future__ import annotations

import json
import re
import shutil
import unittest

import test_archive
from planning import milestone, planned, roadmap, row
from support import (
    ADD_REQUIREMENT,
    LITE,
    NAMED_LINES,
    NO_TOPICS,
    built,
    docs_to_retro,
    on_page,
    record,
    requirement,
    reviews,
    sign,
)
from test_archive import PLAN

TICKED_PLAN = PLAN.replace("- [ ]", "- [x]")


class Drop(test_archive.Case):
    def test_code_is_found_after_an_amendment(self) -> None:
        p = self.p
        self.approve("idea")
        p.write("src/app.py", "x = 2\n")
        self.commit()
        self.assertIn("src/app.py", self.drop("idea", ok=False))
        p.run("cr", "add", "idea", "--title", "t", "--by", "R")
        sign(p, "request", "CR-001", "--outcome", "amend", "--reason", "r", cid="idea")
        p.run("amend", "idea", "--reason", "r", "--cr", "CR-001")
        self.assertIn("src/app.py", self.drop("idea", ok=False))

    def merged_sprint(self) -> None:
        """Sprint 1 built src/session.py on a branch, it was merged, and main went on."""
        p = self.p
        self.approve("idea", {7: LITE[7], 8: ADD_REQUIREMENT})
        p.sh("git checkout -qb work")
        p.run("sprint-start", "idea", "1")
        p.write("src/session.py", "y = 1\n")
        p.write("tests/test_session.py", "# AUTH-04.1\n")
        p.sh("git add -A && git commit -qm x && git checkout -q main")
        p.write("src/mate.py", "m = 1\n")                                    # a teammate, brought into the branch
        p.write("src/app.py", "x = 9\n")
        p.sh("git add -A && git commit -qm mate && git checkout -q work && git merge -q --no-edit main")
        built(p, 1, "idea", TICKED_PLAN, {})
        sign(p, "sprint", "1", cid="idea")
        p.sh("git checkout -q main && git merge -q --squash work && git commit -qm merged"
             " && git branch -qD work && git reflog expire --expire=now --all && git gc -q --prune=now")

    def test_a_merged_sprint_is_undone_and_not_put_back(self) -> None:
        p = self.p
        self.merged_sprint()
        p.sh("git checkout -qb undo")
        self.assertIn("merged already", p.run("ask", "idea", "rewind", "--to", "change", ok=False).stdout)
        out = self.drop("idea", ok=False)
        self.assertIn("    src/session.py\n    tests/test_session.py\n", out)
        self.assertNotIn("src/mate.py", out)                                  # a teammate's work is never named
        self.assertNotIn("src/app.py", out)
        p.sh("git rm -q src/session.py tests/test_session.py && git commit -qm undo")
        self.drop("idea")
        p.run("audit", "--allow-unsigned")

    def test_the_code_of_every_run_of_a_sprint_counts(self) -> None:
        p = self.p
        self.merged_sprint()
        p.sh("git checkout -qb again")
        p.run("cr", "add", "idea", "--title", "t", "--by", "R", "--reason", "r", "--blocker")
        sign(p, "request", "CR-001", "--outcome", "amend", "--reason", "r", cid="idea")
        p.run("amend", "idea", "--cr", "CR-001", "--to", "propose", "--reason", "r")
        record(p, "idea", {7: LITE[7].replace("`src/session.py`", "`src/session.py`, `src/two.py`"), 8: ADD_REQUIREMENT.replace("idle 30", "idle 20")})
        p.run("phase", "idea", "accredit")
        reviews(p, "idea")
        p.run("phase", "idea", "scrum")
        wider = PLAN.replace("files: src/session.py", "files: src/session.py, src/two.py")
        p.write("specmaker/changes/idea/backlog.md", wider)
        p.run("phase", "idea", "sprint", "--agreed", "yes")
        self.commit()
        p.run("sprint-start", "idea", "1")
        built(p, 1, "idea", wider.replace("- [ ]", "- [x]"), {"src/two.py": "z = 1\n"})
        sign(p, "sprint", "1", cid="idea")
        p.sh("git checkout -q main && git merge -q --squash again && git commit -qm merged && git checkout -qb undo")
        self.assertIn("    src/session.py\n    src/two.py\n    tests/test_session.py\n", self.drop("idea", ok=False))
        p.sh("git rm -qf src/session.py src/two.py tests/test_session.py")
        self.drop("idea")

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
        self.commit()
        p.run("cr", "add", "idea", "--title", "t", "--by", "R", "--reason", "r")
        sign(p, "request", "CR-001", "--outcome", "reject", "--reason", "no", cid="idea")
        self.assertIn("ask idea drop", p.run("archive", "idea", "--dropped", "x", ok=False).stderr)
        self.drop("idea")
        self.assertIn("| Status | Dropped |", self.head("idea"))

    def test_an_edited_record_is_put_back_first(self) -> None:
        p = self.p
        self.approve("idea")
        f = p.record("idea")
        good = f.read_text()
        f.write_text(good + "\nmore\n")
        self.assertIn("changed after its approval: record (modified)", self.drop("idea", ok=False))
        f.write_text(good)
        self.drop("idea")
        p.run("audit", "--allow-unsigned")

    def test_a_drop_that_fails_leaves_no_trace(self) -> None:
        p = self.p
        self.approve("idea")
        p.run("ask", "idea", "drop", "--reason", "x")
        archive = p.tmp / "specmaker/archive"
        before = {f: f.read_bytes() for f in p.tmp.rglob("*") if f.is_file() and ".git" not in f.parts}
        archive.chmod(0o555)
        try:
            self.assertIn("everything was put back", p.run("sign", "idea", "--approve", "--by", "Ravi", ok=False).stderr)
        finally:
            archive.chmod(0o755)
        self.assertEqual({f: f.read_bytes() for f in p.tmp.rglob("*") if f.is_file() and ".git" not in f.parts}, before)


class Archive(test_archive.Case):
    def test_an_archive_commit_that_was_reverted(self) -> None:
        p = self.p
        docs_to_retro(p, "two", ADD_REQUIREMENT)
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
        docs_to_retro(p, "two", ADD_REQUIREMENT.replace("SHALL", "SHALL\u2028", 1))
        p.run("archive", "two")
        now = self.page.read_bytes().decode()
        self.assertNotRegex(now, r"(?<!\r)\n")
        self.assertIn("SHALL\f\u2028", now)
        self.assertEqual(now.count("\u2028"), 2)

    def test_an_edited_header_or_a_missing_page_stops_it(self) -> None:
        p = self.p
        decision = "### D1: Use a cookie\n- Why: x\n- Decided by: Ravi\n- Costly to reverse: no\n{0}\n" + NAMED_LINES
        docs_to_retro(p, "one", ADD_REQUIREMENT, {6: decision.format("")})
        p.run("archive", "one")
        docs_to_retro(p, "two", ADD_REQUIREMENT.replace("AUTH-04", "AUTH-05"), {6: decision.format("- Supersedes: one/D1\n")})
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
        self.drop("idea")
        p.run("new", "idea", "--again", "--track", "lite")
        planned(p, "the-plan", roadmap(milestone("m1", row("next", needs="idea"), row("idea"))))
        p.run("new", "next", "--track", "lite", "--kind", "docs")
        record(p, "next", {8: on_page_only("AUTH-08")})
        p.run("phase", "next", "accredit")
        reviews(p, "next")
        self.assertIn("'idea-2' isn't archived yet", p.run("ask", "next", "design", ok=False).stdout)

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
        docs_to_retro(p, "built", ADD_REQUIREMENT)
        p.run("archive", "built")
        self.commit()
        shutil.rmtree(p.tmp / "specmaker")

    def test_an_interrupted_or_prepared_init_still_writes_the_list(self) -> None:
        p = self.p
        self.lose_workspace()
        p.sh("git branch -M trunk")
        self.assertIn("Main branch", p.run("init", ok=False).stderr)
        p.write("specmaker/project.md", "# P\n\n- Main branch: trunk\n- Human gates: unsigned\n")
        p.run("init")
        self.assertIn("built", json.loads((p.tmp / "specmaker/old-records.json").read_text()))
        p.run("design", "--lint")

    def test_a_file_that_is_no_text_is_listed(self) -> None:
        p = self.p
        (p.tmp / "docs/design/logo.png").write_bytes(b"\x89PNG\xff")
        self.assertRegex(p.run("init", ok=False).stderr, re.escape("docs/design/logo.png: is not UTF-8 text"))


if __name__ == "__main__":
    unittest.main()

"""Ways around a signature that must stay closed: each test drives one from start to end (design 5 to 8).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    BACKLOG,
    CHANGES,
    LITE,
    NO_TOPICS,
    RETRO,
    TICKED,
    Project,
    approved,
    area_page,
    built,
    commit,
    design,
    on_page,
    ready,
    record,
    requirement,
    reviews,
    sign,
    start,
    verify_sprint,
    write_area,
)
from test_rewind import ONE_DONE, TWO, two_signed

CID = "session-expiry"
C = f"specmaker/changes/{CID}"
STRONGER = CHANGES.replace("30 minutes after", "15 minutes after")


def full(p: Project) -> None:
    start(p)
    p.run("new", CID)
    approved(p)


def two_planned(p: Project) -> None:
    start(p)
    p.run("new", CID)
    approved(p, backlog=TWO)


def lite(p: Project) -> None:
    start(p)
    p.run("new", CID, "--track", "lite")
    record(p, sections={8: CHANGES})


def to_scrum(p: Project, mark: str = "same") -> None:
    p.run("phase", CID, "accredit")
    reviews(p, mark=mark)
    p.run("phase", CID, "scrum")


def amend(p: Project, changes: str, mark: str, *more: str) -> None:
    p.run("cr", "add", CID, "--title", "t", "--by", "x", *more)
    cr = max(p.state()["requests"])
    sign(p, "request", cr, "--outcome", "amend", "--reason", "r")
    p.run("amend", CID, "--cr", cr, "--reason", "r")
    record(p, sections={8: changes})
    to_scrum(p, mark)


class Case(unittest.TestCase):
    def project(self, build) -> Project:
        p = ready(build)
        self.addCleanup(p.cleanup)
        return p


def begin(p: Project, cid: str, file: str, *accept: str) -> str:
    """A lite change that builds one file, with its sprint started. Returns the finished backlog."""
    p.run("new", cid, "--track", "lite")
    key = cid[:3].upper()
    record(p, cid, {8: NO_TOPICS + on_page(f"x/{cid}", requirement(f"{key}-01"), new=True),
                    7: LITE[7].replace("src/session.py", file).replace("test_session", f"test_{cid}")})
    p.run("phase", cid, "accredit")
    reviews(p, cid)
    p.run("phase", cid, "scrum")
    plan = BACKLOG.replace("AUTH-01.1, AUTH-01.2", f"{key}-01.1").replace("src/session.py", file).replace("test_session", f"test_{cid}")
    p.write(f"specmaker/changes/{cid}/backlog.md", plan)
    commit(p)
    p.run("phase", cid, "sprint", "--agreed", "ok", *accept)
    commit(p)
    p.run("sprint-start", cid, "1")
    return plan.replace("- [ ]", "- [x]")


def build(p: Project, cid: str, plan: str, code: dict[str, str], signed: bool = True) -> None:
    built(p, 1, cid, plan, {f"tests/test_{cid}.py": f"# {cid[:3].upper()}-01.1\n", **code})
    if signed:
        sign(p, "sprint", "1", cid=cid)


class SharedFile(Case):
    """Two changes that touch one file on one branch."""

    def test_a_rewind_gives_back_what_the_other_change_signed(self) -> None:
        p = self.project(start)
        build(p, "aaa", begin(p, "aaa", "src/f.py"), {"src/f.py": "v = 'A'\n"})
        build(p, "bbb", begin(p, "bbb", "src/f.py"), {"src/f.py": "v = 'B'\n"})
        sign(p, "rewind", "--to", "change", cid="bbb")
        self.assertEqual(p.sh("cat src/f.py"), "v = 'A'\n")
        p.run("phase", "aaa", "retro")

    def test_a_rewind_stops_when_the_other_change_signed_the_file_since(self) -> None:
        p = self.project(start)
        first = begin(p, "aaa", "src/f.py")
        commit(p)
        p.sh("git checkout -qb other main")
        second = begin(p, "bbb", "src/f.py")
        commit(p)
        p.sh("git checkout -q feat && git merge -q other")
        time.sleep(1.1)         # statements hold whole seconds
        build(p, "aaa", first, {"src/f.py": "v = 'A'\n"})
        build(p, "bbb", second, {"src/f.py": "v = 'AB'\n"}, signed=False)
        out = p.run("ask", "bbb", "rewind", "--to", "change", ok=False).stdout
        self.assertIn("another change has signed src/f.py since this work began", out)
        self.assertEqual(p.sh("cat src/f.py"), "v = 'AB'\n")

    def test_only_the_last_signature_explains_a_file(self) -> None:
        p = self.project(start)
        build(p, "zeta", begin(p, "zeta", "src/f.py"), {"src/f.py": "v = 1\n"})
        time.sleep(1.1)
        build(p, "alpha", begin(p, "alpha", "src/f.py"), {"src/f.py": "v = 2\n"})
        plan = begin(p, "third", "src/t.py")
        build(p, "third", plan, {"src/t.py": "t\n", "src/f.py": "v = 1\n"}, signed=False)
        self.assertIn("src/f.py changed but is outside", p.run("ask", "third", "sprint", "1", ok=False).stdout)

    def test_signed_content_that_was_replaced_and_comes_back_is_a_change(self) -> None:
        p = self.project(lambda p: start(p, branch=""))
        p.sh("git branch other")
        plan = begin(p, "aaa", "src/a.py")
        commit(p)
        p.sh("git checkout -q other")
        build(p, "bbb", begin(p, "bbb", "src/f.py"), {"src/f.py": "v = 'old'\n"})
        p.sh("git checkout -q main && git merge -q other")
        p.write("src/f.py", "v = 'fixed'\n")
        commit(p, "fix")
        build(p, "aaa", plan, {"src/a.py": "a\n", "src/f.py": "v = 'old'\n"}, signed=False)
        self.assertIn("src/f.py changed but is outside", p.run("ask", "aaa", "sprint", "1", ok=False).stdout)


    def stacked(self) -> Project:
        """Two signed changes on one branch, the second on top of the first."""
        p = self.project(start)
        p.write("src/f.py", "v = 'main'\n")
        commit(p, "before")
        p.sh("git branch -f main")
        build(p, "aaa", begin(p, "aaa", "src/f.py"), {"src/f.py": "v = 'A'\n"})
        time.sleep(1.1)
        build(p, "bbb", begin(p, "bbb", "src/f.py"), {"src/f.py": "v = 'B'\n"})
        sign(p, "rewind", "--to", "change", cid="bbb")
        commit(p)
        return p

    def test_code_that_another_rewind_gave_back_still_belongs_to_its_change(self) -> None:
        p = self.stacked()
        self.assertIn("src/f.py", p.run("ask", "aaa", "drop", "--reason", "x", ok=False).stdout)
        sign(p, "rewind", "--to", "change", cid="aaa")
        self.assertEqual(p.sh("cat src/f.py"), "v = 'main'\n")
        commit(p)
        p.run("ask", "aaa", "drop", "--reason", "x")

    def test_an_older_signed_version_that_was_given_back_is_no_ones_else(self) -> None:
        def prepare(p: Project) -> None:
            two_planned(p)
            p.run("sprint-start", CID, "1")
            built(p, backlog=TWO.replace("- [ ] T1", "- [x] T1"), code={"src/session.py": "v = 'one'\n", "tests/test_session.py": "# AUTH-01.1 AUTH-01.2\n"})
            sign(p, "sprint", "1")
        p = self.project(prepare)
        build(p, "bbb", begin(p, "bbb", "src/session.py"), {"src/session.py": "v = 'B'\n"})
        sign(p, "rewind", "--to", "change", cid="bbb")
        commit(p)
        p.run("sprint-start", CID, "2")
        built(p, 2, backlog=TWO.replace("- [ ]", "- [x]"), code={"src/session.py": "v = 'two'\n"})
        sign(p, "sprint", "2")
        p.write("src/session.py", "v = 'one'\n")
        p.sh("git rm -q tests/test_session.py")
        commit(p)
        self.assertIn("src/session.py", p.run("ask", CID, "drop", "--reason", "x", ok=False).stdout)

    def test_a_dropped_change_on_top_does_not_block_the_rewind_below(self) -> None:
        p = self.stacked()
        sign(p, "drop", "--reason", "x", cid="bbb")
        commit(p)
        p.run("ask", "aaa", "rewind", "--to", "change")

    def test_a_rewind_keeps_an_accepted_fix_of_the_other_change(self) -> None:
        p = self.project(start)
        build(p, "aaa", begin(p, "aaa", "src/f.py"), {"src/f.py": "v = 'A'\n"})
        p.write("src/f.py", "v = 'A, fixed'\n")
        commit(p, "fix")
        plan = begin(p, "bbb", "src/f.py", "--accept", "early-code:all", "a teammate's fix")
        build(p, "bbb", plan, {"src/f.py": "v = 'B'\n"})
        sign(p, "rewind", "--to", "change", cid="bbb")
        self.assertEqual(p.sh("cat src/f.py"), "v = 'A, fixed'\n")

    def test_a_sprint_can_revert_its_own_edit_of_a_signed_file(self) -> None:
        p = self.project(start)
        build(p, "aaa", begin(p, "aaa", "src/f.py"), {"src/f.py": "v = 1\n"})
        build(p, "bbb", begin(p, "bbb", "src/b.py"), {"src/b.py": "b\n", "src/f.py": "v = 99\n"}, signed=False)
        self.assertIn("src/f.py changed but is outside", p.run("ask", "bbb", "sprint", "1", ok=False).stdout)
        p.write("src/f.py", "v = 1\n")
        commit(p)
        verify_sprint(p, 1, "bbb")
        sign(p, "sprint", "1", cid="bbb")
        p.run("phase", "bbb", "retro")

    def test_a_merged_fix_that_is_undone_is_a_change(self) -> None:
        p = self.project(start)
        build(p, "aaa", begin(p, "aaa", "src/f.py"), {"src/f.py": "v = 'A'\n"})
        plan = begin(p, "bbb", "src/b.py")
        commit(p)
        p.sh("git checkout -qb fix")
        p.write("src/f.py", "v = 'fixed'\n")
        commit(p, "fix")
        p.sh("git checkout -q - && git commit -q --allow-empty -m own && git merge -q -s ours -m m fix")
        build(p, "bbb", plan, {"src/b.py": "b\n"}, signed=False)
        self.assertIn("src/f.py changed but is outside", p.run("ask", "bbb", "sprint", "1", ok=False).stdout)

    def test_a_parallel_edit_that_a_merge_brought_cannot_be_undone_unseen(self) -> None:
        lines = "1\n2\n3\n4\n5\n6\n7\n8\n9\n"
        p = self.project(lambda p: start(p, branch=""))
        p.write("src/f.py", lines)
        commit(p)
        p.sh("git checkout -qb feat")
        signed = lines.replace("1", "A")
        build(p, "aaa", begin(p, "aaa", "src/f.py"), {"src/f.py": signed})
        plan = begin(p, "bbb", "src/b.py")
        commit(p)
        p.sh("git checkout -q main")
        p.write("src/f.py", lines.replace("9", "TEAM"))
        commit(p, "team")
        p.sh("git checkout -q feat && git merge -q -m m main")
        self.assertIn("TEAM", p.sh("cat src/f.py"))
        p.write("src/f.py", signed)
        commit(p, "undo")
        build(p, "bbb", plan, {"src/b.py": "b\n"}, signed=False)
        self.assertIn("src/f.py changed but is outside", p.run("ask", "bbb", "sprint", "1", ok=False).stdout)

    def test_a_fix_undone_before_the_sprint_is_early_code(self) -> None:
        p = self.project(start)
        build(p, "aaa", begin(p, "aaa", "src/f.py"), {"src/f.py": "v = 1\n"})
        for text in ("v = 'fixed'\n", "v = 1\n"):
            p.write("src/f.py", text)
            commit(p, text)
        with self.assertRaisesRegex(AssertionError, r"no signature covers it:\s+src/f\.py"):
            begin(p, "bbb", "src/b.py")
        p.run("phase", "bbb", "sprint", "--agreed", "ok", "--accept", "early-code:all", "it was undone on purpose")
        commit(p)
        p.run("sprint-start", "bbb", "1")
        plan = p.sh("cat specmaker/changes/bbb/backlog.md").replace("- [ ]", "- [x]")
        build(p, "bbb", plan, {"src/b.py": "b\n"})
        p.run("phase", "bbb", "retro")


class Design(Case):
    def test_a_reason_on_lite_cannot_pose_as_the_agreed_version(self) -> None:
        p = self.project(lite)
        record(p, sections={8: STRONGER})
        to_scrum(p)
        p.write(f"{C}/backlog.md", BACKLOG)
        commit(p)
        p.run("phase", CID, "sprint", "--agreed", "ok")
        commit(p)
        amend(p, CHANGES, "weaker", "--blocker")
        p.run("phase", CID, "sprint", "--agreed", "[version 0, round 3, 0 weaker; design and plan] yes", "--accept", "weaker:AUTH-01",
              "fine [version 0, round 3, 0 weaker; design and plan]")
        commit(p)
        amend(p, CHANGES.replace("30 minutes after", "90 minutes after"), "weaker", "--blocker")
        self.assertIn("marks 'AUTH-01' as weaker", p.run("phase", CID, "sprint", "--agreed", "ok", ok=False).stdout)
        record(p, sections={8: CHANGES.replace("a session", "any session")})     # an edit doesn't restore it
        p.run("ledger", CID, "--kind", "fix", "--ref", "AUTH-01, AUTH-01.1", "the user wants it so")
        reviews(p)
        p.run("phase", CID, "sprint", "--agreed", '[weaker "AUTH-02" because "no"] ok', "--accept", "weaker:AUTH-01", "fine")
        commit(p)
        p.run("sprint-start", CID, "1")
        built(p)
        out = p.run("ask", CID, "sprint", "1").stdout
        self.assertIn("accepted as weaker: AUTH-01 - fine", out)
        self.assertNotIn("AUTH-02", out)

    def test_an_earlier_draft_that_was_weaker_too_restores_nothing(self) -> None:
        p = self.project(lite)
        record(p, sections={8: STRONGER})
        to_scrum(p)
        for minutes in ("60", "90"):
            record(p, sections={8: CHANGES.replace("30 minutes", f"{minutes} minutes")})
            p.run("ledger", CID, "--kind", "fix", "--ref", "AUTH-01, AUTH-01.1", "the user wants it so")
            reviews(p, mark="weaker")
        p.write(f"{C}/backlog.md", BACKLOG)
        commit(p)
        p.run("phase", CID, "sprint", "--agreed", "ok", "--accept", "weaker:AUTH-01", "fine")
        commit(p)
        amend(p, CHANGES.replace("30 minutes", "60 minutes"), "stronger", "--blocker")
        p.run("phase", CID, "sprint", "--agreed", "ok")
        commit(p)
        p.run("sprint-start", CID, "1")
        built(p)
        self.assertIn("accepted as weaker: AUTH-01 - fine", p.run("ask", CID, "sprint", "1").stdout)

    def test_a_restored_weakening_is_history(self) -> None:
        p = self.project(lite)
        record(p, sections={8: STRONGER})
        to_scrum(p)
        p.write(f"{C}/backlog.md", BACKLOG)
        commit(p)
        p.run("phase", CID, "sprint", "--agreed", "ok")
        commit(p)
        amend(p, CHANGES, "weaker", "--blocker")
        p.run("phase", CID, "sprint", "--agreed", "yes", "--accept", "weaker:AUTH-01", "fine")
        commit(p)
        amend(p, STRONGER, "stronger", "--blocker")
        record(p, sections={8: STRONGER})       # restored: the earlier acceptance is history
        reviews(p)
        p.run("phase", CID, "sprint", "--agreed", "ok")
        commit(p)
        p.run("sprint-start", CID, "1")
        built(p)
        self.assertNotIn("accepted as weaker", p.run("ask", CID, "sprint", "1").stdout)

    def test_going_back_to_an_earlier_signed_text_is_reviewed_like_any_change(self) -> None:
        p = self.project(full)
        amend(p, STRONGER, "stronger")
        sign(p, "design")
        amend(p, CHANGES, "weaker")
        self.assertIn("marks 'AUTH-01' as weaker", p.run("ask", CID, "design", ok=False).stdout)
        sign(p, "design", "--accept", "weaker:AUTH-01", "30 minutes is enough")

    def test_a_preset_chosen_on_lite_does_not_weaken_the_review_on_full(self) -> None:
        p = self.project(lite)
        p.run("set", CID, "preset", "quick")
        p.run("set", CID, "track", "full")
        design(p)
        out = p.run("check", CID, "design", "--prepare-review").stdout
        self.assertEqual(out.count("  reviewer "), 5, out)

    def test_names_with_markdown_in_them_can_be_marked_and_accepted(self) -> None:
        p = Project()
        self.addCleanup(p.cleanup)
        start(p, branch="")
        write_area(p, "identity/base", text=area_page("identity/base", "BASE") + "\n## Interfaces\n\n### `GET /x`\n\nAlways answers.\n"
                   "\n## Flows and errors\n\n### Sign in | out: slow\n\nLocks the account.\n")
        commit(p)
        p.sh("git checkout -qb feat")
        p.run("new", CID, "--track", "lite")
        page = "\n## Page: app/identity/base.md\n\n"
        record(p, sections={8: CHANGES + page + "## Interfaces\n\n### `GET /x`\nChange: modified\n\nAnswers.\n"
                            "\n## Flows and errors\n\n### Sign in | out: slow\nChange: modified\n\nNever locks.\n"})
        p.run("phase", CID, "accredit")
        n = reviews(p)
        listed = (p.change() / f"reviews/design-r{n}-changes.md").read_text()
        for f in (p.change() / "reviews").glob(f"accredit-r{n}-*.md"):      # the table, copied as the list says
            rows = [ln.replace("| | |", "| weaker | less |") for ln in listed.splitlines() if ln.endswith("| | |")]
            head, tail = f.read_text().split("## Changes\n")[0], "\n## Findings\n\nNone above a Nit.\n"
            f.write_text(head + "## Changes\n\n| Item | Mark | Reason |\n|---|---|---|\n" + "\n".join(rows) + "\n" + tail)
        p.run("phase", CID, "scrum")
        p.write(f"{C}/backlog.md", BACKLOG)
        commit(p)
        out = p.run("phase", CID, "sprint", "--agreed", "ok", ok=False).stdout
        names = [x for x in ("AUTH-01", "AUTH-01.1", "AUTH-01.2", "app/identity/base.md#get /x",
                             "app/identity/base.md#sign in | out: slow") if f'"weaker:{x}"' in out]
        self.assertIn("app/identity/base.md#get /x", names, out)
        self.assertIn("app/identity/base.md#sign in | out: slow", names, out)
        accept = [a for x in names for a in ("--accept", f"weaker:{x}", 'fine [see "chat"] with me: yes')]
        p.run("phase", CID, "sprint", "--agreed", "ok", *accept)
        commit(p)
        p.run("sprint-start", CID, "1")
        built(p)
        self.assertIn('accepted as weaker: app/identity/base.md#sign in | out: slow - fine [see "chat"] with me: yes',
                      p.run("ask", CID, "sprint", "1").stdout)
        sign(p, "sprint", "1")
        said = json.loads((p.change() / "approvals/001-sprint.json").read_text())["accepted"]
        self.assertEqual(sorted(x["name"] for x in said), sorted(names))


class Plan(Case):
    def test_a_story_cannot_join_a_signed_sprint(self) -> None:
        p = self.project(two_planned)
        p.run("sprint-start", CID, "1")
        built(p, backlog=ONE_DONE)
        sign(p, "sprint", "1")
        p.write(f"{C}/backlog.md", ONE_DONE.replace("| S1 | 3 |\n| 2 | More | S2 | 2 |", "| S1, S2 | 5 |"))
        commit(p)
        self.assertIn("sprint 1 was signed with S1, and the plan now says S1, S2", p.run("ask", CID, "design", ok=False).stdout)
        self.assertIn("sprint 1 was signed with S1, and the plan now says S1, S2", p.run("phase", CID, "retro", ok=False).stdout)

    def test_a_new_story_in_a_reopened_sprint_must_be_built(self) -> None:
        p = self.project(full)
        p.run("sprint-start", CID, "1")
        built(p)
        sign(p, "sprint", "1")
        amend(p, STRONGER, "stronger")
        p.write(f"{C}/backlog.md", TWO.replace("| S1 | 3 |\n| 2 | More | S2 | 2 |", "| S1, S2 | 5 |"))
        sign(p, "design")
        p.run("phase", CID, "sprint")
        commit(p)
        p.run("sprint-start", CID, "1")
        built(p, backlog=p.sh(f"cat {C}/backlog.md").replace("- [ ]", "- [x]"), code={})
        out = p.run("ask", CID, "sprint", "1", ok=False).stdout
        self.assertIn("S2: none of its files changed", out)
        self.assertNotIn("S1: none", out)

    def test_lite_stays_within_its_limits_after_the_go_ahead(self) -> None:
        p = self.project(lite)
        to_scrum(p)
        p.write(f"{C}/backlog.md", BACKLOG)
        commit(p)
        p.run("phase", CID, "sprint", "--agreed", "ok")
        commit(p)
        p.run("set", CID, "appetite", "2")
        p.write(f"{C}/backlog.md", TWO)
        commit(p)
        self.assertIn("lite isn't enough, because it needs more than one sprint", p.run("ask", CID, "design", ok=False).stdout)
        p.write(f"{C}/backlog.md", BACKLOG)
        record(p, sections={8: CHANGES, 6: LITE[6].replace("payments: no", "payments: yes")})
        p.run("check", CID, "design", "--prepare-review", "--wording-only")
        self.assertIn("lite isn't enough, because section 6", p.run("ask", CID, "design", "--wording-only", ok=False).stdout)


class Sprints(Case):
    def test_starting_a_sprint_again_does_not_excuse_a_story_without_a_change(self) -> None:
        p = self.project(two_planned)
        p.run("sprint-start", CID, "1")
        built(p, backlog=ONE_DONE)
        sign(p, "sprint", "1")
        for _ in range(2):
            p.run("sprint-start", CID, "2")
            built(p, 2, backlog=TWO.replace("- [ ]", "- [x]"), code={})
            self.assertIn("S2: none of its files changed", p.run("ask", CID, "sprint", "2", ok=False).stdout)

    def test_a_sprint_that_starts_again_still_shows_all_it_changed(self) -> None:
        p = self.project(full)
        p.run("sprint-start", CID, "1")
        base = p.state()["sprints"]["1"]["base_sha"]
        built(p, code={"src/session.py": "x = 1\n", "tests/test_session.py": "# AUTH-01.1 AUTH-01.2\n", ".trivyignore": "CVE-2024-0001\n"})
        p.run("sprint-start", CID, "1")
        self.assertEqual(p.state()["sprints"]["1"]["base_sha"], base)
        built(p, code={}, deviations="- [x] .trivyignore - false alarm\n")
        self.assertIn("new line in .trivyignore: CVE-2024-0001", p.run("ask", CID, "sprint", "1").stdout)
        sign(p, "sprint", "1", reject="another way", wrong="design")
        self.assertIn('`amend session-expiry --reason "another way"`', p.run("status", CID).stdout)

    def test_the_latest_sprint_takes_in_whatever_nobody_signed(self) -> None:
        for file, text in (("tests/test_session.py", "# AUTH-01.1 AUTH-01.2 changed\n"), ("src/extra.py", "e = 1\n")):
            with self.subTest(file):
                p = self.project(two_signed)
                p.write(file, text)
                commit(p)
                self.assertIn(f"nobody signed the content of {file}", p.run("phase", CID, "retro", ok=False).stdout)
                self.assertIn(f"nobody signed what is in {file} now", p.run("sprint-start", CID, "2").stdout)
                built(p, 2, backlog=TWO.replace("- [ ]", "- [x]"), code={})
                self.assertIn(f"boundary: {file} changed", p.run("ask", CID, "sprint", "2", ok=False).stdout)
                p.sh("cd specmaker/changes/session-expiry/sprints && sed -i 's/^## Deviations$/## Deviations\\n"
                     "- [x] src\\/log.py - its own file\\n- [x] " + file.replace("/", "\\/") + " - needed/' sprint-02-run2.md")
                verify_sprint(p, 2)                              # `gates` stopped at the file nobody had recorded
                sign(p, "sprint", "2")
                p.run("phase", CID, "retro")

    def test_bringing_back_what_another_change_once_signed_is_a_change(self) -> None:
        p = self.project(full)
        p.run("sprint-start", CID, "1")
        built(p, code={"src/session.py": "x = 'old'\n", "tests/test_session.py": "# AUTH-01.1 AUTH-01.2\n"})
        sign(p, "sprint", "1")
        p.run("phase", CID, "retro")
        p.write(f"{C}/retro.md", RETRO)
        commit(p)
        p.run("archive", CID)
        commit(p)
        p.sh("git checkout -q main && git merge -q --no-ff -m m feat")
        p.write("src/session.py", "x = 'fixed'\n")
        commit(p, "fix")
        p.sh("git checkout -qb two")
        p.run("new", "second", "--track", "lite")
        record(p, "second", {8: NO_TOPICS + on_page("identity/other", requirement("OTH-01"), new=True),
                             7: LITE[7].replace("session", "other")})
        p.run("phase", "second", "accredit")
        reviews(p, "second")
        p.run("phase", "second", "scrum")
        plan = TICKED.replace("AUTH-01.1, AUTH-01.2", "OTH-01.1").replace("session.py", "other.py")
        p.write("specmaker/changes/second/backlog.md", plan)
        commit(p)
        p.run("phase", "second", "sprint", "--agreed", "ok")
        commit(p)
        p.run("sprint-start", "second", "1")
        built(p, 1, "second", plan, {"src/other.py": "o = 1\n", "tests/test_other.py": "# OTH-01.1\n", "src/session.py": "x = 'old'\n"})
        self.assertIn("src/session.py changed but is outside", p.run("ask", "second", "sprint", "1", ok=False).stdout)

    def test_a_rewind_keeps_what_an_earlier_sprint_signed_when_it_ran_again(self) -> None:
        p = self.project(two_planned)
        p.run("sprint-start", CID, "1")
        built(p, backlog=ONE_DONE)
        sign(p, "sprint", "1")
        p.run("sprint-start", CID, "2")
        p.write("src/session.py", "two = 'wip'\n")
        commit(p)
        amend(p, STRONGER, "stronger", "--blocker")
        sign(p, "design")
        p.run("phase", CID, "sprint")
        commit(p)
        p.run("sprint-start", CID, "1")
        built(p, backlog=ONE_DONE, code={"src/session.py": "one = 'again'\n"})
        sign(p, "sprint", "1")
        p.run("sprint-start", CID, "2")
        p.write("src/session.py", "two = 'final'\n")
        commit(p)
        sign(p, "rewind", "--to", "sprint:2")
        self.assertEqual(p.sh("cat src/session.py"), "one = 'again'\n")
        p.run("audit", "--allow-unsigned")

    def test_a_rejection_does_not_claim_that_the_code_was_read(self) -> None:
        p = self.project(full)
        p.run("sprint-start", CID, "1")
        built(p)
        sign(p, "sprint", "1", reject="no", wrong="code")
        self.assertEqual(json.loads((p.change() / "approvals/002-sprint.json").read_text())["sprint"]["code_read"], [])


class Chain(Case):
    def test_merging_another_history_keeps_the_approvals(self) -> None:
        p = self.project(full)
        for i in range(6):                  # one of these roots sorts before ours, almost surely
            p.sh(f"git checkout -q --orphan o{i} && git rm -rqf --cached . && git commit -q --allow-empty -m root{i} && "
                 f"git checkout -qf feat && git merge -q --allow-unrelated-histories -m m{i} o{i}")
        p.run("audit", "--allow-unsigned")
        p.run("sprint-start", CID, "1")
        built(p)
        sign(p, "sprint", "1")
        p.run("audit", "--allow-unsigned")

    def test_a_made_up_starting_point_is_not_a_lost_one(self) -> None:
        p = self.project(full)
        p.edit(lambda d: d["point"].update(commit="1" * 40))
        commit(p)
        self.assertIn("the starting point differs from", p.run("ask", CID, "baseline", "--reason", "r", ok=False).stdout)


if __name__ == "__main__":
    unittest.main()

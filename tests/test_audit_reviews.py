"""Defects that the reviews of the audit found, each as the scenario that showed it.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import hashlib
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from signing import add_key
from support import Project, built, commit, set_gate_mode, sign, start
from test_approvals import by_hand, run, signed_sprint
from test_audit import Case, signed_on_main
from test_pull_request import CID, C, archived, design_signed, merged, sprint_signed
from test_ways_around import begin, build

from ayuna_specmaker.model.header import refresh_head
from ayuna_specmaker.model.workspace import Workspace


def restamp(p: Project, name: str, at: str, cid: str = CID) -> None:
    """The last statement, unsigned, as a computer with another clock or time zone would have written it."""
    f = p.change(cid) / name
    st = json.loads(f.read_text())
    st["at"] = at
    f.write_text(json.dumps(st, indent=2) + "\n")

    def edit(x: object) -> None:
        if isinstance(x, dict) and (x.get("statement") == name or (cid != CID and "lock" in x)):   # lite: with the design
            x["at"] = at
        for y in x.values() if isinstance(x, dict) else x if isinstance(x, list) else ():
            edit(y)
    p.edit(edit, cid)
    refresh_head(Workspace(p.tmp / "specmaker").change(cid))
    commit(p, "clock")


def twice(p: Project) -> None:
    """The same file signed twice, the second time by a clock that is an hour behind, in another zone."""
    sprint_signed(p)
    p.write("src/session.py", "x = 7  # AUTH-01.1\n")
    commit(p)
    p.run("sprint-start", CID, "1")
    built(p, code={"src/session.py": "x = 7  # AUTH-01.1\n"})
    sign(p, "sprint", "1")
    restamp(p, "approvals/002-sprint.json", "2026-12-01T21:00:00+05:30")
    link_again(p)
    restamp(p, "approvals/003-sprint.json", "2026-12-01T14:30:00+00:00")


def link_again(p: Project) -> None:
    """After an edit of statement 2 in a test, statement 3 follows it again."""
    f = p.change() / "approvals/003-sprint.json"
    st = json.loads(f.read_text())
    st["prev"] = hashlib.sha256((p.change() / "approvals/002-sprint.json").read_bytes()).hexdigest()
    f.write_text(json.dumps(st, indent=2) + "\n")
    commit(p, "link")


class Order(Case):
    def test_the_number_of_a_statement_gives_the_order_and_not_its_time(self) -> None:
        p = self.project(twice)
        p.run("audit", "--allow-unsigned", "--base", "main")
        p.sh("git branch keep && git checkout -q main && git merge -q --squash feat && git commit -qm squashed")
        self.assertIn("code changed since it was signed: 0", p.run("audit", "--allow-unsigned").stdout)
        p.sh("git checkout -q keep")
        p.write("src/session.py", "x = 1  # AUTH-01.1\n")       # what the later signature replaced
        commit(p)
        self.assertIn("src/session.py: was changed after it was signed", p.run("audit", "--allow-unsigned", "--base", "main~1", ok=False).stdout)


    def test_what_main_got_later_counts(self) -> None:
        p = self.project(start)
        for cid, code, at in (("aaa", "v = 1\n", "2030-01-01T10:00:00+00:00"), ("bbb", "v = 2\n", "2026-12-01T10:00:00+00:00")):
            build(p, cid, begin(p, cid, "src/f.py"), {"src/f.py": code})
            restamp(p, "approvals/001-sprint.json", at, cid)
            p.sh(f"git checkout -q main && git merge -q --no-ff -m {cid} feat && git checkout -q -B feat main")
        p.sh("git checkout -q main")
        self.assertIn("code changed since it was signed: 0", p.run("audit", "--allow-unsigned").stdout)
        p.sh("git checkout -q -b old main~1")
        self.assertIn("this checkout lacks commits of main", p.run("audit", "--allow-unsigned").stdout)


class Mode(Case):
    def test_a_change_goes_on_when_the_project_switches_to_signed(self) -> None:
        def build(p: Project) -> None:
            design_signed(p)
            p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")
        p = self.project(build)
        self.assertEqual(p.state(CID)["mode"], "unsigned")
        add_key(p, "alex")
        run(p, "approvers", "add", "--principal", "alex@example.com", "--name", "Alex Doe", "--key", str(p.tmp / ".git/keys/alex.pub"))
        set_gate_mode(p, "signed")
        commit(p)
        p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")       # a setting goes into a pull request of its own
        run(p, "sprint-start", CID, "1")
        built(p)
        run(p, "ask", CID, "sprint", "1")
        by_hand(p, "yes\na\n")
        out = run(p, "audit", "--base", "main")
        self.assertIn("reached main before the project switched to signed decisions", out)
        run(p, "phase", CID, "retro")

    def test_the_mode_follows_the_first_signature(self) -> None:
        p = self.project(signed_sprint)
        p.edit(lambda st: st.update(mode="unsigned"))
        self.bad("the mode was loosened to unsigned without a signed statement")


class Lost(Case):
    def test_a_statement_that_main_once_had(self) -> None:
        p = self.project(signed_on_main)
        p.sh("git checkout -q main && git rm -qr specmaker/changes docs/design/decisions && mkdir -p specmaker/changes specmaker/archive")
        commit(p)
        self.bad("001-design.json: was on main, and it was changed or lost since", "002-sprint.json: was on main")
        p.sh("git checkout -q next")                            # a branch that is only behind main, or ahead of it
        p.sh("git branch -f main next")
        run(p, "audit")

    def test_a_decision_that_a_branch_took_back(self) -> None:
        p = self.project(sprint_signed)
        p.sh("git revert --no-edit HEAD")
        built(p, code={"src/session.py": "x = 2  # AUTH-01.1\n"})
        sign(p, "sprint", "1")
        commit(p)
        p.run("audit", "--allow-unsigned", "--base", "main")
        p.sh("git checkout -q main && git merge -q --ff-only feat")
        out = p.run("audit", "--allow-unsigned").stdout
        self.assertIn("002-sprint.json: main had another one with this number", out)
        self.assertIn("every decision that is there holds, but 1 that main once had are gone or replaced", out)

    def test_a_statement_lost_after_a_squash(self) -> None:
        p = self.project(merged)
        p.sh(f"git checkout -q main && git rm -q {C}/approvals/002-sprint.json && git commit -qm lost")
        self.assertIn("002-sprint.json: was on main, and it was changed or lost", p.run("audit", "--allow-unsigned", ok=False).stdout)
        p.sh("git revert --no-edit HEAD")
        p.run("audit", "--allow-unsigned")

    def test_a_workspace_that_came_back_is_no_former_one(self) -> None:
        for what in ("specmaker/project.md", "specmaker docs/design"):
            with self.subTest(what):
                p = self.project(merged)
                p.sh(f"git checkout -q main && git rm -qr {what} && git commit -qm gone && git revert --no-edit HEAD")
                p.run("audit", "--allow-unsigned")
                p.sh(f"git rm -q {C}/approvals/002-sprint.json && git commit -qm lost")
                self.assertIn("002-sprint.json: was on main, and it was changed or lost", p.run("audit", "--allow-unsigned", ok=False).stdout)

    def test_a_trial_that_was_thrown_away(self) -> None:
        p = self.project(merged)
        p.sh("git checkout -q main && cp specmaker/project.md .git/ && git rm -qr specmaker docs/design && rm -rf specmaker && git commit -qm gone")
        p.run("init")
        p.sh("cp .git/project.md specmaker/")
        commit(p)
        self.assertIn("removed a former workspace, with 2 statement(s)", p.run("audit", "--allow-unsigned").stdout)
        build(p, "bbb", begin(p, "bbb", "src/b.py"), {"src/b.py": "b\n"})
        p.sh("git rm -qr specmaker && git commit -qm accident && git revert --no-edit HEAD")
        self.assertIn("removed a former workspace, with 2 statement(s)", p.run("audit", "--allow-unsigned").stdout)

    def test_a_former_workspace_is_gone_for_a_reason(self) -> None:
        p = self.project(archived)
        p.sh("git checkout -q main && git merge -q next && git rm -qr specmaker && rm -rf specmaker && git commit -qm gone")
        p.run("init")
        commit(p)
        p.run("audit", "--allow-unsigned")

    def test_one_change_alone_is_compared_with_its_merge(self) -> None:
        p = self.project(sprint_signed)
        p.sh("git checkout -q main && git merge -q --squash feat && echo other >src/session.py && git add . && git commit -qm squashed")
        self.assertIn("src/session.py: was changed when it was merged", p.run("audit", CID, "--allow-unsigned", ok=False).stdout)


class Edited(Case):
    def test_accepted_code_that_the_ledger_does_not_name(self) -> None:
        p = self.project(merged)
        p.edit(lambda st: st["accepted_code"].update({"src/evil.py": {"mode": "100644", "id": "a" * 40, "sha256": None}}))
        commit(p)
        self.assertIn("a person accepted src/evil.py without a signature, and the ledger doesn't", p.run("audit", "--allow-unsigned", ok=False).stdout)

    def test_who_dropped_it_and_why(self) -> None:
        p = self.project(design_signed)
        sign(p, "drop", "--reason", "too slow")
        commit(p)
        p.run("audit", "--allow-unsigned")
        f = next((p.tmp / "specmaker/archive").glob("*/change.json"))
        st = json.loads(f.read_text())
        st["dropped"].update(reason="legal said so")
        f.write_text(json.dumps(st, indent=2) + "\n")
        r = p.record(CID)
        r.write_text(r.read_text().replace("too slow", "legal said so", 1))
        commit(p)
        self.assertIn("its drop doesn't say what approvals/002-drop.json says", p.run("audit", "--allow-unsigned", ok=False).stdout)

    def test_the_ledger_only_grows(self) -> None:
        p = self.project(merged)
        p.run("ledger", CID, "--kind", "note", "a hole was found")
        commit(p)
        p.sh("git branch -f main")
        p.run("ledger", CID, "--kind", "note", "and closed")
        commit(p)
        p.run("audit", "--allow-unsigned", "--base", "main")
        f = p.change() / "ledger.md"
        lines = f.read_text().splitlines(keepends=True)
        f.write_text("".join([*lines[:-2], lines[-1], lines[-2]]))      # a merge put the entry of this branch first
        commit(p)
        p.run("audit", "--allow-unsigned", "--base", "main")
        f.write_text(f.read_text().replace("a hole", "nothing"))
        commit(p)
        self.assertIn("ledger.md: entries of main were changed, moved or lost", p.run("audit", "--allow-unsigned", "--base", "main", ok=False).stdout)

    def test_a_record_with_an_odd_name(self) -> None:
        p = self.project(merged)
        for name in ("Payments.md", "pay_ments.md", "sub/x.md"):
            with self.subTest(name):
                f = p.tmp / "docs/design/decisions" / name
                f.parent.mkdir(exist_ok=True)
                f.write_text(p.record(CID).read_text())
                commit(p)
                self.assertIn(f"decisions/{name}: is no decision record", p.run("audit", "--allow-unsigned", "--base", "main", ok=False).stdout)
                f.unlink()

    def test_every_changed_line_of_the_settings_is_listed(self) -> None:
        p = self.project(merged)
        f = p.tmp / "specmaker/project.md"
        f.write_text("".join(f"line {n}\n" for n in range(12)) + f.read_text().replace("Human gates: unsigned", "Human gates: signed"))
        commit(p)
        self.assertIn("+- Human gates: signed", p.run("audit", "--allow-unsigned", "--base", "main").stdout)

    @staticmethod
    def on_main(p: Project) -> None:
        start(p, branch="")
        begin(p, "aaa", "src/a.py")

    def test_a_signed_new_start_settles_a_lost_one(self) -> None:
        p = self.project(self.on_main)
        self.addCleanup(shutil.rmtree, old := p.tmp.parent / (p.tmp.name + "-old"), ignore_errors=True)
        p.sh(f"git clone -q . {old}")
        p.sh("git commit -q --allow-empty -m x && git checkout -q --orphan fresh && git commit -qm all && git branch -qM main"
             " && git reflog expire --expire=now --all && git gc -q --prune=now")
        self.assertIn("is not in this clone", p.run("audit", "--allow-unsigned", ok=False).stdout)
        sign(p, "baseline", "--reason", "rewritten", cid="aaa")
        commit(p)
        p.run("audit", "--allow-unsigned")
        p.sh(f"git fetch -q {old} main:older")                  # a clone that still has the old commits says the same
        p.run("audit", "--allow-unsigned")

    def test_a_later_start_on_main_itself(self) -> None:
        p = self.project(self.on_main)
        p.run("audit", "--allow-unsigned")
        was = p.state("aaa")["point"]["commit"]
        p.write("src/hidden.py", "x\n")
        commit(p, "hidden")
        head = p.sh("git rev-parse HEAD").strip()
        state, ledger = p.change("aaa") / "change.json", p.change("aaa") / "ledger.md"
        state.write_text(state.read_text().replace(was, head))
        good = ledger.read_text()
        for forged in (good.replace(was, head), good.replace(": [version", f": [start {was} on main] [version").replace(f"[start {was} on main]\n", f"[start {head} on main]\n"),
                       good.replace(f"[start {was} on main]", f"[start {head} on a branch]")):
            self.assertIn(head, forged)
            ledger.write_text(forged)
            commit(p, "forged")
            self.assertIn("the entry itself came to main before or with it", p.run("audit", "--allow-unsigned", ok=False).stdout)


class Files(Case):
    def test_what_is_no_text_is_named(self) -> None:
        p = self.project(merged)
        for f in (p.record(CID), p.tmp / "docs/design/index.md", p.change() / "backlog.md", p.tmp / "specmaker/project.md"):
            with self.subTest(f.name):
                good = f.read_bytes()
                f.write_bytes(good + b"\xff\n")
                commit(p)
                r = p.run("audit", "--allow-unsigned", "--base", "main", ok=False)
                self.assertIn(f"{f.relative_to(p.tmp).as_posix()}: is not UTF-8 text", r.stdout)
                self.assertEqual((r.returncode, r.stderr), (1, ""))
                f.write_bytes(good)
        commit(p)
        p.write("specmaker/old-records.json", "[")
        commit(p)
        self.assertIn("old-records.json: is not valid JSON", p.run("audit", "--allow-unsigned", ok=False).stdout)

    def test_a_file_name_that_is_no_text(self) -> None:
        p = self.project(merged)
        p.sh("printf x > \"$(printf 'caf\\351.md')\"")
        commit(p)
        for more in ((), ("--json",), ("--out", "r.md")):
            self.assertEqual(p.run("audit", "--allow-unsigned", "--base", "main", *more).stderr, "")
        self.assertIn("only inside the project", p.run("audit", "--out", "../r.md", ok=False).stderr)

    def test_a_checkout_that_converts_line_endings(self) -> None:
        p = self.project(signed_on_main)
        self.addCleanup(shutil.rmtree, clone := p.tmp.parent / (p.tmp.name + "-crlf"), ignore_errors=True)
        p.sh(f"git clone -q -c core.autocrlf=true --branch main . {clone}")
        self.assertIn(b"\r\n", (clone / "docs/design/index.md").read_bytes())
        q = Project.__new__(Project)
        q.tmp, q.git = clone, True
        q.sh("mkdir .git/keys && cp " + str(p.tmp / ".git/keys/allowed") + " .git/keys/")
        self.assertIn("PASS", q.run("audit", "--allowed-signers", ".git/keys/allowed").stdout)


if __name__ == "__main__":
    unittest.main()

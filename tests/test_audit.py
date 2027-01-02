"""`audit`: what is signed, what is on main, and that every edit shows (design 6.2 to 6.4, 10).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import shutil
import sys
import unittest
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from signing import add_key
from support import Project, built, commit, ready, set_gate_mode, sign
from test_approvals import CID, C, by_hand, run, signed_sprint
from test_pull_request import archived, design_signed, merged, sprint_signed


def signed_on_main(p: Project) -> None:
    signed_sprint(p)
    p.sh("git checkout -q main && git merge -q --squash feat && git commit -qm squashed && git checkout -qb next")


class Case(unittest.TestCase):
    def project(self, build) -> Project:
        self.p = ready(build)
        self.addCleanup(self.p.cleanup)
        return self.p

    def bad(self, *expect: str, args: tuple = ()) -> None:
        out = run(self.p, "audit", *args, ok=False)
        self.assertNotIn("Traceback", out)
        for text in expect:
            self.assertIn(text, out)


class Signed(Case):
    def test_an_outside_auditor(self) -> None:
        """A fresh clone with the approver list of the organisation."""
        p = self.project(signed_on_main)
        keys = p.tmp / ".git/keys"
        self.addCleanup(shutil.rmtree, clone := p.tmp.parent / (p.tmp.name + "-clone"), ignore_errors=True)
        p.sh(f"git clone -q --branch main . {clone}")
        q = Project.__new__(Project)
        q.tmp, q.git = clone, True
        shutil.copy(keys / "allowed", clone / ".git/theirs")
        out = q.run("audit", "--allowed-signers", ".git/theirs").stdout
        self.assertIn("PASS - 1 change(s), every decision holds", out)
        self.assertIn("001-design.json: design approved by Alex Doe (alex@example.com)", out)
        self.assertIn("ED25519 key; on main since", out)
        (clone / ".git/theirs").write_text((keys / "allowed").read_text().replace((keys / "alex.pub").read_text().split()[1],
                                                                                 (keys / "rogue.pub").read_text().split()[1]))
        self.assertIn("its signature doesn't verify", q.run("audit", "--allowed-signers", ".git/theirs", ok=False).stdout)
        self.assertIn("no such list", q.run("audit", "--allowed-signers", "nowhere", ok=False).stderr)
        q.sh("git fetch -q --depth 1 origin main 2>/dev/null; git rev-parse HEAD^ >.git/shallow")
        self.assertIn("only part of the history", q.run("audit", ok=False).stderr)

    def test_every_edit_shows(self) -> None:
        p = self.project(signed_on_main)
        run(p, "audit")
        p.sh("git config core.autocrlf false")
        state = f"{C}/change.json"

        def text(old: str, new: str) -> Callable[[str], str]:
            return lambda t: t.replace(old, new, 1)

        def field(change: Callable[[dict], object]) -> Callable[[str], str]:
            def edit(t: str) -> str:
                st = json.loads(t)
                change(st)
                return json.dumps(st, indent=2) + "\n"
            return edit

        edits: dict[str, tuple[str, Callable[[str], str]]] = {
            "decision record": (f"docs/design/decisions/{CID}.md", text("Customers", "Nobody")),
            "its header": (f"docs/design/decisions/{CID}.md", text("Alex Doe", "Eve")),
            "gate record": (f"{C}/reviews/sprint-01-gates.json", text("passed", "failed")),
            "verifier report": (f"{C}/reviews/sprint-01-verification.md", text("PASS", "FAIL")),
            "design review": (f"{C}/reviews/accredit-r2-critic.md", text("PASS", "FAIL")),
            "accreditation record": (f"{C}/reviews/design-r2-accreditation.md", lambda t: t + "x"),
            "sprint file": (f"{C}/sprints/sprint-01.md", text("done", "undone")),
            "signer": (f"{C}/approvals/002-sprint.json", text("Alex Doe", "Eve")),
            "sign-off time": (state, field(lambda s: s["sprints"]["1"].update(at="2026-01-01T10:00:00+00:00"))),
            "starting point": (state, field(lambda s: s["point"].update(on_main=True))),
            "settings": (state, field(lambda s: s.update(skip_specs=True))),
            "mode": (state, field(lambda s: s.update(mode="unsigned"))),
            "epic": (state, field(lambda s: s.update(epic="other"))),
            "backlog": (f"{C}/backlog.md", text("Implement idle check", "Do something else")),
            "phase": (state, field(lambda s: s.update(phase="archived"))),
        }
        for name, (file, change) in edits.items():
            with self.subTest(name):
                f = p.tmp / file
                good = f.read_text()
                f.write_text(change(good))
                self.assertNotEqual(f.read_text(), good)
                self.bad()
                if name != "settings" and file != state:
                    f.unlink()
                    self.bad()
                f.write_text(good)
        run(p, "audit")

    def test_a_key_that_ended(self) -> None:
        p = self.project(signed_on_main)
        run(p, "approvers", "end", "--principal", "alex@example.com", "--date", "2026-01-01")
        self.bad("001-design.json: was signed with a key of Alex Doe that ended on 2026-01-01")
        p.sh("git commit -qm 'a pull request' --allow-empty")
        run(p, "audit", "--base", "main")                       # what is on main is not this pull request's to answer for
        p.sh("git branch -f main main~1")
        self.bad("001-design.json: was signed with a key", "002-sprint.json: was signed with a key", args=("--base", "main"))
        listed = p.tmp / ".git/keys/allowed"
        listed.write_text(listed.read_text().replace("2026-01-01", "2999-01-01"))
        run(p, "audit", "--base", "main")

    def test_signing_again_with_a_valid_key_settles_it(self) -> None:
        p = self.project(signed_sprint)
        run(p, "approvers", "end", "--principal", "alex@example.com", "--date", "2026-01-01")
        add_key(p, "sam")
        run(p, "approvers", "add", "--principal", "sam@example.com", "--name", "Sam", "--key", str(p.tmp / ".git/keys/sam.pub"))
        run(p, "set", CID, "appetite", "2")
        run(p, "ask", CID, "design")
        commit(p)
        by_hand(p, who="sam")
        out = run(p, "audit", ok=False)
        problems = out[out.index("## Problems"):out.index("## Listed")]
        self.assertNotIn("001-design", problems)
        self.assertIn("002-sprint", problems)
        self.assertIn("001-design.json: was signed with a key of Alex Doe", out)

    def test_a_mode_loosened_by_hand_before_the_first_signature(self) -> None:
        p = self.project(signed_on_main)
        p.run("new", "sly")
        set_gate_mode(p, "unsigned")
        p.edit(lambda st: st.update(mode="unsigned"), "sly")
        p.run("set", "sly", "kind", "docs")
        self.assertEqual(p.state("sly")["mode"], "unsigned")
        for f in (p.change("sly"), p.change()):
            f.joinpath("approvals").mkdir(exist_ok=True)
        st = json.loads((p.change() / "approvals/001-design.json").read_text())
        st.update(change="sly", change_uid=p.state("sly")["change_uid"], by="", name="Alex Doe", feature="sly")
        st["settings"].update(mode="unsigned")
        (p.change("sly") / "approvals/001-design.json").write_text(json.dumps(st))
        self.bad("sly/approvals/001-design.json: not verifiable")

    def test_an_edited_starting_point(self) -> None:
        p = self.project(design_signed)
        head = p.sh("git rev-parse HEAD").strip()
        p.edit(lambda st: st["point"].update(commit=head))
        self.assertIn("is not on main, so code from before it", p.run("audit", "--allow-unsigned", ok=False).stdout)


class Team(Case):
    def test_doctor_names_what_the_host_must_enforce(self) -> None:
        p = self.project(signed_sprint)
        self.assertNotIn("team mode", run(p, "doctor"))
        add_key(p, "sam")
        run(p, "approvers", "add", "--principal", "sam@example.com", "--name", "Sam", "--key", str(p.tmp / ".git/keys/sam.pub"))
        out = run(p, "doctor")
        self.assertIn("without branch protection and CI, team mode is only a convention", out)
        self.assertTrue(all(host in out for host in ("GitHub", "GitLab", "Azure DevOps")))
        p.sh("git remote add origin git@gitlab.com:x/y.git")
        out = run(p, "doctor")
        self.assertIn("Prevent approval by merge request creator", out)
        self.assertNotIn("Azure DevOps", out)


class OnMain(Case):
    def test_a_merge_that_alters_or_adds_code(self) -> None:
        p = self.project(sprint_signed)
        p.sh("git checkout -q main && git merge -q --squash feat && echo other >src/session.py && echo more >src/more.py"
             " && git add . && git commit -qm squashed")
        out = p.run("audit", "--allow-unsigned", ok=False).stdout
        self.assertIn("src/session.py: was changed when it was merged", out)
        self.assertIn("src/more.py: was changed when it was merged, or merged beside", out)
        p.write("src/session.py", "x = 1  # AUTH-01.1\n")       # as it was signed
        p.sh("git rm -q src/more.py")
        commit(p)
        p.run("audit", "--allow-unsigned")

    def test_code_that_changed_later_is_listed(self) -> None:
        p = self.project(merged)
        p.sh("git checkout -q main && echo 1 >>src/session.py && echo 1 >src/new.py && git add . && git commit -qm later")
        out = p.run("audit", "--allow-unsigned").stdout
        self.assertIn("1 file(s) changed since they were signed and 1 changed without ever being signed", out)
        self.assertIn("code changed since it was signed: 1 - src/session.py", out)
        self.assertIn("): 1 - src/new.py", out)
        found = json.loads(p.run("audit", "--allow-unsigned", "--json").stdout)
        self.assertEqual((found["ok"], found["changed_since_signed"], found["never_signed"]), (True, ["src/session.py"], ["src/new.py"]))
        self.assertGreater(found["older_code"], 0)

    def test_the_report(self) -> None:
        p = self.project(archived)
        said = p.run("audit", CID, "--allow-unsigned", "--out", "report.md").stdout
        self.assertIn("PASS - 1 change(s)", said)
        text = (p.tmp / "report.md").read_text()
        for part in ("Built, full code change", "design approved by Ravi", "D1: Keep last-seen in the session cookie store; decided by Ravi",
                     "sprint-01-verification.md: PASS", "2 of 2 scenario(s) proven", "run again: `python3", "## Not covered", "## Limits",
                     "a push straight to main bypasses CI"):
            self.assertIn(part, text)
        self.assertIn("no active or archived change", p.run("audit", "nope", ok=False).stderr)

    def test_an_archive_folder_is_no_proof(self) -> None:
        p = self.project(design_signed)
        p.sh(f"mkdir -p specmaker/archive && git mv {C} specmaker/archive/2026-01-01-{CID}")
        f = p.tmp / f"specmaker/archive/2026-01-01-{CID}/change.json"
        f.write_text(f.read_text().replace('"phase": "sprint"', '"phase": "archived"'))
        commit(p)
        self.assertIn("the change is archived, but sprint 1 is not signed (it is not started)", p.run("audit", "--allow-unsigned", ok=False).stdout)

    def test_links_and_doubles(self) -> None:
        p = self.project(design_signed)
        p.sh("mkdir -p specmaker/archive && ln -s ../../elsewhere specmaker/archive/x")
        commit(p)
        self.assertIn("specmaker/archive/x: is a link", p.run("audit", "--allow-unsigned", ok=False).stdout)
        p.sh(f"rm specmaker/archive/x && cp -r {C} specmaker/archive/2026-01-01-{CID}")
        commit(p)
        self.assertIn("has the same ID as", p.run("audit", "--allow-unsigned", ok=False).stdout)

    def test_a_rejected_sprint_shows_and_passes(self) -> None:
        p = self.project(design_signed)
        p.run("sprint-start", CID, "1")
        built(p)
        sign(p, "sprint", "1", reject="wrong timeout", wrong="code")
        built(p, code={"src/session.py": "x = 3  # AUTH-01.1\n"})
        sign(p, "sprint", "1")
        out = p.run("audit", "--allow-unsigned", "--base", "main").stdout
        self.assertIn("002-sprint.json: sprint rejected by Ravi", out)
        self.assertIn("reason: wrong timeout", out)
        self.assertIn("003-sprint.json: sprint approved by Ravi", out)


if __name__ == "__main__":
    unittest.main()

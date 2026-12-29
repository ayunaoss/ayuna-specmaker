"""Statements: signing in a terminal, what a signature covers, and edits that must not pass (design 6).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
import forked
from signing import add_key, dialogue, signer, terminal
from support import (
    BACKLOG,
    RETRO,
    Project,
    approved,
    built,
    commit,
    design,
    ready,
    reviews,
    set_gate_mode,
    sign,
    start,
)

from ayuna_specmaker.approvals.signers import Approver, parse_signers
from ayuna_specmaker.asks.common import read_pending
from ayuna_specmaker.asks.rewind import prepare_rewind
from ayuna_specmaker.git.states import Repo
from ayuna_specmaker.model.workspace import Workspace

CID = "session-expiry"
C = f"specmaker/changes/{CID}"


def signed_to_ask(p: Project) -> None:
    """A signed project whose design waits for a decision."""
    start(p)
    set_gate_mode(p, "signed")
    for name in ("alex", "rogue"):
        add_key(p, name)
    run(p, "approvers", "add", "--principal", "alex@example.com", "--name", "Alex Doe", "--key", str(p.tmp / ".git/keys/alex.pub"))
    run(p, "new", CID)
    design(p)
    run(p, "phase", CID, "accredit")
    reviews(p)
    run(p, "phase", CID, "scrum")
    p.write(f"{C}/backlog.md", BACKLOG)
    run(p, "ask", CID, "design")
    commit(p, "ready")


# kills the program before its n-th write
CUT = ("import os, signal, sys; n = [int(sys.argv.pop(1))]; real = os.replace\n"
       "def cut(*a):\n    n[0] -= 1\n    n[0] or os.kill(os.getpid(), signal.SIGKILL)\n    real(*a)\n"
       "os.replace = cut\nfrom ayuna_specmaker.cli.main import main; sys.exit(main(sys.argv[1:]))")


def rewinding(p: Project, to: str) -> None:
    """A rewind waits for its signature: of uncommitted code, or of a sprint that was built and signed."""
    asked_unsigned(p)
    p.run("sign", CID, "--approve", "--by", "Ravi")
    commit(p)
    p.run("phase", CID, "sprint")
    p.run("sprint-start", CID, "1")
    built(p)
    if to == "head":
        p.write("src/session.py", "x = 'not committed'\n")
    else:
        sign(p, "sprint", "1")
    p.run("ask", CID, "rewind", "--to", to, "--reason", "bad")


def asked_unsigned(p: Project) -> None:
    start(p)
    p.run("new", CID)
    design(p)
    p.run("phase", CID, "accredit")
    reviews(p)
    p.run("phase", CID, "scrum")
    p.write(f"{C}/backlog.md", BACKLOG)
    p.run("ask", CID, "design")
    commit(p)


def signed_sprint(p: Project) -> None:
    """The design and sprint 1 are signed."""
    signed_to_ask(p)
    by_hand(p)
    run(p, "phase", CID, "sprint")
    run(p, "sprint-start", CID, "1")
    built(p)
    run(p, "ask", CID, "sprint", "1")
    commit(p)
    by_hand(p, "yes\na\n")


def run(p: Project, *args: str, ok: bool = True, who: str = "alex") -> str:
    r = forked.run(list(args), p.tmp, signer(p, who))
    if (r.returncode == 0) != ok:
        raise AssertionError(f"{args}: {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r.stdout + r.stderr


def by_hand(p: Project, say: str = "a\n", ok: bool = True, who: str = "alex", *more: str) -> str:
    """`sign` as a person: at a terminal, typing the answers. Commits the decision."""
    code, out = terminal(p, signer(p, who), "sign", CID, *more, say=say)
    if (code == 0) != ok:
        raise AssertionError(f"sign: {code}\n{out}")
    commit(p, "decision")
    return out


class Signing(unittest.TestCase):
    def setUp(self) -> None:
        self.p = ready(signed_to_ask)

    def tearDown(self) -> None:
        self.p.cleanup()

    def nothing(self) -> None:
        self.assertIsNone(self.p.state()["approval"])
        self.assertFalse(list(self.p.change().glob("approvals/*")))
        self.assertTrue((self.p.change() / "pending.json").is_file())

    def test_a_person_signs_and_the_record_shows_the_name_only(self) -> None:
        out = by_hand(self.p)
        self.assertIn("You sign as Alex Doe (alex@example.com).", out)
        a = self.p.state()["approval"]
        self.assertEqual((a["status"], a["by"], a["source"]), ("approved", "Alex Doe", "approvals/001-design.json"))
        self.assertFalse((self.p.change() / "pending.json").exists())
        run(self.p, "audit")
        self.assertIn("hardware-backed", run(self.p, "audit", "--require-hardware", ok=False))
        run(self.p, "phase", CID, "sprint")
        head = self.p.record().read_text().split("## 1.")[0]
        self.assertIn("Alex Doe", head)
        self.assertNotIn("@", head)

    def test_an_agent_cannot_sign(self) -> None:
        self.assertIn("in a terminal of their own", run(self.p, "sign", CID, ok=False))
        self.assertIn("without --approve", run(self.p, "sign", CID, "--approve", "--by", "Alex", ok=False))
        self.nothing()

    def test_wrong_key_and_wrong_name_are_refused(self) -> None:
        self.assertIn("not the key of an approver", by_hand(self.p, ok=False, who="rogue"))
        self.assertIn("is not the approver that", by_hand(self.p, "a\n", False, "alex", "--by", "mallory@example.com"))
        self.nothing()

    def test_cancel_and_reject(self) -> None:
        self.assertIn("cancelled", by_hand(self.p, "c\n", ok=False))
        self.nothing()
        by_hand(self.p, "r\nplan\nToo many stories\n")
        s = json.loads((self.p.change() / "approvals/001-design.json").read_text())
        self.assertEqual((s["verdict"], s["wrong"], s["reason"]), ("rejected", "plan", "Too many stories"))
        self.assertEqual(self.p.state()["phase"], "scrum")
        run(self.p, "audit")
        self.assertIn("not approved", run(self.p, "phase", CID, "sprint", ok=False))

    def test_a_failed_signature_leaves_nothing(self) -> None:
        key = self.p.tmp / ".git/keys/alex"
        key.write_text("no key\n")                              # the public half still says whose it is
        self.assertIn("nothing was signed", by_hand(self.p, ok=False))
        self.nothing()

    def test_sign_checks_everything_again(self) -> None:
        self.p.record().write_text(self.p.record().read_text() + "\nmore\n")
        self.assertIn("edited after its last review", by_hand(self.p, ok=False))
        self.nothing()
        self.p.sh("git checkout -q HEAD~1 -- docs 2>/dev/null || git checkout -q HEAD~1 -- docs/design/decisions")
        self.p.write("src/x.py", "x\n")
        self.assertIn("isn't committed: src/x.py", by_hand_no_commit(self.p))

    def test_a_key_that_ended_signs_nothing_and_old_decisions_hold(self) -> None:
        by_hand(self.p)
        run(self.p, "approvers", "end", "--principal", "alex@example.com", "--date", "2026-01-01")
        self.assertIn("ended 2026-01-01", run(self.p, "approvers", "list"))
        self.assertIn("a key of Alex Doe that ended on 2026-01-01, and it was not on main before", run(self.p, "audit", ok=False))
        self.p.sh("git checkout -q main && GIT_COMMITTER_DATE=2025-12-31T10:00:00 git merge -q --no-ff -m merged feat && git checkout -q feat")
        run(self.p, "audit")
        run(self.p, "set", CID, "appetite", "2")
        run(self.p, "ask", CID, "design")
        self.assertIn("ended on 2026-01-01", by_hand(self.p, ok=False))

    def test_a_signature_that_was_cut_off_can_be_repeated(self) -> None:
        """Killed before any of its writes, `sign` leaves nothing that a second one doesn't put right."""
        for n in range(1, 20):
            with self.subTest(n):
                p = ready(asked_unsigned)
                self.addCleanup(p.cleanup)
                r = subprocess.run([sys.executable, "-c", CUT, str(n), "sign", CID, "--approve", "--by", "Ravi"], cwd=p.tmp, capture_output=True, text=True, check=False)
                if r.returncode == 0:
                    break
                self.assertIn("a person runs `sign", p.run("next", CID).stdout.replace("A person", "a person"))
                p.run("sign", CID, "--approve", "--by", "Ravi")
                commit(p)
                p.run("phase", CID, "sprint")
                self.assertEqual(p.sh("git ls-files | grep -c tmp || true").strip(), "0")
                p.run("audit", "--allow-unsigned")
        self.assertGreater(n, 4)

    def test_a_rewind_that_was_cut_off_can_be_repeated(self) -> None:
        """The code is taken back before the signature, so a second `sign` first puts it back."""
        for to in ("head", "sprint:1"):
            whole = None
            for n in range(20):
                with self.subTest(to=to, n=n):
                    p = ready(rewinding, to)
                    self.addCleanup(p.cleanup)
                    r = subprocess.run([sys.executable, "-c", CUT, str(n), "sign", CID, "--approve", "--by", "Ravi"], cwd=p.tmp, capture_output=True, text=True, check=False)
                    if n and r.returncode == 0:
                        break
                    if n:
                        again = p.run("sign", CID, "--approve", "--by", "Ravi", ok=None)
                        self.assertTrue(again.returncode == 0 or "signed already" in again.stderr, again.stdout + again.stderr)
                    commit(p)
                    s = json.loads(max((p.change() / "approvals").glob("*-rewind.json")).read_text())
                    kept = p.sh(f"git show {s['rewind']['backup']}:src/session.py")
                    whole = whole or (s["code"], kept)
                    self.assertEqual((s["code"], kept), whole)
                    self.assertFalse((p.change() / "rewinding.json").exists())
                    p.run("audit", "--allow-unsigned")
                    p.run("next", CID)
            self.assertGreater(n, 5)

    def test_work_done_after_a_rewind_was_cut_off_stays(self) -> None:
        for to in ("head", "sprint:1"):
            with self.subTest(to):
                p = ready(rewinding, to)
                self.addCleanup(p.cleanup)
                f = p.tmp / "src/session.py"
                before = f.read_text()
                subprocess.run([sys.executable, "-c", CUT, "2", "sign", CID, "--approve", "--by", "Ravi"], cwd=p.tmp, capture_output=True, check=False)
                self.assertTrue((p.change() / "rewinding.json").is_file())
                f.parent.mkdir(exist_ok=True)
                f.write_text("mine, and new\n")
                branch = p.sh("git branch --show-current").strip()
                p.sh("git checkout -qb elsewhere")
                self.assertIn(f"it began on {branch}", p.run("sign", CID, "--approve", "--by", "Ravi", ok=False).stderr)
                p.sh(f"git checkout -q {branch}")
                said = p.run("sign", CID, "--approve", "--by", "Ravi", ok=False).stderr
                self.assertIn("src/session.py changed since then and stays as it is now", said)
                self.assertEqual(f.read_text(), "mine, and new\n")
                self.assertEqual(p.sh(f"git show {re.search(r'specmaker-backup/[-/a-z0-9]+', said)[0]}:src/session.py"), before)
                p.run("sign", CID, "--approve", "--by", "Ravi")
                s = json.loads(max((p.change() / "approvals").glob("*-rewind.json")).read_text())
                self.assertEqual(p.sh(f"git show {s['rewind']['backup']}:src/session.py"), "mine, and new\n")

    def test_a_rewind_that_isnt_signed_leaves_what_was_staged(self) -> None:
        for to in ("head", "sprint:1"):
            with self.subTest(to):
                p = ready(rewinding, to)
                self.addCleanup(p.cleanup)
                p.write("src/session.py", "staged\n")
                p.write("src/more.py", "new\n")
                p.sh("git add src")
                p.write("src/session.py", "staged and more\n")
                state = "git status --porcelain; git ls-files -s; git rev-parse HEAD; cat src/*.py"
                before = p.sh(state)
                c = Workspace(p.tmp / "specmaker").change(CID)
                ask, repo = read_pending(c), Repo(c.ws)
                rewind = prepare_rewind(c, ask, repo)
                rewind.act()
                self.assertNotEqual(p.sh("git status --porcelain; git rev-parse HEAD; ls src || true"), before)
                rewind.undo()
                self.assertEqual(p.sh(state), before)

    def test_a_rewind_when_a_deletion_is_staged(self) -> None:
        p = ready(rewinding, "sprint:1")
        self.addCleanup(p.cleanup)
        p.sh("git rm -q --cached src/session.py && rm src/session.py")
        (p.change() / "pending.json").unlink()
        p.run("ask", CID, "rewind", "--to", "sprint:1", "--reason", "x")
        p.run("sign", CID, "--approve", "--by", "Ravi")
        commit(p)
        p.run("audit", "--allow-unsigned")
        self.assertEqual(p.sh("git ls-files src tests/test_session.py"), "")

    def test_a_clone_inside_the_project_is_named_before_anything_happens(self) -> None:
        p = ready(rewinding, "head")
        self.addCleanup(p.cleanup)
        p.sh("git init -q tool && cd tool && git -c user.name=x -c user.email=x@example.com commit -q --allow-empty -m a")
        (p.change() / "pending.json").unlink()
        self.assertIn("tool is a submodule or a clone inside this project", p.run("ask", CID, "rewind", "--to", "head", "--reason", "x", ok=False).stdout)
        self.assertEqual(p.sh("cat src/session.py"), "x = 'not committed'\n")

    def test_a_decision_that_a_merge_brings_is_never_cleared_away(self) -> None:
        p = ready(asked_unsigned)
        self.addCleanup(p.cleanup)
        p.sh("git checkout -qb theirs")
        p.run("sign", CID, "--approve", "--by", "Ravi")
        commit(p)
        p.sh("git checkout -q - && git checkout -qb mine")
        p.run("set", CID, "title", "Another title")
        commit(p)
        p.sh("git merge -q theirs || true; git checkout -q --ours specmaker docs; git add -A")
        f = p.change() / "approvals/001-design.json"
        self.assertTrue(f.is_file())
        self.assertNotIn("interrupted", p.run("next", CID, ok=None).stdout)
        p.run("sign", CID, "--approve", "--by", "Ravi", ok=None)
        self.assertTrue(f.is_file())
        p.sh("rm .git/MERGE_HEAD")                                                       # their branch still holds it
        p.run("sign", CID, "--approve", "--by", "Ravi", ok=None)
        self.assertTrue(f.is_file())

    def test_another_file_beside_the_statements_ends_no_question(self) -> None:
        p = ready(asked_unsigned)
        self.addCleanup(p.cleanup)
        p.write(f"{C}/approvals/.DS_Store", "x")
        self.assertNotIn("signed already", p.run("sign", CID, "--approve", "--by", "Ravi", ok=None).stderr)
        self.assertTrue((p.change() / "pending.json").is_file() or (p.change() / "approvals/001-design.json").is_file())

    def test_half_a_statement_is_never_committed(self) -> None:
        """What an older program left when its terminal was closed at the passphrase."""
        f = self.p.write(C + "/approvals/001-design.json", "{}\n")
        self.assertIn("A person runs `sign", run(self.p, "next", CID))
        self.assertIn("a signature was interrupted", run(self.p, "ask", CID, "design", ok=False))
        self.assertIn("cleared away", by_hand(self.p))
        self.assertGreater(f.stat().st_size, 100)
        commit(self.p)
        run(self.p, "phase", CID, "sprint")
        run(self.p, "audit")

    def test_a_key_that_specmaker_made_signs_with_its_passphrase(self) -> None:
        home = self.p.tmp / ".git/home"
        home.mkdir()
        env = {k: v for k, v in signer(self.p).items() if k != "SPECMAKER_SIGNING_KEY" and not k.startswith("SSH_")} | {"HOME": str(home)}
        code, out = dialogue(self.p, env, "approvers", "add", "--name", "Sam Lee", "--principal", "sam@example.com",
                             answers=[("security key", "n"), ("Enter passphrase", "correct horse"), ("same passphrase", "correct horse")])
        self.assertEqual(code, 0, out)
        code, out = dialogue(self.p, env, "sign", CID, answers=[("[c]ancel?", "a"), ("Enter passphrase", "correct horse")])
        self.assertEqual(code, 0, out)
        page = (Path(__file__).resolve().parent.parent / "docs/first-change.md").read_text()
        asked = "You sign as Alex Chen (alex@example.com).\n[a]pprove, [r]eject or [c]ancel?"
        self.assertIn(asked, page)
        self.assertIn(asked.replace("Alex Chen (alex", "Sam Lee (sam"), out)
        self.assertNotIn("correct horse", out)
        commit(self.p)
        run(self.p, "phase", CID, "sprint")                     # the signature holds

    def test_the_approver_list(self) -> None:
        f = self.p.tmp / ".git/keys/allowed"
        pub = (self.p.tmp / ".git/keys/alex.pub").read_text().split()[1]
        self.assertEqual(parse_signers(f), [Approver("alex@example.com", "ssh-ed25519", pub, "Alex Doe")])
        add = ("approvers", "add", "--key", str(self.p.tmp / ".git/keys/alex.pub"), "--principal", "alex@example.com")
        for bad in ("alex@example.com", 'A "B"', " "):
            self.assertIn("--name is the name", run(self.p, *add, "--name", bad, ok=False))
        run(self.p, *add, "--name", "Alexandra Doe")            # a new name replaces the line
        self.assertEqual([x.name for x in parse_signers(f)], ["Alexandra Doe"])
        run(self.p, *add[:5], "ax@example.com", "--name", "Alex")
        self.assertIn("belongs to several approvers", by_hand(self.p, ok=False))
        by_hand(self.p, "a\n", True, "alex", "--by", "ax@example.com")
        self.assertIn("has no passphrase", run(self.p, "doctor"))
        self.assertIn("a person, not the agent, protects it", run(self.p, "approvers", "check"))

    def test_mode(self) -> None:
        self.assertIn("ask " + CID + " mode unsigned", run(self.p, "set", CID, "mode", "unsigned", ok=False))
        self.assertIn("stricter one applies", run(self.p, "ask", CID, "mode", "unsigned", "--reason", "trial", ok=False))
        set_gate_mode(self.p, "unsigned")
        self.assertIn("decisions: signed", run(self.p, "status", CID))          # editing the file loosens nothing
        run(self.p, "ask", CID, "mode", "unsigned", "--reason", "trial")
        commit(self.p)
        by_hand(self.p)
        self.assertIn("decisions: unsigned", run(self.p, "status", CID))
        run(self.p, "ask", CID, "design")
        commit(self.p)
        run(self.p, "sign", CID, "--approve", "--by", "Alex")
        run(self.p, "audit", "--allow-unsigned")
        self.assertIn("002-design.json: not verifiable: design approved by Alex is unsigned", run(self.p, "audit", ok=False))
        self.p.edit(lambda st: st.update(mode="signed"))
        self.assertIn("002-design.json: it is not signed", run(self.p, "audit", "--allow-unsigned", ok=False))


def by_hand_no_commit(p: Project) -> str:
    return terminal(p, signer(p), "sign", CID, say="a\n")[1]


class Forgeries(unittest.TestCase):
    """Whatever is edited after a signature is found."""

    def setUp(self) -> None:
        self.p = ready(signed_sprint)

    def tearDown(self) -> None:
        self.p.cleanup()

    def bad(self, *expect: str) -> None:
        out = run(self.p, "audit", ok=False)
        for text in expect:
            self.assertIn(text, out)
        self.assertNotIn("Traceback", out)

    def test_the_sprint_statement_has_what_the_design_asks(self) -> None:
        run(self.p, "audit")
        s = json.loads((self.p.change() / "approvals/002-sprint.json").read_text())
        self.assertEqual(s["sprint"]["code_read"], ["S1 (M)"])
        self.assertEqual(s["sprint"]["scenarios"], {"AUTH-01.1": "passed", "AUTH-01.2": "passed"})
        self.assertEqual(sorted(s["code"]), ["src/session.py", "tests/test_session.py"])
        self.assertEqual(sorted(s["code"]["src/session.py"]), ["id", "mode", "sha256"])
        self.assertEqual(set(s["files"]), {"sprints/sprint-01.md", "reviews/sprint-01-gates.json", "reviews/sprint-01-trace.md",
                                          "reviews/sprint-01-verification.md", "reviews/instructions/sprint-01-verification.md"})
        self.assertEqual((s["seq"], s["line"], s["name"], s["by"]), (2, "1.0", "Alex Doe", "alex@example.com"))
        first = json.loads((self.p.change() / "approvals/001-design.json").read_text())
        self.assertTrue({"reviews/design-r2.json", "reviews/design-r2-changes.md", "reviews/design-r2-accreditation.md",
                         "reviews/accredit-r2-critic.md", "reviews/accredit-r1-challenger.md"} <= set(first["files"]))
        self.assertTrue(any("results.xml" in g for g in first["design"]["gates"]))

    def test_every_field_of_change_json_that_a_statement_holds(self) -> None:
        other = {"mode": "100644", "id": "0" * 40, "sha256": None}
        good = self.p.state()
        for name, change in {
                "lock": lambda st: st["approval"]["lock"].update(record="0" * 64),
                "base": lambda st: st["approval"]["base"].update(x="y"),
                "requirements": lambda st: st["approval"]["requirements"].update({"AUTH-01": "0"}),
                "plan": lambda st: st["approval"].update(plan="0"),
                "early": lambda st: st["approval"]["early"].update(x=other),
                "appetite": lambda st: st["approval"].update(appetite=9),
                "by": lambda st: st["approval"].update(by="Someone"),
                "track": lambda st: st.update(track="lite"),
                "skip_specs": lambda st: st.update(skip_specs=True),
                "kind": lambda st: st.update(kind="docs"),
                "the approval of the design is gone": lambda st: st.update(approval=None),
                "only a lite change is agreed": lambda st: st["approval"].update(status="agreed"),
                "starting point differs": lambda st: st["point"].update(on_main=True),
                "run": lambda st: st["sprints"]["1"].update(run=2),
                "stories": lambda st: st["sprints"]["1"].update(stories=[]),
                "its last statement is": lambda st: st["sprints"]["1"].update(statement=None),
                "its last statement doesn't exist": lambda st: st["sprints"].update({"2": st["sprints"]["1"]}),
                "without a signed statement": lambda st: st.update(mode="unsigned"),
                "names no decided request": lambda st: st["amendments"].append(
                    {"at": "x", "origin": "sprint", "to": "propose", "reason": "x", "requirements": {}}),
                "which is no valid statement": lambda st: st["rewinds"].append(
                    {"to": "head", "sprint": None, "by": "x", "at": "x", "backup": "x", "statement": "approvals/002-sprint.json"}),
        }.items():
            with self.subTest(name):
                self.p.edit(lambda st, change=change: (st.clear(), st.update(json.loads(json.dumps(good))), change(st)))
                self.bad(name)

    def test_evidence_and_ledger_never_change(self) -> None:
        for name in ("reviews/accredit-r2-critic.md", "reviews/sprint-01-gates.json", "sprints/sprint-01.md"):
            with self.subTest(name):
                f = self.p.change() / name
                good = f.read_bytes()
                f.write_bytes(good + b"\n")
                self.bad(f"{name} was changed after")
                f.unlink()
                self.bad(f"{name} was deleted after")
                f.write_bytes(good)
        run(self.p, "ledger", CID, "one")
        run(self.p, "audit")
        by = self.p.change() / "ledger.md"
        run(self.p, "set", CID, "appetite", "2")
        run(self.p, "ask", CID, "design")
        commit(self.p)
        by_hand(self.p)
        by.write_text(by.read_text().replace(": one", ": two"))
        self.bad("ledger.md was edited above what approvals/003-design.json covers")

    def test_statements_are_fixed_in_their_place(self) -> None:
        folder = self.p.change() / "approvals"
        first = folder / "001-design.json"
        good = first.read_text()
        first.write_text(good.replace('"Alex Doe"', '"Eve"'))
        self.bad("001-design.json: its signature doesn't verify", "002-sprint.json: its link to the previous statement is wrong")
        self.assertIn("APPROVAL PROBLEM", run(self.p, "status"))
        self.assertIn("doesn't verify", run(self.p, "phase", CID, "retro", ok=False))
        self.assertIn("the pull request check looks at commits", run(self.p, "audit", "--base", "main", ok=False))
        first.write_text("{}")
        self.bad("001-design.json: format")
        first.write_text(good)
        run(self.p, "audit")
        (folder / "002-sprint.json.sig").unlink()
        self.bad("002-sprint.json: its signature doesn't verify")
        self.p.sh("git checkout -q -- .")
        (folder / "notes.txt").write_text("x")
        self.bad("unexpected file approvals/notes.txt")
        (folder / "notes.txt").unlink()
        for x in ("001-design.json", "001-design.json.sig"):
            (folder / x).unlink()
        self.bad("001 is missing")

    def test_another_key_or_change_or_repository(self) -> None:
        folder = self.p.change() / "approvals"
        (folder / "002-sprint.json.sig").unlink()
        subprocess.run(["ssh-keygen", "-q", "-Y", "sign", "-f", str(self.p.tmp / ".git/keys/rogue"), "-n", "specmaker",
                        str(folder / "002-sprint.json")], check=True, capture_output=True)
        self.bad("002-sprint.json: its signature doesn't verify")
        self.p.sh("git checkout -q -- .")
        run(self.p, "new", "other", "--track", "lite")
        shutil.copytree(folder, self.p.change("other") / "approvals")
        self.assertIn("001-design.json: its change is wrong", run(self.p, "audit", "other", ok=False))
        self.p.sh("rm -rf specmaker/changes/other && git checkout -q --orphan fresh && git commit -qm fresh")
        self.bad("its repository is wrong")

    def test_without_a_list_of_approvers_nothing_holds(self) -> None:
        (self.p.tmp / ".git/keys/allowed").rename(self.p.tmp / ".git/keys/gone")
        self.bad("there is no list of approvers")

    def test_archived_changes_count_too(self) -> None:
        run(self.p, "phase", CID, "retro")
        self.p.write(f"{C}/retro.md", RETRO)
        commit(self.p)
        run(self.p, "archive", CID)
        run(self.p, "audit")
        f = next((self.p.tmp / "specmaker/archive").glob(f"*-{CID}")) / "reviews/sprint-01-gates.json"
        f.write_text("{}")
        self.bad("session-expiry: approvals: reviews/sprint-01-gates.json was changed")
        self.assertIn("no active or archived change", run(self.p, "audit", "nope", ok=False))


class Unsigned(unittest.TestCase):
    def setUp(self) -> None:
        self.p = ready(unsigned_design)

    def tearDown(self) -> None:
        self.p.cleanup()

    def test_answers_come_from_the_chat(self) -> None:
        p = self.p
        self.assertIn("--approve or --reject", p.run("sign", CID, "--by", "Ravi", ok=False).stderr)
        self.assertIn("nothing waits", p.run("sign", CID, "--approve", "--by", "Ravi", ok=False).stderr)
        p.run("sprint-start", CID, "1")
        built(p)
        p.run("ask", CID, "sprint", "1")
        commit(p)
        self.assertIn("read the code of S1 (M)", p.run("sign", CID, "--approve", "--by", "Ravi", ok=False).stderr)
        self.assertIn("--wrong code|design", p.run("sign", CID, "--reject", "no", "--by", "Ravi", ok=False).stderr)
        self.assertIn("unsigned, so nothing proves", p.run("status", CID).stdout)

    def test_nothing_goes_on_before_the_decision_is_committed(self) -> None:
        p = self.p
        p.run("cr", "add", CID, "--title", "t", "--by", "PM")
        p.run("ask", CID, "request", "CR-001", "--outcome", "reject", "--reason", "no")
        p.run("sign", CID, "--approve", "--by", "Ravi")
        for args in (("sprint-start", CID, "1"), ("ask", CID, "design"), ("phase", CID, "retro")):
            r = p.run(*args, ok=False)
            self.assertIn("commit", r.stdout + r.stderr, args)
        self.assertIn("Commit the last decision", p.run("status", CID).stdout)
        commit(p)
        p.run("sprint-start", CID, "1")

    def test_the_mode_can_get_stricter_only_before_the_first_decision(self) -> None:
        p = self.p
        self.assertIn("write 'Human gates: signed' into project.md", p.run("set", CID, "mode", "signed", ok=False).stderr)
        p.run("new", "other")
        p.run("set", "other", "mode", "signed")
        self.assertEqual(p.state("other")["mode"], "signed")
        set_gate_mode(p, "signed")
        p.run("audit", "--allow-unsigned")                                         # what was decided before stays valid
        self.assertIn("in a terminal", p.run("sign", CID, ok=False).stderr)

    def test_a_statement_of_another_line_or_with_an_unknown_field(self) -> None:
        f = self.p.change() / "approvals/001-design.json"
        good = json.loads(f.read_text())
        for change, why in (({"line": "2.0"}, "belongs to version line 2.0"), ({"extra": 1}, "extra"), ({"seq": "1"}, "seq"),
                            ({"design": None}, "needs design")):
            f.write_text(json.dumps({**good, **change}))
            self.assertIn(why, self.p.run("audit", "--allow-unsigned", ok=False).stdout)


def unsigned_design(p: Project) -> None:
    start(p)
    p.run("new", CID)
    approved(p)


class Requests(unittest.TestCase):
    def test_the_status_follows_the_decision(self) -> None:
        p = ready(unsigned_design)
        self.addCleanup(p.cleanup)
        for t in ("a", "b"):
            p.run("cr", "add", CID, "--title", t, "--by", "PM")
        sign(p, "request", "CR-001", "--outcome", "reject", "--reason", "r")
        p.run("audit", "--allow-unsigned")
        good = p.state()
        for change, why in (
                (lambda st: st["requests"]["CR-001"].update(status="applied"), "CR-001 is 'applied', which doesn't follow"),
                (lambda st: st["requests"]["CR-002"].update(status="rejected"), "CR-002 is 'rejected', and no statement decides that"),
                (lambda st: st["requests"]["CR-001"]["decision"].update(outcome="amend"), "the decision on CR-001 differs"),
                (lambda st: st["requests"].pop("CR-001"), "CR-001 is gone")):
            p.edit(lambda st, change=change: (st.clear(), st.update(json.loads(json.dumps(good))), change(st)))
            self.assertIn(why, p.run("audit", "--allow-unsigned", ok=False).stdout)


if __name__ == "__main__":
    unittest.main()

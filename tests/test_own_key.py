"""`approvers add` without options, and the same offer at the end of `init`: a person gets a signing key by answering
questions (design 6.2).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
import forked
from signing import dialogue
from support import Project

from ayuna_specmaker.approvals.signers import parse_signers

WORDS = "correct horse"
WHO = [("Your name", "Alex Doe"), ("Your e-mail", "alex@example.com")]
NEW = [("security key", "n"), ("Enter passphrase", WORDS), ("same passphrase", WORDS)]


class OwnKey(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project()
        self.addCleanup(self.p.cleanup)
        self.home = self.p.tmp / ".git/home"
        self.home.mkdir(parents=True)
        self.ssh, self.list = self.home / ".ssh", self.home / "allowed"
        self.key = self.ssh / "specmaker_ed25519"
        drop = ("SPECMAKER_", "SSH_", "GIT_")
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith(drop) and k != "DISPLAY"}, "HOME": str(self.home),
                    "XDG_CONFIG_HOME": str(self.home / ".config"), "GIT_CONFIG_GLOBAL": "/dev/null", "SPECMAKER_ALLOWED_SIGNERS": str(self.list)}

    def add(self, answers: list[tuple[str, str]], *more: str, code: int = 0) -> str:
        got, out = dialogue(self.p, self.env, "approvers", "add", *more, answers=answers)
        self.assertEqual(got, code, out)
        return out

    def other_key(self, passphrase: str, name: str = "id_ed25519") -> Path:
        self.ssh.mkdir(mode=0o700, exist_ok=True)
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", passphrase, "-f", str(self.ssh / name)], check=True)
        return self.ssh / name

    def opens(self, key: Path, passphrase: str) -> bool:
        return subprocess.run(["ssh-keygen", "-y", "-P", passphrase, "-f", str(key)], capture_output=True, check=False).returncode == 0

    def test_a_new_key_is_made_registered_and_found_by_sign(self) -> None:
        out = self.add(WHO + NEW)
        self.assertNotIn(WORDS, out)
        self.assertTrue(self.opens(self.key, WORDS))
        self.assertFalse(self.opens(self.key, ""))
        self.assertEqual((self.key.stat().st_mode & 0o777, self.ssh.stat().st_mode & 0o777), (0o600, 0o700))
        [a] = parse_signers(self.list)
        self.assertEqual((a.id, a.name, a.key), ("alex@example.com", "Alex Doe", Path(f"{self.key}.pub").read_text().split()[1]))
        r = subprocess.run([sys.executable, "-c", "from ayuna_specmaker.approvals.signers import who_signs; print(who_signs(None, '2026-01-01')[1])"],
                           env=self.env, capture_output=True, text=True, check=True)
        self.assertEqual(r.stdout.strip(), str(self.key))
        before = self.key.read_bytes()
        self.assertIn("already present", self.add(WHO))         # again: the same key, and nothing new
        self.assertEqual(self.key.read_bytes(), before)

    def test_an_empty_passphrase_leaves_nothing(self) -> None:
        out = self.add([*WHO, ("security key", "n"), ("Enter passphrase", ""), ("same passphrase", "")], code=2)
        self.assertIn("so it was not kept", out)
        self.assertEqual((list(self.ssh.iterdir()), self.list.exists()), ([], False))

    def test_a_good_key_is_offered_and_a_weak_one_is_not(self) -> None:
        weak = self.other_key("")
        self.assertIn(f"{weak} has no passphrase", self.add(WHO + NEW))
        self.key.unlink()
        Path(f"{self.key}.pub").unlink()
        for f in (weak, Path(f"{weak}.pub")):
            f.unlink()
        good = self.other_key(WORDS)
        self.add([*WHO, ("sign with it?", "y"), ("Enter passphrase", WORDS)])
        self.assertFalse(self.key.exists())
        self.assertIn(Path(f"{good}.pub").read_text().split()[1], [a.key for a in parse_signers(self.list)])
        self.add([*WHO, ("sign with it?", "n"), *NEW])
        self.assertTrue(self.key.is_file())

    def test_a_key_that_someone_else_put_there_is_not_taken(self) -> None:
        self.other_key("the agent knows it", self.key.name)
        self.assertIn("move it away", self.add([*WHO, ("Did you make it", "n")], code=2))
        self.assertIn("was not opened", self.add([*WHO, ("Did you make it", "y"), ("Enter passphrase", WORDS)], code=2))
        for f in (self.key, Path(f"{self.key}.pub")):
            f.unlink()
        good, foreign = self.other_key(WORDS), self.other_key("x-x-x-x", "foreign")
        Path(f"{good}.pub").write_text(Path(f"{foreign}.pub").read_text())
        self.assertIn("belongs to another key", self.add([*WHO, ("Did you make it", "y"), ("Enter passphrase", WORDS)], code=2))
        self.assertFalse(self.list.exists())

    def test_a_planted_public_key_that_claims_hardware_is_not_taken(self) -> None:
        key = self.other_key("")
        Path(f"{key}.pub").write_text("sk-ssh-ed25519@openssh.com AAAAGnNrLXNzaC1lZDI1NTE5QG9wZW5zc2guY29tAAAAIA== planted\n")
        self.assertIn("belongs to another key", self.add([*WHO, ("(on hardware). Did you make it", "y")], code=2))
        self.assertFalse(self.list.exists())

    def test_a_key_with_two_names_ends_only_with_both(self) -> None:
        self.add(WHO + NEW)
        named = ["approvers", "add", "--name", "Alex", "--key", f"{self.key}.pub", "--principal"]
        forked.run([*named, "new@example.com"], self.p.tmp, self.env)
        forked.run(["approvers", "end", "--principal", "alex@example.com", "--date", "2026-01-01"], self.p.tmp, self.env)
        self.assertNotIn("signing key", dialogue(self.p, self.env, "init", "--repository", "none yet", answers=[])[1])
        self.assertIn("already present", forked.run([*named, "new@example.com"], self.p.tmp, self.env).stdout)
        self.assertIn("isn't registered again", forked.run([*named, "alex@example.com"], self.p.tmp, self.env).stderr)

    def test_a_key_without_its_public_part_asks_for_nothing(self) -> None:
        Path(f"{self.other_key(WORDS)}.pub").unlink()
        self.list.write_text("# nobody yet\n")
        out = self.add(WHO + NEW)
        self.assertEqual(out.count("Enter passphrase"), 1, out)
        self.assertIn("has no public part beside it", out)

    def test_a_file_name_does_not_make_a_key_a_hardware_key(self) -> None:
        self.env["SPECMAKER_SIGNING_KEY"] = str(self.other_key("", "work_sketch"))
        self.assertIn("has no passphrase", self.add(WHO, code=2))
        self.assertIn("has no passphrase", forked.run(["doctor"], self.p.tmp, self.env | {"SPECMAKER_ALLOWED_SIGNERS": str(self.other_list())}).stdout)

    def other_list(self) -> Path:
        self.p.sh("mkdir -p specmaker")
        forked.run(["init", "--repository", "none yet"], self.p.tmp, self.env)
        forked.run(["approvers", "add", "--principal", "a@example.com", "--name", "A", "--key", str(self.ssh / "work_sketch.pub")], self.p.tmp, self.env)
        return self.list

    def test_a_key_in_the_ssh_agent_is_not_offered(self) -> None:
        key = self.other_key(WORDS)
        ask = self.home / "ask"
        ask.write_text(f"#!/bin/sh\necho '{WORDS}'\n")
        ask.chmod(0o700)
        with tempfile.TemporaryDirectory(prefix="sm-") as d:        # a socket's path must be short
            env = self.env | {"SSH_AUTH_SOCK": f"{d}/s", "SSH_ASKPASS": str(ask), "SSH_ASKPASS_REQUIRE": "force"}
            agent = subprocess.Popen(["ssh-agent", "-D", "-a", f"{d}/s"], env=env, stdout=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    if Path(f"{d}/s").exists():
                        break
                    time.sleep(0.05)
                subprocess.run(["ssh-add", str(key)], env=env, stdin=subprocess.DEVNULL, capture_output=True, check=True)
                self.env["SSH_AUTH_SOCK"] = f"{d}/s"
                self.assertIn("is loaded in your SSH agent", self.add(WHO + NEW))
            finally:
                agent.terminate()
                agent.wait(timeout=10)

    def test_git_proposes_the_name_and_wrong_answers_are_asked_again(self) -> None:
        self.p.sh("git config user.name 'Sam Lee' && git config user.email sam@example.com")
        self.add([("[Sam Lee]", "sam@example.com"), ("without an e-mail", ""), ("[sam@example.com]", ""), *NEW])
        self.assertEqual([(a.id, a.name) for a in parse_signers(self.list)], [("sam@example.com", "Sam Lee")])

    def test_an_ended_key_is_not_brought_back(self) -> None:
        self.add(WHO + NEW)
        forked.run(["approvers", "end", "--principal", "alex@example.com", "--date", "2026-01-01"], self.p.tmp, self.env)
        self.assertIn("has ended in the list of approvers", self.add(WHO, code=2))
        self.assertEqual([a.ended for a in parse_signers(self.list)], ["2026-01-01"])
        named = ("approvers", "add", "--principal", "alex@example.com", "--name", "Alex", "--key", f"{self.key}.pub")
        self.assertIn("isn't registered again", forked.run(list(named), self.p.tmp, self.env).stderr)
        self.p.sh("mkdir .git/home/.ssh/old && mv .git/home/.ssh/specmaker_ed25519* .git/home/.ssh/old/")      # as project.md says
        self.add(WHO + NEW)
        self.assertEqual([a.ended for a in parse_signers(self.list)], ["2026-01-01", ""])

    def test_an_end_date_in_the_future_stays(self) -> None:
        self.add(WHO + NEW)
        forked.run(["approvers", "end", "--principal", "alex@example.com", "--date", "2099-01-01"], self.p.tmp, self.env)
        self.add([("Your name", "Alexandra Doe"), WHO[1]])
        self.assertEqual([(a.name, a.ended) for a in parse_signers(self.list)], [("Alexandra Doe", "2099-01-01")])

    def test_a_key_named_in_the_environment_is_the_one_sign_uses(self) -> None:
        self.env["SPECMAKER_SIGNING_KEY"] = str(self.other_key(""))
        self.assertIn("unset it", self.add(WHO, code=2))
        self.env["SPECMAKER_SIGNING_KEY"] = str(self.other_key(WORDS, "mine"))
        self.assertIn("unset it", self.add([*WHO, ("sign with it?", "n")], code=2))
        self.assertFalse(self.key.exists())

    def test_no_key_is_overwritten(self) -> None:
        self.ssh.mkdir()
        Path(f"{self.key}.pub").write_text("someone's\n")
        self.assertIn("overwrites no key", self.add([*WHO, ("security key", "n")], code=2))
        self.assertEqual(Path(f"{self.key}.pub").read_text(), "someone's\n")

    def test_without_a_terminal_nothing_is_asked(self) -> None:
        r = forked.run(["approvers", "add"], self.p.tmp, self.env)
        self.assertEqual(r.returncode, 3)
        self.assertIn("terminal of their own", r.stdout + r.stderr)
        self.assertFalse(self.ssh.exists())

    def test_a_security_key_that_does_not_answer(self) -> None:
        self.env["SSH_SK_PROVIDER"] = "/nonexistent"
        self.assertIn("answer no to the question about it", self.add([*WHO, ("security key", "y")], code=2))
        self.assertFalse(self.list.exists())

    def test_init_offers_it_last(self) -> None:
        code, out = dialogue(self.p, self.env, "init", "--repository", "none yet", answers=[("Set up your signing key now?", "y"), *WHO, *NEW])
        self.assertEqual(code, 0, out)
        self.assertLess(out.index("workspace ready"), out.index("Set up your signing key"))
        self.assertEqual(len(parse_signers(self.list)), 1)
        self.assertNotIn("signing key now", dialogue(self.p, self.env, "init", "--repository", "none yet", answers=[])[1])

    def test_your_first_change_shows_what_init_prints(self) -> None:
        """docs/first-change.md is the first thing a newcomer compares with the screen."""
        self.env["SPECMAKER_ALLOWED_SIGNERS"] = str(self.home / ".config/specmaker/allowed_signers")
        self.p.sh("git config user.name 'Alex Chen' && git config user.email alex@example.com")
        out = dialogue(self.p, self.env, "init", "--tools", "claude",
                       answers=[("none yet", "https://git.example.com/acme/my-project.git"), ("[y/N]", "y"), ("signing key now?", "y"), ("[Alex Chen]", ""), ("[alex@example.com]", ""), *NEW])[1]
        shown = [ln.rstrip() for ln in out.replace(str(self.home), "~").replace(str(self.p.tmp.resolve()), "~/my-project").splitlines()]
        page = (Path(__file__).resolve().parent.parent / "docs/first-change.md").read_text()
        blocks = [b for b in re.findall(r"```text\n(.*?)```", page, re.DOTALL) if b.startswith(("URL of", "Your decisions"))]
        self.assertEqual(len(blocks), 2)
        for b in blocks:
            rest = iter(shown)
            self.assertEqual([ln for ln in map(str.rstrip, b.splitlines()) if ln != "..." and ln not in rest], [])

    def test_init_offers_it_to_a_second_person(self) -> None:
        other = Path(f"{self.other_key(WORDS, 'colleague')}.pub")
        forked.run(["approvers", "add", "--principal", "kim@example.com", "--name", "Kim", "--key", str(other)], self.p.tmp, self.env)
        code, out = dialogue(self.p, self.env, "init", "--repository", "none yet", answers=[("Set up your signing key now?", "y"), *WHO, *NEW])
        self.assertEqual(code, 0, out)
        self.assertEqual([a.id for a in parse_signers(self.list)], ["kim@example.com", "alex@example.com"])

    def test_init_takes_no_for_an_answer(self) -> None:
        code, out = dialogue(self.p, self.env, "init", "--repository", "none yet", answers=[("Set up your signing key now?", "n")])
        self.assertEqual(code, 0, out)
        self.assertIn("specmaker approvers add", out)
        self.assertFalse(self.ssh.exists())
        code, out = dialogue(self.p, self.env, "init", "--repository", "none yet", answers=[("Set up your signing key now?", "\x03")])
        self.assertEqual((code, "Traceback" in out), (0, False), out)
        self.assertIn("next: each approver", forked.run(["init", "--repository", "none yet"], self.p.tmp, self.env).stdout)     # and without a terminal


if __name__ == "__main__":
    unittest.main()

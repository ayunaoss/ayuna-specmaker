"""Test support for signed mode: keys, and a person at a terminal of their own. Not a test module."""

from __future__ import annotations

import os
import subprocess

from support import SPECMAKER, Project


def add_key(p: Project, name: str, passphrase: str = "") -> None:
    keys = p.tmp / ".git" / "keys"      # where Git and specmaker don't look
    keys.mkdir(exist_ok=True)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", passphrase, "-C", name, "-f", str(keys / name)], check=True)


def signer(p: Project, name: str = "alex") -> dict[str, str]:
    """The environment that `name` signs in."""
    keys = p.tmp / ".git" / "keys"
    env = {**os.environ, "SPECMAKER_ALLOWED_SIGNERS": str(keys / "allowed"), "SPECMAKER_SIGNING_KEY": str(keys / name)}
    return {k: v for k, v in env.items() if k != "CLAUDECODE"}


def terminal(p: Project, env: dict[str, str], *args: str, say: str = "") -> tuple[int, str]:
    """Run a command in a terminal, and type the lines of `say`. Returns (exit code, what it showed)."""
    import pty
    master, slave = pty.openpty()
    proc = subprocess.Popen([SPECMAKER, *args], cwd=p.tmp, env=env, stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
    os.close(slave)
    os.write(master, say.encode())
    shown = b""
    while True:
        try:
            part = os.read(master, 65536)
        except OSError:                 # Linux: the other end is closed
            break
        if not part:
            break
        shown += part
    os.close(master)
    return proc.wait(timeout=30), shown.decode(errors="replace").replace("\r\n", "\n")


def dialogue(p: Project, env: dict[str, str], *args: str, answers: list[tuple[str, str]]) -> tuple[int, str]:
    """Like `terminal`, but each answer is typed when its question has appeared: ssh-keygen drops what was typed before it asked.
    The terminal is the controlling one, as a person has it: only there can ssh-keygen hide a passphrase."""
    import pty
    import select
    master, slave = pty.openpty()
    # the first terminal that a new session opens becomes its controlling one
    opens = 't=$1; shift; exec "$@" <"$t" >"$t" 2>&1'
    proc = subprocess.Popen(["sh", "-c", opens, "sh", os.ttyname(slave), SPECMAKER, *args], cwd=p.tmp, env=env, start_new_session=True,
                            stdin=subprocess.DEVNULL)
    shown, seen, left = b"", 0, list(answers)
    try:
        while select.select([master], [], [], 30)[0]:
            try:
                part = os.read(master, 65536)
            except OSError:             # Linux: the other end is closed
                break
            if not part:
                break
            shown += part
            if slave >= 0:
                os.close(slave)         # the child has it open by now
                slave = -1
            while left and (at := shown.find(left[0][0].encode(), seen)) >= 0:
                seen = at + len(left[0][0])
                os.write(master, left.pop(0)[1].encode() + b"\n")
        else:
            proc.kill()
            raise AssertionError(f"no answer to: {shown.decode(errors='replace')}")
    finally:
        os.close(master)
        code = proc.wait(timeout=30)
    text = shown.decode(errors="replace").replace("\r\n", "\n")
    assert not left, f"never asked: {left}\n{text}"
    return code, text

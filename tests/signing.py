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

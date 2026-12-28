"""Signing a file with ssh-keygen and checking it, and which agent programs were around (design 6.2)."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from .signers import SIG_NAMESPACE

AGENT_PROC_RE = re.compile(r"opencode|claude|codex|cursor|gemini|aider|goose|copilot|windsurf|\bamp\b", re.IGNORECASE)


def sig_file(statement: Path) -> Path:
    return Path(f"{statement}.sig")


def make_signature(statement: Path, key: Path) -> bool:
    """Asks for the passphrase or the touch itself."""
    try:
        r = subprocess.run(["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", SIG_NAMESPACE, str(statement)], timeout=300,
                           check=False)
    except subprocess.TimeoutExpired:
        return False
    return r.returncode == 0 and sig_file(statement).is_file()


def verify_signature(statement: Path, who: str, signers: Path) -> tuple[bool, str]:
    """(whether it holds, what ssh-keygen says). It reads the bytes of the file, before anything parses them."""
    if not statement.is_file() or not sig_file(statement).is_file():
        return False, "statement or signature file missing"
    try:
        with statement.open("rb") as fh:
            r = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(signers), "-I", who, "-n", SIG_NAMESPACE,
                                "-s", str(sig_file(statement))], stdin=fh, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"ssh-keygen failed: {e}"
    msg = (r.stdout + r.stderr).strip().splitlines()
    return r.returncode == 0, (msg[0] if msg else f"exit {r.returncode}")


def process_ancestry(limit: int = 15) -> list[str]:
    """Command names of the parent processes, nearest first (best effort; Linux /proc, else ps)."""
    names, pid = [], os.getppid()
    for _ in range(limit):
        if pid <= 1:
            break
        try:
            data = Path(f"/proc/{pid}/stat").read_text()
            comm = data[data.index("(") + 1:data.rindex(")")]
            ppid = int(data[data.rindex(")") + 2:].split()[1])
        except (OSError, ValueError, IndexError):
            try:
                out = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True,
                                     text=True, timeout=5, check=False).stdout.strip().split(None, 1)
                ppid, comm = int(out[0]), out[1]
            except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                break
        names.append(os.path.basename(comm))
        pid = ppid
    return names


def agents_around() -> list[str]:
    """Signs that an AI agent started this command. An agent can fake a terminal; this makes such a decision visible
    afterwards, it does not prevent it."""
    env = {k for k in os.environ if k == "CLAUDECODE" or k.startswith(("OPENCODE", "CODEX_"))}
    return sorted({a for a in process_ancestry() if AGENT_PROC_RE.search(a)} | env)

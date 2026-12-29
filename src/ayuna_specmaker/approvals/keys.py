"""A person's own signing key: the one they have, or a new one that an agent can't use (design 6.2)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from ..util import die, read
from .signers import Approver, has_no_passphrase, own_keys, parse_signers, public_part, signers_file, signing_key


def on_hardware(key: Path) -> bool:
    """By the type in the public part: a file name proves nothing."""
    pub = Path(f"{key}.pub")
    return pub.is_file() and read(pub).startswith("sk-")


def in_ssh_agent(key: Path) -> bool:
    """Then ssh-keygen signs without asking for the passphrase."""
    try:
        held = subprocess.run(["ssh-add", "-L"], capture_output=True, text=True, timeout=10, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return public_part(key) in held.split()


def usable(key: Path) -> str:
    """Why this key is not one to register, or ""."""
    if not key.is_file():
        return "does not exist"
    if not Path(f"{key}.pub").is_file():
        return "has no public part beside it"
    if on_hardware(key):
        return ""
    if has_no_passphrase(key):
        return "has no passphrase, so an agent could sign with it"
    if in_ssh_agent(key):
        return f"is loaded in your SSH agent, so a program could sign with it without asking you (`ssh-add -d {key}` takes it out)"
    return ""


def present_key() -> tuple[Path | None, str]:
    """(the key that `sign` would use now, why it is not one to register)."""
    key = signing_key()
    return key, usable(key) if key else ""


def is_theirs(key: Path) -> bool:
    """Whether the person can open the key, and the public part beside it belongs to it: someone else may have put either there.
    ssh-keygen asks for the passphrase. For a key on hardware it only compares the two files."""
    said = subprocess.run(["ssh-keygen", "-y", "-f", str(key)], stdout=subprocess.PIPE, text=True, check=False).stdout.split()
    return len(said) > 1 and said[1] == public_part(key)


def entries(key: Path, listed: Path | None) -> list[Approver]:
    """What the list says about this key. It may stand there under several names. Only the public part is read, so nothing is asked."""
    if not listed or not listed.is_file() or not Path(f"{key}.pub").is_file():
        return []
    return [x for x in parse_signers(listed) if x.key == public_part(key)]


def has_ended(found: list[Approver], today: str) -> bool:
    """Whether the key signs nothing any more, under any name."""
    return bool(found) and all(x.ended and x.ended <= today for x in found)


def is_registered(today: str) -> bool:
    """Whether `sign` would work for this person. A key without its public part would ask for a passphrase here, so it counts as not."""
    key = signing_key()
    found = entries(key, signers_file()) if key else []
    return bool(found) and not has_ended(found, today)


def create_key(comment: str, hardware: bool) -> Path:
    """ssh-keygen asks for the passphrase or the touch itself, so specmaker never sees it. Nothing is overwritten."""
    key = own_keys()[0 if hardware else 1]
    for f in (key, Path(f"{key}.pub")):
        if os.path.lexists(f):
            die(f"{f} is there already, and specmaker overwrites no key: move it away, then run this again")
    key.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    kind = "ed25519-sk" if hardware else "ed25519"
    done = subprocess.run(["ssh-keygen", "-q", "-t", kind, "-C", comment, "-f", str(key)], check=False).returncode == 0
    if not done or not key.is_file():
        die("ssh-keygen made no key; nothing was registered. Run this again" + (
            ". A security key needs OpenSSH 8.2 or newer and support for ed25519-sk; without that, answer no to the question about it"
            if hardware else ""))
    if not hardware and has_no_passphrase(key):
        key.unlink()                            # both were made a moment ago, by the lines above
        Path(f"{key}.pub").unlink(missing_ok=True)
        die("a key without a passphrase is one that an agent could sign with, so it was not kept; nothing was registered. "
            "Run this again and choose a passphrase")
    return key

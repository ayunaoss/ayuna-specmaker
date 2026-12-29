"""Command: approvers, which keeps the list of people whose decisions count (design 6.2)."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path

from ..approvals.keys import create_key, entries, has_ended, is_theirs, on_hardware, present_key
from ..approvals.signers import (
    LINE_RE,
    MIN_OPENSSH,
    Approver,
    openssh_version,
    own_keys,
    parse_signers,
    require_openssh,
    signers_candidates,
    signers_file,
    writable_by_me,
)
from ..util import die, read, today


def cmd_approvers(a: argparse.Namespace) -> int:
    if a.approvers_action == "add":
        return add(a)
    if a.approvers_action == "end":
        return end(a)
    v = openssh_version()
    sf = Path(a.file).expanduser() if a.file else signers_file()
    print(f"OpenSSH: {'.'.join(map(str, v)) if v else 'not found'} (need {MIN_OPENSSH[0]}.{MIN_OPENSSH[1]}+)")
    print("search order: " + ", ".join(str(p) for p in signers_candidates()))
    if sf is None or not sf.is_file():
        print("allowed signers: none found")
        return 1 if a.approvers_action == "check" else 0
    w = writable_by_me(sf)
    print(f"allowed signers: {sf}  [{'USER-WRITABLE (' + ', '.join(w[:2]) + ')' if w else 'PROTECTED'}]")
    for x in parse_signers(sf):
        print(f"  {x.id:32s} {x.name or '(no name: add one)':24s} {x.keytype:28s} "
              + ("hardware-backed" if x.hardware else "software key") + (f", ended {x.ended}" if x.ended else ""))
    if a.approvers_action == "check" and w:
        print("a person, not the agent, protects it: sudo install -d -m 755 /etc/specmaker && "
              f"sudo install -m 644 {sf} /etc/specmaker/allowed_signers  (then remove the user copy)")
    return 0


def add(a: argparse.Namespace) -> int:
    require_openssh()
    if not (a.principal and a.name and a.key):
        if not at_terminal():
            die("a person runs this in a terminal of their own, not an agent: `specmaker approvers add`. It asks for what is missing. "
                "A script gives --principal, --name and --key", code=3)
        try:
            _ask_for_missing(a)
        except (EOFError, KeyboardInterrupt):
            print("\nstopped; nothing was registered")
            return 1
    pub, name = Path(a.key).expanduser(), " ".join(a.name.split())
    if not pub.is_file():
        die(f"{pub} does not exist")
    parts = read(pub).split()
    if not pub.name.endswith(".pub") or len(parts) < 2 or not parts[0].startswith(("ssh-", "sk-", "ecdsa-")):
        die("--key must be a public key file (*.pub), never the private key")
    if why := _bad_principal(a.principal) or _bad_name(name):
        die(why)
    target = _list_to_write(a.file)
    listed = [x for x in parse_signers(target) if x.key == parts[1]] if target.is_file() else []
    mine = [x for x in listed if x.id == a.principal]
    if has_ended(listed, today()) or has_ended(mine, today()):
        die(f"{pub} has ended in {target}, and an ended key isn't registered again: use another one")
    new = Approver(a.principal, parts[0], parts[1], name, mine[0].ended if mine else "")
    lines = read(target).splitlines() if target.is_file() else []
    if new.line() in lines:
        print(f"already present in {target}")
        return 0
    # the same key of the same person: only the name is new
    kept = [ln for ln in lines if not _is(ln, new.id, new.key)]
    _write(target, [*kept, new.line()], new.line())
    print(f"added {new.id} ({new.name}, {new.keytype}) to {target}")
    if writable_by_me(target):
        print("This file is writable by your user, so an agent running as you could add its own key. A person, "
              "not the agent, protects it:\n"
              f"    sudo install -d -m 755 /etc/specmaker && sudo install -m 644 {target} /etc/specmaker/allowed_signers\n"
              "and keep the authoritative copy in CI (`audit`).")
    return 0


def at_terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _bad_principal(who: str) -> str:
    return "" if re.fullmatch(r"[^\s,\"]+", who) else "--principal must be a single token without spaces or commas, e.g. alex@example.com"


def _bad_name(name: str) -> str:
    good = name.strip() and '"' not in name and "@" not in name
    return "" if good else "--name is the name that the design shows, without quotes and without an e-mail address, e.g. \"Alex Doe\""


def _list_to_write(file: str | None) -> Path:
    return Path(file).expanduser() if file else (signers_file() or signers_candidates()[-1])


def _ask_for_missing(a: argparse.Namespace) -> None:
    """Everything is asked before a key is made, so that a wrong answer leaves none behind."""
    a.name = a.name or _answer("Your name, as the design shows it", "user.name", _bad_name)
    a.principal = a.principal or _answer("Your e-mail address, which stays in the list of approvers and your signed decisions", "user.email", _bad_principal)
    if why := _bad_name(a.name) or _bad_principal(a.principal):
        die(why)
    a.key = a.key or f"{_choose_key(a.principal, _list_to_write(a.file))}.pub"


def _answer(question: str, setting: str, bad: Callable[[str], str]) -> str:
    """What Git knows is the proposal."""
    known = subprocess.run(["git", "config", "--get", setting], capture_output=True, text=True, check=False).stdout.strip()
    known = "" if bad(known) else known
    while bad(said := input(question + (f" [{known}]" if known else "") + ": ").strip() or known):
        print(bad(said).partition(" ")[2])
    return said


def _choose_key(who: str, target: Path) -> Path:
    """The private key to register: the one that `sign` finds already, if it is a good one, or a new one."""
    key, why = present_key()
    found = entries(key, target) if key else []
    if has_ended(found, today()):
        why = "has ended in the list of approvers"
    elif key and found and key in own_keys():
        print(f"using {key}")
        return key
    if key and not why and yes(f"You have the key {key}{' (on hardware)' if on_hardware(key) else ''}. Did you make it, and do you want to sign with it?"):
        if not is_theirs(key):
            die(f"{key} was not opened, or the .pub file beside it belongs to another key; nothing was registered")
        return key
    if key and why:
        print(f"{key} {why}")
    if os.environ.get("SPECMAKER_SIGNING_KEY"):
        die("SPECMAKER_SIGNING_KEY names another key than the one to register, and `sign` would use it: unset it, then run this again")
    if key in own_keys():
        die(f"{key} stands where specmaker keeps your key: " + ("take it out of the SSH agent" if "SSH agent" in why else
            "move it away with its .pub file") + ", then run this again")
    print("A new key is made for signing decisions; your other keys stay as they are.")
    hardware = yes("Is a hardware security key, such as a YubiKey, plugged in? It is the safest, because each signature needs a touch. Use it?")
    print("Touch it when it blinks. It may ask for its PIN; a passphrase is optional." if hardware
          else "Choose a passphrase; an empty one is refused. Each signature asks for it, so that an agent can't sign for you.")
    key = create_key(f"{who} specmaker", hardware)
    print(f"created {key}. It stays on this computer: never copy it into a project" + ("" if hardware else ", and never tell an agent the passphrase"))
    print("From now on `sign` uses this key, once it is in the list of approvers.")
    return key


def yes(question: str) -> bool:
    """A person's answer. No answer means no."""
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        print()
        return False


def end(a: argparse.Namespace) -> int:
    """A key that was lost, or a person who left. The entry stays, so that old decisions still verify."""
    try:
        day = date.fromisoformat(a.date).isoformat() if a.date else date.today().isoformat()
    except ValueError:
        die("--date is written as YYYY-MM-DD")
    target = Path(a.file).expanduser() if a.file else signers_file()
    if not target or not target.is_file():
        die("there is no list of approvers")
    mine = [x for x in parse_signers(target) if x.id == a.principal]
    if not mine:
        die(f"'{a.principal}' is not in {target}")
    lines = [next((x._replace(ended=x.ended or day).line() for x in mine if _is(ln, x.id, x.key)), ln) for ln in read(target).splitlines()]
    _write(target, lines, mine[0]._replace(ended=day).line())
    print(f"{a.principal} signs nothing from {day} on; earlier decisions still count")
    return 0


def _is(line: str, who: str, key: str) -> bool:
    m = LINE_RE.match(line.strip())
    return bool(m) and m.group(1).strip('"') == who and m.group(5) == key


def _write(target: Path, lines: list[str], line: str) -> None:
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except PermissionError:
        die(f"{target} is not writable by you (good: it is protected). A person, not the agent, gives it this line as an "
            f"administrator:\n\n    {line}")

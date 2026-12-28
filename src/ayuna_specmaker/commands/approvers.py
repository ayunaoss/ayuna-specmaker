"""Command: approvers, which keeps the list of people whose decisions count (design 6.2)."""

from __future__ import annotations

import argparse
import re
from datetime import date
from pathlib import Path

from ..approvals.signers import (
    LINE_RE,
    MIN_OPENSSH,
    Approver,
    openssh_version,
    parse_signers,
    require_openssh,
    signers_candidates,
    signers_file,
    writable_by_me,
)
from ..util import die, read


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
    pub, name = Path(a.key).expanduser(), " ".join((a.name or "").split())
    if not pub.is_file():
        die(f"{pub} does not exist")
    parts = read(pub).split()
    if not pub.name.endswith(".pub") or len(parts) < 2 or not parts[0].startswith(("ssh-", "sk-", "ecdsa-")):
        die("--key must be a public key file (*.pub), never the private key")
    if not re.fullmatch(r"[^\s,\"]+", a.principal):
        die("--principal must be a single token without spaces or commas, e.g. alex@example.com")
    if not name or '"' in name or "@" in name:
        die("--name is the name that the design shows, without quotes and without an e-mail address, e.g. \"Alex Doe\"")
    target = Path(a.file).expanduser() if a.file else (signers_file() or signers_candidates()[-1])
    new = Approver(a.principal, parts[0], parts[1], name)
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
              "and keep the authoritative copy in CI (verify --require-signed).")
    return 0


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

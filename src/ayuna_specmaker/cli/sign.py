"""Command: sign, with which a person approves or rejects what was asked (design 6.1)."""

from __future__ import annotations

import argparse
import shlex
import sys
import time
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from ..approvals.mode import mode_of
from ..approvals.signature import agents_around, make_signature, sig_file, verify_signature
from ..approvals.signers import Approver, who_signs
from ..approvals.statement import LINE, Statement, chain, repo_identity
from ..approvals.unfinished import cut_off_after, interrupted
from ..asks.common import Ask, Prepared, pending_file, read_pending
from ..asks.rewind import NOTE, undo_half
from ..asks.showing import put_back, settled
from ..checks.reviews import preset_of
from ..evidence.code import uncommitted
from ..git.states import NoComparison
from ..linked.copy import linked_part
from ..model.header import refresh_head
from ..model.ledger import ledger_state
from ..model.roadmap import ROADMAP_FILE, epic_of
from ..model.workspace import SITE_FILES, Change, Workspace
from ..rows import statements
from ..util import VERSION, die, now, sha256, today, write_text
from .ask import prepare, show


class Answer(NamedTuple):
    verdict: str            # approved or rejected
    reason: str             # of a rejection
    wrong: str | None
    name: str


def cmd_sign(a: argparse.Namespace) -> int:
    c = Workspace.locate(a.root).change(a.id)
    _clear(c)
    signed = mode_of(c) == "signed"
    signer = _who(a, signed)
    ask = read_pending(c)
    p, repo = prepare(c, ask)
    if p.needs_commit and (open_files := uncommitted(repo)):
        p.report.err("code", f"isn't committed: {', '.join(open_files[:5])}")
    if not p.report.ok:
        print(p.report.render(f"sign {ask.action}"))
        print("nothing was signed")
        return 1
    show(c.ws, p)
    if ask.reason:
        print(f"  reason: {ask.reason}")
    answer = _ask_person(p, signer[0]) if signer else _from_options(a, p)
    if not answer:
        print("cancelled: nothing was signed, and the question still waits")
        return 1
    return _record(c, ask, p, answer, signer)


def _clear(c: Change) -> None:
    """Put right what a `sign` that was cut off left behind."""
    lost = interrupted(c)
    if lost or not cut_off_after(c):
        if put_back(c):
            print("put back: docs/design/, as it was before an interrupted `sign`")
    else:
        settled(c)
    half = [*c.dir.rglob("*.specmaker-tmp"), *c.ws.design.rglob("*.specmaker-tmp"), *lost]
    for f in half:
        f.unlink(missing_ok=True)
        print(f"cleared away: {f.relative_to(c.ws.project)}, which an interrupted `sign` left behind")
    try:
        rewound, back = undo_half(c)
    except NoComparison as e:
        die(f"a rewind was cut off before it was signed: {e}")
    done = cut_off_after(c) or ("the rewind" if rewound else "")
    if half or back or rewound:
        refresh_head(c)
    if back and not done:
        print(back)
    if done and pending_file(c).is_file():
        pending_file(c).unlink()
        die(f"this is signed already, only `sign` was cut off. Commit it: {done}")


def _who(a: argparse.Namespace, signed: bool) -> tuple[Approver, Path, Path] | None:
    if not signed:
        if not (a.approve or a.reject is not None) or not (a.by or "").strip():
            die("an unsigned decision is given on the command line, after the user answered in chat: "
                "--approve or --reject \"<reason>\", and --by \"<their name>\"")
        return None
    if a.approve or a.reject is not None:
        die("decisions on this change are signed: a person runs `sign` themself and answers there, without --approve or --reject", code=3)
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        die(f"a person runs this in a terminal of their own, not an agent: `specmaker sign {a.id}`", code=3)
    return who_signs(a.by, today())


def _ask_person(p: Prepared, signer: Approver) -> Answer | None:
    try:
        print(f"\nYou sign as {signer.name} ({signer.id}).")
        read_all = all(_yes(f"Did you read the code of {label}?") for label, _ in p.to_read)
        if not read_all:
            print("It can't be approved before that code was read.")
        while True:
            said = input(("[a]pprove, " if read_all else "") + "[r]eject or [c]ancel? ").strip().lower()
            if said in ("a", "approve") and read_all:
                return Answer("approved", "", None, signer.name)
            if said in ("r", "reject"):
                wrong = _choose("What is wrong", p.wrong) if len(p.wrong) > 1 else next(iter(p.wrong), None)
                reason = ""
                while not reason:
                    reason = " ".join(input("Why? ").split())
                return Answer("rejected", reason, wrong, signer.name)
            if said in ("c", "cancel"):
                return None
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def _yes(question: str) -> bool:
    while (said := input(f"{question} [yes/no] ").strip().lower()) not in ("y", "yes", "n", "no"):
        pass
    return said in ("y", "yes")


def _choose(question: str, options: tuple[str, ...]) -> str:
    while (said := input(f"{question}: {' or '.join(options)}? ").strip().lower()) not in options:
        pass
    return said


def _from_options(a: argparse.Namespace, p: Prepared) -> Answer:
    name = " ".join(a.by.split())
    if a.approve:
        if p.to_read and not a.code_read:
            die(f"the user must have read the code of {', '.join(x for x, _ in p.to_read)}: ask them, then add --code-read")
        return Answer("approved", "", None, name)
    reason = " ".join(a.reject.split())
    if not reason:
        die("--reject needs the reason")
    if len(p.wrong) > 1 and a.wrong not in p.wrong:
        die(f"--reject also needs what is wrong: --wrong {'|'.join(p.wrong)}")
    return Answer("rejected", reason, a.wrong if len(p.wrong) > 1 else next(iter(p.wrong), None), name)


def _record(c: Change, ask: Ask, p: Prepared, answer: Answer, signer: tuple[Approver, Path, Path] | None) -> int:
    """Sign, write, and carry out. A failed signature leaves everything as it was."""
    parts, approved = dict(p.parts), answer.verdict == "approved"
    acted = False
    f: Path | None = None
    try:
        if p.act and approved:
            acted = True
            parts |= p.act()
        elif p.act:
            parts |= {"code": {}, "rewind": {"to": ask.to, "sprint": None, "request": None, "backup": "", "began": None}}
        if "sprint" in parts and not approved:      # who rejects needn't have read the code
            parts["sprint"] = {**parts["sprint"], "code_read": []}
        s = _statement(c, ask, p, parts, answer, signer)
        f = c.p(f"approvals/{s.seq:03d}-{s.action}.json")
        f.parent.mkdir(exist_ok=True)
        with TemporaryDirectory(prefix="specmaker-sign-") as d:         # a closed terminal leaves nothing half signed
            new = Path(d) / f.name
            write_text(new, s.model_dump_json(indent=2) + "\n")
            if signer:
                _sign(new, signer)
            write_text(f, new.read_text(encoding="utf-8"))
            if signer:
                write_text(sig_file(f), sig_file(new).read_text(encoding="utf-8"))
    except (NoComparison, OSError, KeyboardInterrupt, SystemExit) as e:
        _take_back(f, p if acted else None)
        die(f"nothing was signed, and everything is as it was: {e if not isinstance(e, SystemExit) else 'no valid signature'}", code=3)
    if approved and p.finish:
        pending_file(c).unlink(missing_ok=True)
    if signer and s.seq == 1:
        c.state["mode"] = "signed"          # also when the project switched to signed after the change began
    name = c.rel(f)
    done = f"{p.what}: {answer.verdict} by {answer.name}" + (f" - {answer.reason}" if answer.reason else "")
    if approved and p.finish:
        lines, where = p.finish(s, name), next(iter(c.ws.archive.glob(f"*-{c.id}"))).relative_to(c.ws.project)
        paths = f"{where} {c.dir.relative_to(c.ws.project)} docs/design" + "".join(f" {x}" for x in SITE_FILES if (c.ws.project / x).is_file())
        print("\n".join([done, *lines, "commit it on its own:"]))
        print(f"  git add -A -- {paths} && git commit -m \"specmaker: {s.action} of {c.id} {answer.verdict}\" -- {paths}")
        return 0
    lines = _carried_out(c, p, s, f, approved)
    c.log(f"sign-{s.action}", f"{answer.verdict} by {answer.name} ({name})")
    c.state["epic"] = s.epic
    refresh_head(c)
    c.save()
    settled(c)
    c.p(NOTE).unlink(missing_ok=True)
    pending_file(c).unlink(missing_ok=True)     # last, so that an interrupted `sign` can be repeated
    print("\n".join([done, *lines]))
    if approved and p.commit:
        try:
            p.commit()
            return 0
        except NoComparison as e:
            print(f"the decision could not be committed: {e}")
    paths = _to_commit(c, bool(s.roadmap))
    print(f"commit it before more work:\n  git add -A -- {paths} && git commit -m \"specmaker: {s.action} of {c.id} {answer.verdict}\" -- {paths}")
    return 0


def _carried_out(c: Change, p: Prepared, s: Statement, f: Path, approved: bool) -> list[str]:
    """What follows from the decision, or nothing at all: then the statement goes, and docs/design/ is as it was."""
    try:
        return (p.carry_out if approved else p.rejected)(s, c.rel(f))
    except (OSError, SystemExit) as e:
        put_back(c)
        _take_back(f, None)
        die(f"nothing was signed, and everything is as it was: {e}" if isinstance(e, OSError) else "nothing was signed", code=3)


def _to_commit(c: Change, roadmap: bool) -> str:
    """The files that a signature changed, for `git commit`."""
    here = c.dir.relative_to(c.ws.project)
    record = [] if c.kind == "build" else [f"docs/design/decisions/{c.id}.md"]
    return " ".join(shlex.quote(x) for x in dict.fromkeys([here.as_posix(), *record, *([(c.ws.design / ROADMAP_FILE).relative_to(c.ws.project).as_posix()] if roadmap else []),
                                                            *(x for x in c.written if not x.startswith(f"{here.as_posix()}/"))]))


def _take_back(f: Path | None, acted: Prepared | None) -> None:
    """Nothing was signed: remove the statement, and put the code back that a rewind took."""
    for x in (f, sig_file(f)) if f else ():
        x.unlink(missing_ok=True)
    try:
        if acted:
            acted.undo()
    except NoComparison as e:
        die(f"nothing was signed, but the code isn't as it was: {e}", code=3)


def _statement(c: Change, ask: Ask, p: Prepared, parts: dict, answer: Answer, signer: tuple[Approver, Path, Path] | None) -> Statement:
    links = chain(c)
    prev = links[-1] if links else None
    at = now()
    while parts.get("roadmap") and any(datetime.fromisoformat(s.at) == datetime.fromisoformat(at) for s in statements(c.ws)):
        time.sleep(0.05)            # the later signature of a row counts, and statements know whole seconds
        at = now()
    return Statement.model_validate({
        "format": 1, "line": LINE, "release": VERSION, "seq": prev.seq + 1 if prev else 1, "prev": prev.sha if prev else None,
        "repo": repo_identity(c.ws, prev.said.repo if prev and prev.said else ""), "change": c.id, "change_uid": c.state["change_uid"], "epic": epic_of(c.ws, c.feature), "feature": c.feature,
        "settings": {"track": c.track, "kind": c.kind, "preset": preset_of(c), "mode": "signed" if signer else "unsigned",
                     "skip_specs": c.state["skip_specs"], "appetite": c.state["appetite"]},
        "ledger": ledger_state(c), "action": ask.action, "verdict": answer.verdict, "wrong": answer.wrong,
        "reason": answer.reason or ask.reason, "what": p.what, "by": signer[0].id if signer else "", "name": answer.name, "at": at,
        "agents": agents_around(), "accepted": [*({"type": "weaker", "name": k, "reason": why} for k, why in p.accepted.items()), *(x.model_dump() for x in ask.accept)],
        "files": {name: sha256(c.p(name)) for name in p.files}, "linked": linked_part(c), **parts})


def _sign(f: Path, signer: tuple[Approver, Path, Path]) -> None:
    who, key, signers = signer
    print(f"Signing with {key}" + (" (touch your key when it blinks)" if who.hardware else ""))
    if not make_signature(f, key):
        raise NoComparison("ssh-keygen did not sign")
    holds, msg = verify_signature(f, who.id, signers)
    if not holds:
        raise NoComparison(f"the new signature doesn't verify ({msg})")


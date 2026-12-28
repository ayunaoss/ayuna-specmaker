"""The list of old records: what `init` finds when a project starts again without its workspace (design 3.6).

Their approvals can't be checked here any more, so the list keeps a fingerprint of each. It is written once; later
only a note that a record is dropped can be added."""

from __future__ import annotations

import hashlib
import json

from ..util import Report, canonical, die, read, today, write_text
from ..workspace import Workspace
from .header import DROPPED, FINISHED, read_head, write_head
from .record import body_digest, record_ids, record_path, split_record

OLD_FILE = "old-records.json"
# in the header, but not in the fingerprint: they can still change, or are kept in the entry itself
LEFT_OUT = ("Superseded decisions", "Status", "Reason")


def _read_old(ws: Workspace) -> tuple[dict[str, dict], str]:
    """(the list, what is wrong with it)."""
    f = ws.root / OLD_FILE
    try:
        found = json.loads(read(f)) if f.is_file() else {}
    except ValueError as e:
        return {}, f"is not valid JSON ({e}); restore it from git"
    if not isinstance(found, dict) or not all(isinstance(e, dict) for e in found.values()):
        return {}, "was edited by hand; restore it from git"
    return found, ""


def old_problem(ws: Workspace) -> str:
    return _read_old(ws)[1]


def load_old(ws: Workspace) -> dict[str, dict]:
    found, problem = _read_old(ws)
    if problem:
        die(f"{OLD_FILE} {problem}")
    return found


def fingerprint(text: str) -> str:
    title, rows = read_head(text)
    facts = {"title": title, "body": body_digest(text), **{k: v for k, v in rows.items() if k not in LEFT_OUT}}
    return hashlib.sha256(canonical(facts).encode()).hexdigest()


def list_old(ws: Workspace) -> dict[str, dict]:
    """An entry for every record that is there."""
    out = {}
    for cid in record_ids(ws):
        text = read(record_path(ws, cid))
        rows = read_head(text)[1]
        out[cid] = {"status": rows["Status"], "feature": rows.get("Feature", cid), "fingerprint": fingerprint(text),
                    **({"reason": rows["Reason"]} if rows.get("Reason") else {})}
    return out


def save_old(ws: Workspace, entries: dict[str, dict]) -> None:
    (ws.root / OLD_FILE).write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")


def old_status(entry: dict) -> str:
    return DROPPED if entry.get("dropped") else str(entry.get("status"))


def never_built(ws: Workspace) -> list[str]:
    return [cid for cid, e in load_old(ws).items() if old_status(e) not in (*FINISHED, DROPPED)]


def drop_old(ws: Workspace, cid: str, reason: str, again: str | None = None) -> None:
    """Marks an old record that was never built as dropped, here and in its header."""
    entries = load_old(ws)
    entries[cid]["dropped"] = {"reason": reason, "at": today(), **({"again": again} if again else {})}
    f = record_path(ws, cid)
    text = read(f)
    title, rows = read_head(text)
    if not rows:
        die(f"the header of {f.relative_to(ws.project)} was edited by hand: restore it from Git")
    write_text(f, write_head(title, {**rows, "Status": DROPPED, "Reason": reason}) + split_record(text)[1])
    save_old(ws, entries)


def check_old(ws: Workspace) -> Report:
    """Old records are history: nothing about them may change but a drop note and what a later record supersedes."""
    rep = Report()
    for cid, e in load_old(ws).items():
        f = record_path(ws, cid)
        where = f"decisions/{cid}.md"
        if not f.is_file():
            rep.err(where, f"is on the list of old records ({OLD_FILE}) but is gone: restore it from Git")
            continue
        text = read(f)
        rows = read_head(text)[1]
        reason = (e.get("dropped") or {}).get("reason") or e.get("reason", "")
        if fingerprint(text) != e.get("fingerprint") or rows.get("Status") != old_status(e) or \
                write_head("x", {**rows, "Reason": reason}) != write_head("x", rows):
            rep.err(where, f"is an old record and was changed since it was put on the list ({OLD_FILE}): restore it from Git")
    return rep

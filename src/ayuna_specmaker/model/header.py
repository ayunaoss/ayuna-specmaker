"""The header of a decision record: a table under the title that only the script writes (design 3.6)."""

from __future__ import annotations

import re

from ..util import read, write_text
from ..workspace import Change, Workspace
from .record import decisions, parse_record, record_ids, record_path, split_record

DRAFT, AMENDED, APPROVED, DROPPED = "Draft", "Draft, amended", "Approved", "Dropped"
FINISHED = ("Built", "Settled")
STATUSES = (DRAFT, AMENDED, "Agreed", APPROVED, *FINISHED, DROPPED)
EMAIL_RE = re.compile(r"[^\s<>|,;()]+@[^\s<>|,;()]+")
ROWS = ("Status", "Kind", "Epic", "Feature", "Approved by", "Superseded decisions", "Reason")
Rows = dict[str, str]


def write_head(title: str, rows: Rows) -> str:
    def cell(v: str) -> str:   # the pages may be published, so they hold names and never e-mail addresses
        return EMAIL_RE.sub("(e-mail left out)", " ".join(v.split())).replace("|", "\\|")
    table = [(k, cell(rows[k])) for k in ROWS if rows.get(k)]
    out = [f"| {k} | {v} |" for k, v in table]
    return f"# {cell(title)}\n\n" + "\n".join([out[0], "|---|---|", *out[1:]]) + "\n\n"


def read_head(text: str) -> tuple[str, Rows]:
    """(title, header fields) of a record. Fields are empty when its header isn't one of the script."""
    head = split_record(text)[0]
    m = re.match(r"#\s+(\S.*?)\s*\n", head)
    rows = {k: v.replace("\\|", "|") for k, v in re.findall(r"(?m)^\| ([A-Z][\w ]*) \| (.*) \|$", head)}
    title = m.group(1).replace("\\|", "|") if m else ""
    return title, rows if rows and write_head(title, rows) == head and rows.get("Status") in STATUSES else {}


def record_status(ws: Workspace, cid: str) -> str:
    f = record_path(ws, cid)
    return read_head(read(f))[1].get("Status", "") if f.is_file() else ""


def status_of(change: Change) -> str:
    """Dropped comes first: a dropped change is in the archive folder too."""
    st = change.state
    if st.get("dropped"):
        return DROPPED
    if change.phase == "archived":
        return "Settled" if st.get("docs_only") else "Built"
    if (st.get("accreditation") or {}).get("verdict") in ("approved", "conditional"):
        return APPROVED
    return AMENDED if st.get("amendments") else DRAFT


def build_head(change: Change) -> str:
    st = change.state
    acc = st.get("accreditation") or {}
    status = status_of(change)
    approved = acc.get("verdict") in ("approved", "conditional")
    name = str(acc.get("by") or "")
    by = f"{name}, " if name and not EMAIL_RE.search(name) else ""
    amended = (st.get("amendments") or [{}])[-1].get("reason", "")
    rows = {
        "Status": status,
        "Kind": "docs" if st.get("docs_only") else "code",
        "Epic": st.get("epic") or "",
        "Feature": st.get("attempt_of") or change.id,
        "Approved by": f"{by}{str(acc.get('at', ''))[:10]}" if approved else "",
        "Superseded decisions": superseded(change.ws, change.id),
        "Reason": (st.get("dropped") or {}).get("reason") or amended,
    }
    return write_head(st.get("title") or change.id, rows)


def superseded(ws: Workspace, cid: str, also: str | None = None) -> str:
    """'D2 by faster-export/D1' for each decision of a record that a later one replaced. Only a finished record
    counts, and `also`: the one that is being archived now."""
    out = []
    for other in record_ids(ws):
        if other != cid and (other == also or record_status(ws, other) in FINISHED):
            for d in decisions(parse_record(read(record_path(ws, other)))):
                out += [f"{old} by {other}/{d.id}" for name, old in d.supersedes if name == cid]
    return ", ".join(sorted(out, key=lambda x: (int(x.split()[0][1:]), x)))


def refresh_head(change: Change) -> None:
    """Writes the header again after something it shows has changed. What people sign stays as it is."""
    f = record_path(change.ws, change.id)
    if f.is_file():
        write_text(f, build_head(change) + split_record(read(f))[1])

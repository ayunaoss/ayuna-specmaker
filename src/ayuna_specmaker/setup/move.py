"""When a project may move to a new version line (design 11.4)."""

from __future__ import annotations

from ..asks.common import PENDING
from ..model.versions import versions
from ..model.workspace import Change, Workspace

UNDECIDED = ("parked", "amend", "applying")


def open_work(ws: Workspace) -> list[str]:
    """What must be finished under the old line's rules: a sprint, a request, or a review that nobody signed."""
    return [f"{c.id}: {what}" for cid in ws.change_ids() for c in [ws.change(cid)] for what in _open(c)]


def _open(c: Change) -> list[str]:
    out = [f"sprint {n} is active" for n, s in c.state["sprints"].items() if s["status"] == "active"]
    out += [f"{rid} is open ({r['status']})" for rid, r in c.state["requests"].items() if r["status"] in UNDECIDED]
    if c.p(PENDING).is_file():
        out.append("something is asked and waits for a person to sign")
    if versions(c) and not c.state["approval"]:
        out.append("its design was reviewed and isn't approved yet")
    return out

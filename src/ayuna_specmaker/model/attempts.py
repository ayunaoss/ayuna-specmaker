"""The attempts at each feature. A change ID is used once, so a dropped feature that is started again gets a new one;
everything that names the feature follows its newest attempt (design 3.6)."""

from __future__ import annotations

import re
from typing import NamedTuple

from .archived import archived_changes
from .building import only_designed
from .header import FINISHED
from .oldrecords import load_old, old_status
from .workspace import Workspace


class Attempt(NamedTuple):
    id: str
    state: str              # active, archived, designed (its design is finished, and nothing built it yet), dropped, or old: a record that was
                            # never built, from a former workspace
    folder: str = ""        # in the archive
    phase: str = ""

    @property
    def number(self) -> int:
        m = re.search(r"-(\d+)$", self.id)
        return int(m.group(1)) if m else 1


def attempts(ws: Workspace) -> dict[str, list[Attempt]]:
    """Feature -> its attempts, the newest last."""
    out: dict[str, list[Attempt]] = {}
    for cid, e in load_old(ws).items():
        status = old_status(e)
        state = "archived" if status in FINISHED else "dropped" if e.get("dropped") or status == "Dropped" else "old"
        out.setdefault(str(e.get("feature") or cid), []).append(Attempt(cid, state))
    waiting = only_designed(ws)
    for cid, folder, state in archived_changes(ws):
        out.setdefault(state.get("attempt_of") or cid, []).append(
            Attempt(cid, "dropped" if state.get("dropped") else "designed" if cid in waiting else "archived", folder))
    for cid in ws.change_ids():
        c = ws.change(cid)
        out.setdefault(c.feature, []).append(Attempt(cid, "active", phase=c.phase))
    for name, found in out.items():
        found.sort(key=lambda a: (0 if a.id == name else a.number, a.state == "active", a.folder))
    return out


def newest(found: dict[str, list[Attempt]], name: str) -> Attempt | None:
    """The newest attempt at a feature, which is named by its own ID or by that of any attempt."""
    tries = found.get(name) or next((t for t in found.values() if any(a.id == name for a in t)), None)
    return tries[-1] if tries else None

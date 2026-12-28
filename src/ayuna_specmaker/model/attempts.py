"""The attempts at each feature. A change ID is used once, so a dropped feature that is started again gets a new one;
everything that names the feature follows its newest attempt (design 3.6)."""

from __future__ import annotations

import json
import re
from typing import NamedTuple

from ..util import STATE_FILE, read
from ..workspace import Change, Workspace
from .header import FINISHED
from .oldrecords import load_old, old_status

ARCHIVE_DIR_RE = re.compile(r"\d{4}-\d{2}-\d{2}-(.+)")


class Attempt(NamedTuple):
    id: str
    state: str              # active, archived, dropped, or old: a record that was never built, from a former workspace
    folder: str = ""        # in the archive
    phase: str = ""

    @property
    def number(self) -> int:
        m = re.search(r"-(\d+)$", self.id)
        return int(m.group(1)) if m else 1


def archived_changes(ws: Workspace) -> list[tuple[str, str, dict]]:
    """(change ID, folder, state) of all archived changes. The ID comes from change.json, because a folder may have
    been renamed; an unreadable one falls back to the folder's name."""
    out = []
    for d in sorted(ws.archive.iterdir()) if ws.archive.is_dir() else []:
        if not (d / STATE_FILE).is_file():
            continue
        try:
            state = json.loads(read(d / STATE_FILE))
        except (OSError, ValueError):
            state = None
        state = state if isinstance(state, dict) else {}
        cid, m = state.get("id"), ARCHIVE_DIR_RE.fullmatch(d.name)
        cid = cid if isinstance(cid, str) and cid else m.group(1) if m else ""
        if cid:
            out.append((cid, d.name, state))
    return out


def attempts(ws: Workspace) -> dict[str, list[Attempt]]:
    """Feature -> its attempts, the newest last."""
    out: dict[str, list[Attempt]] = {}
    for cid, e in load_old(ws).items():
        status = old_status(e)
        state = "archived" if status in FINISHED else "dropped" if e.get("dropped") or status == "Dropped" else "old"
        out.setdefault(str(e.get("feature") or cid), []).append(Attempt(cid, state))
    for cid, folder, state in archived_changes(ws):
        out.setdefault(state.get("attempt_of") or cid, []).append(
            Attempt(cid, "dropped" if state.get("dropped") else "archived", folder))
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


def unmet_needs(c: Change) -> list[tuple[str, str]]:
    """(name, why) for each change this one depends on that isn't archived. A dropped one never counts."""
    out, found = [], attempts(c.ws)
    for name in c.state.get("depends_on", []):
        last = newest(found, name)
        if last and last.state == "active":
            back = c.id in c.ws.change(last.id).state.get("depends_on", [])
            out.append((name, f"change '{last.id}' must be archived first"
                        + (f" - but '{last.id}' also depends on '{c.id}' (a cycle): remove one of the two depends_on"
                           if back else "")))
        elif not last:
            out.append((name, f"change '{name}' was never started; build it first, or change `set {c.id} depends_on`"))
        elif last.state != "archived":
            out.append((name, f"change '{last.id}' was " + ("dropped" if last.state == "dropped" else "never built")
                        + f", so what this change needs isn't there: start it again (`new {name} --again`), or change "
                          f"`set {c.id} depends_on`"))
    return out

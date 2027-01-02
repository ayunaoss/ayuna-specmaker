"""The folders in specmaker/archive/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..util import STATE_FILE, read
from .workspace import Workspace

ARCHIVE_DIR_RE = re.compile(r"\d{4}-\d{2}-\d{2}-(.+)")


def archived_changes(ws: Workspace) -> list[tuple[str, str, dict]]:
    """(change ID, folder, state) of all archived changes. The ID comes from change.json, because a folder may have
    been renamed; an unreadable one falls back to the folder's name."""
    return _in(ws.archive)


def finished_designs(ws: Workspace) -> list[tuple[str, Path, dict]]:
    """The same for the changes of the design project, with the whole path: in a linked project, those in its copy of the design."""
    top = ws.copy / "archive" if ws.linked else ws.archive
    return [(cid, top / folder, state) for cid, folder, state in _in(top)]


def _in(top: Path) -> list[tuple[str, str, dict]]:
    out = []
    for d in sorted(top.iterdir()) if top.is_dir() else []:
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

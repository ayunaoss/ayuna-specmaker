"""How decisions are recorded: `signed`, or `unsigned` for trials (design 6.4)."""

from __future__ import annotations

import re

from ..markdown import unclosed
from ..util import read
from ..workspace import Change, Workspace, project_rules

MODES = ("unsigned", "signed")          # from weakest to strongest


def project_mode(ws: Workspace) -> str:
    """The mode in project.md. Missing or unreadable means signed."""
    pm = ws.root / "project.md"
    if not pm.is_file() or unclosed(read(pm)):
        return "signed"
    for ln in project_rules(ws).splitlines():
        m = re.match(r"^\s*[-*]\s*[*_`]*\s*Human gates\s*[*_`]*\s*:\s*[*_`]*\s*(signed|unsigned)\s*[*_`]*\s*$", ln, re.IGNORECASE)
        if m:
            return m.group(1).lower()
    return "signed"


def mode_of(c: Change) -> str:
    """The stricter of the project's mode and the one the change started with, so editing a file loosens nothing."""
    return "unsigned" if c.state.get("mode") == project_mode(c.ws) == "unsigned" else "signed"

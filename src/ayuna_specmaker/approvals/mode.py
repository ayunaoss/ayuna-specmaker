"""How decisions are recorded: `signed`, or `unsigned` for trials (design 6.4)."""

from __future__ import annotations

import re

from ..markdown import unclosed
from ..model.workspace import Change, Workspace, without_comments
from ..util import read
from .statement import chain

MODES = ("unsigned", "signed")          # from weakest to strongest


def project_mode(ws: Workspace) -> str:
    pm = ws.root / "project.md"
    return mode_in(read(pm)) if pm.is_file() else "signed"


def mode_in(text: str) -> str:
    """The mode in the text of project.md. Missing or unreadable means signed."""
    for ln in without_comments(text).splitlines() if not unclosed(text) else []:
        m = re.match(r"^\s*[-*]\s*[*_`]*\s*Human gates\s*[*_`]*\s*:\s*[*_`]*\s*(signed|unsigned)\s*[*_`]*\s*$", ln, re.IGNORECASE)
        if m:
            return m.group(1).lower()
    return "signed"


def mode_of(c: Change) -> str:
    """The stricter of the project's mode and the one the change started with, so editing a file loosens nothing.
    After a signed decision the next ones are signed too, until a signed one loosens that."""
    if not c.state.get("mode") == project_mode(c.ws) == "unsigned":
        return "signed"
    bound = False
    for x in chain(c):
        bound = (bound or x.signed) and not (x.said and x.said.action == "mode" and x.said.verdict == "approved")
    return "signed" if bound else "unsigned"

"""Changes to the files of a project: a person sees them, agrees, and only then they are made (design 11.4)."""

from __future__ import annotations

from ..model.workspace import Workspace
from ..setup.edits import Edit, show, write
from .approvers import yes


def shown(ws: Workspace, edits: list[Edit]) -> bool:
    for e in edits:
        print(show(ws, e))
    return True


def carry_out(ws: Workspace, edits: list[Edit], asked: bool = True) -> bool:
    """Show these changes and, once a person agrees, make them."""
    if not edits:
        return False
    if asked and not (shown(ws, edits) and yes(f"Make {'this change' if len(edits) == 1 else f'these {len(edits)} changes'}?")):
        print("not changed: " + ", ".join(e.path.relative_to(ws.project).as_posix() for e in edits))
        return False
    for e in edits:
        print(write(ws, e))
    return True


def edited(ws: Workspace, edits: list[Edit], verb: str) -> None:
    """What someone edited: one question for each, and it is kept unless they agree."""
    for e in edits:
        print(show(ws, e))
        name = e.path.relative_to(ws.project).as_posix()
        print(write(ws, e) if yes(f"{name} was edited here. {verb.capitalize()} {e.what} all the same?") else f"kept as it is: {name}")

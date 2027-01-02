"""The statement that confirms the move to another layout of the design: one person's signature for all pages (design 11.4)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from ..model.state import Strict, first_problem
from ..model.workspace import Workspace
from ..util import Report
from .mode import project_mode
from .signature import sig_file, verify_signature
from .signers import signers_file
from .statement import root_commits

MOVED = "moves/1.1.json"


class Moved(Strict):
    format: Literal[1]
    was: str                            # the version lines
    line: str
    release: str
    repo: str
    mode: Literal["signed", "unsigned"]
    by: str                             # the approver's ID; "" in unsigned mode
    name: str
    at: str
    agents: list[str]
    chosen: dict[str, str]              # capability -> the component that the person named for it
    described: dict[str, str]           # component that is new with that -> its block
    before: dict[str, str]              # file of the design -> SHA-256, in the old layout
    after: dict[str, str]               # the same in the new one


def moved_file(ws: Workspace) -> Path:
    return ws.root / MOVED


def read_moved(ws: Workspace) -> tuple[Moved | None, str]:
    f = moved_file(ws)
    if not f.is_file():
        return None, "is missing"
    try:
        return Moved.model_validate_json(f.read_bytes()), ""
    except ValidationError as e:
        return None, first_problem(e)


def check_moved(ws: Workspace, require_hardware: bool = False) -> Report:
    """If the project was moved, does the signature hold?"""
    rep = Report()
    if not moved_file(ws).is_file():
        if sig_file(moved_file(ws)).is_file():
            rep.err(MOVED, "is missing, and its signature is there: restore it from Git")
        return rep
    said, problem = read_moved(ws)
    if not said:
        rep.err(MOVED, problem)
        return rep
    if (roots := root_commits(ws)) and said.repo not in roots:
        rep.err(MOVED, "belongs to another repository")
    signed = sig_file(moved_file(ws)).is_file()
    if said.mode == "signed" or signed:
        signers = signers_file()
        holds, msg = verify_signature(moved_file(ws), said.by, signers) if signers else (False, "there is no list of approvers")
        if not holds:
            rep.err(MOVED, f"its signature doesn't verify ({msg})")
        elif require_hardware and "-SK key" not in msg.upper().replace(" KEY", " key"):
            rep.err(MOVED, "it is not signed with a key that is hardware-backed (sk)")
    elif project_mode(ws) == "signed":
        rep.warn(MOVED, "the move to one folder for each component is unsigned, so nothing proves who confirmed it")
    return rep

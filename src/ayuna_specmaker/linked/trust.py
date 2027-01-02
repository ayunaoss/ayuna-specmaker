"""Do the signatures in the copy of the design hold, and do its pages say what was signed? (design 4.10). The evidence behind a signature, such as
reviews, stays in the design project, whose own audit checks it."""

from __future__ import annotations

import json
from pathlib import Path

from ..approvals.mode import project_mode
from ..approvals.progress import steps, works_taken_in
from ..approvals.statement import Statement, chain_in
from ..approvals.verify import About, check_chain
from ..model.completions import completion_folders
from ..model.shown import on_disk
from ..model.workspace import Workspace
from ..system.revisions import designs
from ..util import STATE_FILE, Report
from .copy import check_locked, read_copy


def check_copy(ws: Workspace, require_hardware: bool = False, allow_unsigned: bool = False) -> Report:
    rep = check_locked(ws)
    said = read_copy(ws)[0]
    if not rep.ok or not said:
        return rep
    signed = project_mode(ws) == "signed" and not allow_unsigned
    for top in ("archive", "changes"):
        for d in sorted((ws.copy / top).glob("*")):
            _check_folder(d, {said.repo}, signed, rep, require_hardware)
    for d in completion_folders(ws):
        check_reported(d, None, signed, rep, require_hardware)
    found, now = works_taken_in(ws), designs(on_disk(ws))
    for name in said.components:
        last = steps(found, name)
        if last and (r := last[-1].work.now.revisions.get(name)) and not last[-1].work.dropped and not any(w.open for w in found.values() if name in w.now.revisions) \
                and r.fingerprint != now.get(name):
            rep.err("design", f"the copy of '{name}' isn't the design that '{last[-1].work.id}' signed as r{last[-1].number}: restore {ws.copy.relative_to(ws.project).as_posix()}/ from Git")
        elif not last:
            rep.warn("design", f"no signature covers '{name}' in the design project yet")
    return rep


def check_reported(d: Path, roots: set[str] | None, signed: bool, rep: Report, hardware: bool = False) -> list[Statement]:
    """The chain of statements in a folder that holds nothing else of its change."""
    links = chain_in(d)
    first = next((x.said for x in links if x.said), None)
    one = Report()
    if not first:
        one.err("approvals", "there is no statement that can be read")
        out = []
    else:
        out = [s for _, s in check_chain(d, About(first.change, first.change_uid, {first.repo} if roots is None else roots, False), links, one, hardware)]
        if signed and not all(x.signed for x in links):
            one.err("approvals", "not verifiable: holds decisions that are unsigned, and this project only builds what somebody signed: have them signed in the design project, "
                    "then `specmaker design --from <checkout>` again")
    rep.errors += [f"{d.name}: {x}" for x in one.errors]
    rep.warnings += [f"{d.name}: {x}" for x in one.warnings]
    return out


def _check_folder(d: Path, roots: set[str], signed: bool, rep: Report, hardware: bool) -> None:
    said = check_reported(d, roots, signed, rep, hardware)
    f = d / STATE_FILE
    if said and f.is_file() and json.loads(f.read_bytes()).get("change_uid") != said[0].change_uid:
        rep.err(d.name, f"{STATE_FILE} belongs to another change than the statements beside it")

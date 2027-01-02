"""System map checks for a change and for the map in the master."""

from __future__ import annotations

from ..model.workspace import Change, Workspace
from ..specs import load_living
from ..util import Report
from .contracts import check_contracts
from .delta import (
    capabilities_after,
    change_capabilities,
    change_focus,
    component_changes,
    effective_system,
    living_before,
    place_changes,
)
from .drafts import check_drafts
from .map import SystemMap, inside, path_problem
from .page import MAP, living_capabilities, living_system
from .relations import check_map
from .repositories import check_repositories


def _by_component(caps: dict[str, set]) -> dict[str, set[str]]:
    """Component -> the IDs of its requirements."""
    out = dict[str, set[str]]()
    for cap, ids in caps.items():
        out.setdefault(cap.split("/")[0], set()).update(ids)
    return out


def check_living_system(ws: Workspace, disk: bool = True) -> Report:
    m, rep = living_system(ws)
    if m is not None:
        caps = dict[str, set]()
        for rid, (cap, _) in load_living(ws).items():
            caps.setdefault(cap, set()).add(rid)
        rep.extend(check_map(m, ws, living_capabilities(ws), _by_component(caps), MAP, disk))
        rep.extend(check_repositories(ws, [p.project for p in m.named.values()]))
    return rep


def check_system(change: Change, disk: bool = False) -> Report:
    """System map checks for a change: its components fit the map, the resulting map holds, and (disk) the files
    match it. No map before or after: nothing to check."""
    m, rep = effective_system(change)
    rep.extend(check_drafts(change, m))
    if m is None:
        return rep
    rep.extend(check_repositories(change.ws, [p.project for p in m.named.values()]))
    changed = component_changes(change)
    where = f"{MAP} after this change" if changed or place_changes(change) else MAP
    caps, pages = change_capabilities(change), capabilities_after(change)
    rep.extend(check_map(m, change.ws, pages, _by_component(caps), where, disk, change_focus(change)))
    living_m, _ = living_before(change)
    for b in changed:
        old = living_m.comps.get(b.key) if living_m and b.change == "removed" else None
        if not old:
            continue
        for cap in sorted(x for x in pages if x.startswith(f"{old.name}/") and caps.get(x)):
            rep.err(where, f"removed component '{old.name}' leaves capability '{cap}' with requirements "
                    f"{', '.join(sorted(caps[cap]))}: remove them in section 8 too, or move them to the page of another component")
    if disk and living_m:
        _check_left(change, living_m, m, [b.key for b in changed if b.change == "removed"], where, rep)
    rep.extend(check_contracts(change, m))
    return rep


def _check_left(change: Change, was: SystemMap, m: SystemMap, removed: list[str], where: str, rep: Report) -> None:
    """The folders of what this change takes out of the map are gone, unless something else is built there now."""
    now = [x for p in m.all_places() for x in p.folders]
    for p in was.all_places():
        if p.named and p.name in m.named or not p.named and p.name not in removed:
            continue
        for x in p.folders:
            if x and not path_problem(x) and (change.ws.project / x).exists() and not any(inside(x, y) or inside(y, x) for y in now):
                rep.err(where, f"removed {'implementation' if p.named else 'component'} '{p.name}' still exists at {x}: delete it in a sprint")

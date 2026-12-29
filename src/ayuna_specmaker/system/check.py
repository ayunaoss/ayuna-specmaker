"""System map checks for a change and for the map in the master."""

from __future__ import annotations

from ..model.blocks import COMPONENTS
from ..model.master import load_master
from ..model.workspace import Change, Workspace
from ..util import Report
from .contracts import check_contracts
from .delta import capabilities_after, change_capabilities, change_focus, component_changes, effective_system
from .map import inside, path_problem
from .page import living_capabilities, living_system
from .relations import check_map


def check_living_system(ws: Workspace, disk: bool = True) -> Report:
    m, rep = living_system(ws)
    if m is not None:
        rep.extend(check_map(m, ws, living_capabilities(ws), COMPONENTS, disk))
        for no, what in load_master(ws).odd.get(COMPONENTS, []):
            rep.err(COMPONENTS, f"line {no}: {what}")
    return rep


def check_system(change: Change, disk: bool = False) -> Report:
    """System map checks for a change: its components fit the map, the resulting map holds, and (disk) the files
    match it. No map before or after: nothing to check."""
    m, rep = effective_system(change)
    if m is None:
        return rep
    changed = component_changes(change)
    where = f"{COMPONENTS} after this change" if changed else COMPONENTS
    caps, pages = change_capabilities(change), capabilities_after(change)
    rep.extend(check_map(m, change.ws, pages, where, disk, change_focus(change)))
    owned = {cap for c in m.comps.values() for cap in c.capabilities}
    living_m, _ = living_system(change.ws)
    for b in changed:
        old = living_m.comps.get(b.key) if living_m and b.change == "removed" else None
        if not old:
            continue
        for cap in old.capabilities:
            if cap not in owned and caps.get(cap):
                rep.err(where, f"removed component '{old.name}' leaves capability '{cap}' with requirements "
                        f"{', '.join(sorted(caps[cap]))}: remove them in section 8 too, or give the capability "
                        f"to another component")
        if disk and old.path and not path_problem(old.path) and (change.ws.project / old.path).exists() \
                and not any(inside(old.path, c.path) for c in m.comps.values()):
            rep.err(where, f"removed component '{old.name}' still exists at {old.path}: delete it in a sprint")
    for cap in sorted(pages - living_capabilities(change.ws) - owned):
        rep.warn(where, f"new capability '{cap}' is owned by no component (system-level); "
                 f"list it under a component's Capabilities if one component delivers it")
    rep.extend(check_contracts(change, m))
    return rep

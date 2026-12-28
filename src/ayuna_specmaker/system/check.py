"""System map checks for a change and for the living map."""

from __future__ import annotations

from ..util import Report, read
from ..workspace import Change, Workspace
from .contracts import check_contracts
from .delta import change_capabilities, change_focus, effective_system
from .map import (
    SYSTEM_FILE,
    check_map,
    inside,
    living_capabilities,
    living_system,
    parse_components,
    path_problem,
)


def check_living_system(ws: Workspace, disk: bool = True) -> Report:
    m, rep = living_system(ws)
    if m is not None:
        rep.extend(check_map(m, ws, living_capabilities(ws), SYSTEM_FILE, disk))
    return rep


def check_system(change: Change, disk: bool = False) -> Report:
    """System map checks for a change: the delta applies, the resulting map holds, and (disk) the
    files match it. No living map and no delta: nothing to check."""
    m, rep, _, _ = effective_system(change)
    if m is None:
        return rep
    if change.state.get("docs_only") and change.p(SYSTEM_FILE).is_file():
        rep.err(change.rel(change.p(SYSTEM_FILE)), "a docs-only change builds nothing, so it cannot change the "
                "system map: use a lite change")
    where = f"{SYSTEM_FILE} after this change" if change.p(SYSTEM_FILE).is_file() else SYSTEM_FILE
    caps = change_capabilities(change)
    rep.extend(check_map(m, change.ws, set(caps), where, disk, change_focus(change)))
    owned = {cap for c in m.comps.values() for cap in c.capabilities}
    living_m, _ = living_system(change.ws)
    removed = [c for c in parse_components(read(change.p(SYSTEM_FILE)), delta=True)[0] if c.section == "REMOVED"] \
        if change.p(SYSTEM_FILE).is_file() else []
    for rc in removed:
        old = living_m.comps.get(rc.name) if living_m else None
        if not old:
            continue
        for cap in old.capabilities:
            if cap not in owned and caps.get(cap):
                rep.err(where, f"REMOVED component '{rc.name}' leaves capability '{cap}' with requirements "
                        f"{', '.join(sorted(caps[cap]))}: REMOVE them in a delta spec, or give the capability "
                        f"to another component")
        if disk and old.path and not path_problem(old.path) and (change.ws.project / old.path).exists() \
                and not any(inside(old.path, c.path) for c in m.comps.values()):
            rep.err(where, f"REMOVED component '{rc.name}' still exists at {old.path}: delete it in a sprint")
    new_caps = set(change_capabilities(change)) - living_capabilities(change.ws)
    for cap in sorted(new_caps - owned):
        rep.warn(where, f"new capability '{cap}' is owned by no component (system-level); "
                 f"list it under a component's Capabilities if one component delivers it")
    rep.extend(check_contracts(change, m))
    return rep

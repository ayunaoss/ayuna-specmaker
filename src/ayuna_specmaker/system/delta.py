"""The system map as it will be after a change: the components that section 8 of its record adds, modifies or removes.

Used by the checks of a change, and to tell which files it leaves without an owner."""

from __future__ import annotations

from ..model.blocks import COMPONENTS, Block, capability
from ..model.master import apply_changes, load_master
from ..model.record import WHERE, load_record
from ..model.workspace import Change
from ..specs import change_requirements, load_living
from ..util import Report
from .map import SystemMap, unowned
from .page import SHARED, build_map, living_system


def component_changes(change: Change) -> list[Block]:
    return [b for page, b in load_record(change).changes if page == COMPONENTS]


def change_focus(change: Change) -> set | None:
    """Components a change is answerable for: those that it names. None (all of them) when the change creates the
    map."""
    if COMPONENTS not in load_master(change.ws).pages:
        return None
    return {b.key if b.group == "Components" else SHARED for b in component_changes(change)}


def effective_system(change: Change) -> tuple[SystemMap | None, Report]:
    """(the map after this change or None when no map is in use, what is wrong with it). Problems with components
    that the change does not name are warnings: they are the master's to fix."""
    rep = Report()
    pages = load_master(change.ws).pages
    changes = [c for c in load_record(change).changes if c.page == COMPONENTS]
    after, _, problems = apply_changes(change.ws, pages, changes, change.id)
    for p in problems:
        rep.err(WHERE, p)
    if COMPONENTS not in after:
        return None, rep
    m, more = build_map(after[COMPONENTS], f"{COMPONENTS} after this change" if changes else COMPONENTS,
                        change_focus(change))
    rep.extend(more)
    return m, rep


def change_capabilities(change: Change) -> dict[str, set]:
    """capability -> requirement IDs it will hold after this change."""
    out: dict[str, set] = {}
    for rid, (cap, _) in load_living(change.ws).items():
        out.setdefault(cap, set()).add(rid)
    for cap, r in change_requirements(change):
        ids = out.setdefault(cap, set())
        (ids.discard if r.section == "REMOVED" else ids.add)(r.id)
    return out


def capabilities_after(change: Change) -> set[str]:
    """Capabilities that have a page once this change is archived."""
    after = apply_changes(change.ws, load_master(change.ws).pages, load_record(change).changes, change.id)[0]
    return {cap for p in after if (cap := capability(p))}


def change_unowned(change: Change, paths: list[str], must_be_gone: bool) -> list[str] | None:
    """Paths owned by no component once this change is done, or None when the change does not fit the map
    (ownership cannot be judged; `check <id> system` says why). A path that a component of the master still
    owns is allowed when it is removed (a removed component's files are deleted): in the backlog always, in
    a sprint's diff only if the file is gone."""
    m, rep = effective_system(change)
    if m is None:
        return []
    if not rep.ok:
        return None
    living_m = living_system(change.ws)[0] if component_changes(change) else None
    out = []
    for p in unowned(paths, m):
        if living_m and not unowned([p], living_m) and not (must_be_gone and (change.ws.project / p).exists()):
            continue
        out.append(p)
    return out

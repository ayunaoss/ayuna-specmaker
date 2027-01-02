"""The system map as it will be after a change: the components that section 8 of its record adds, modifies or removes.

Used by the checks of a change, and to tell which files it leaves without an owner."""

from __future__ import annotations

from ..model.blocks import IMPLEMENTATIONS, Block, capability, component_of, kind_of
from ..model.building import before, load_record, targets
from ..model.master import apply_changes
from ..model.record import WHERE, own_record
from ..model.workspace import Change
from ..specs import change_requirements, load_living
from ..util import Report
from .map import SystemMap, unowned
from .page import build_map, has_components, living_system
from .places import read_places


def living_before(change: Change) -> tuple[SystemMap | None, Report]:
    """The map in the master without this change."""
    return living_system(change.ws, before(change).pages)


def component_changes(change: Change) -> list[Block]:
    return [b for page, b in load_record(change).changes if kind_of(page) == "component" and b.group == "Component"]


def place_changes(change: Change) -> list[Block]:
    return [b for page, b in load_record(change).changes if page == IMPLEMENTATIONS]


def change_focus(change: Change) -> set | None:
    """Components a change is answerable for: those whose pages or implementations it changes. None (all of them) when it
    describes the first ones."""
    pages = before(change).pages
    if not has_components(pages):
        return None
    keys, changes = {b.key for b in place_changes(change)}, [c for c in load_record(change).changes if c.page == IMPLEMENTATIONS]
    places = [*read_places(pages), *read_places(apply_changes(change.ws, pages, changes, change.id)[0])] if keys else []
    return {name for page, _ in load_record(change).changes if (name := component_of(page))} | {x for p in places if p.name in keys for x in p.covers}


def effective_system(change: Change) -> tuple[SystemMap | None, Report]:
    """(the map after this change or None when it has no component, what is wrong with it). Problems with components
    that the change does not name are warnings: they are the master's to fix."""
    rep = Report()
    pages = before(change).pages
    changes = [c for c in load_record(change).changes if component_of(c.page) or c.page == IMPLEMENTATIONS]
    after, _, problems = apply_changes(change.ws, pages, changes, change.id)
    for p in problems:
        rep.err(WHERE, p)
    m, more = build_map(change.ws, after, change_focus(change))
    rep.extend(more)
    if m and change.kind != "design":               # the others build what they describe, or it is there already
        for name in {*(t.component for t in targets(own_record(change))[0]), *(c.block.key for c in changes if c.block.group == "Component")} & m.comps.keys():
            m.comps[name].built = True
    return m, rep


def change_capabilities(change: Change) -> dict[str, set]:
    """capability -> requirement IDs it will hold after this change."""
    out: dict[str, set] = {}
    for rid, (cap, _) in load_living(change.ws, before(change).pages).items():
        out.setdefault(cap, set()).add(rid)
    for cap, r in change_requirements(change):
        ids = out.setdefault(cap, set())
        (ids.discard if r.section == "REMOVED" else ids.add)(r.id)
    return out


def capabilities_after(change: Change) -> set[str]:
    """Capabilities that have a page once this change is archived."""
    after = apply_changes(change.ws, before(change).pages, load_record(change).changes, change.id)[0]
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
    living_m = living_before(change)[0] if component_changes(change) or place_changes(change) else None
    out = []
    for p in unowned(paths, m):
        if living_m and not unowned([p], living_m) and not (must_be_gone and (change.ws.project / p).exists()):
            continue
        out.append(p)
    return out

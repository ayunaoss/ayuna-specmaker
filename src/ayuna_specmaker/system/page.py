"""The system map as the pages of the components describe it, with what project.md says about shared paths and gates."""

from __future__ import annotations

from ..markdown import OPEN_BLOCK, unclosed
from ..model.blocks import IMPLEMENTATIONS, capability, component_page, kind_of
from ..model.master import Pages, load_master
from ..model.workspace import HERE, Workspace
from ..util import Report, read
from .charter import component_gates, shared_paths
from .component import lint_component, read_component
from .map import Component, Place, SystemMap
from .places import read_place

MAP = "system map"
SHARED = "shared paths"                    # stands for them where names of components are listed
OUTSIDE_CHANGE = " (not part of this change: fix it with a change of its own; `design --lint`)"


def flag(rep: Report, where: str, msg: str, names: list[str], focus: set | None) -> None:
    """Error when the problem involves a component in `focus` (None: every component counts),
    otherwise a warning: a change is not blocked by map problems it did not cause."""
    if focus is None or set(names) & focus:
        rep.err(where, msg)
    else:
        rep.warn(where, msg + OUTSIDE_CHANGE)


def has_components(pages: Pages) -> bool:
    return any(kind_of(p) == "component" for p in pages)


def build_map(ws: Workspace, pages: Pages, focus: set | None = None, gates: bool = True) -> tuple[SystemMap | None, Report]:
    """The map on (current or future) pages, or None when no component is described, and what is wrong with its entries.
    With `focus`, problems that involve no component in it are warnings (see `flag`)."""
    rep = Report()
    if not has_components(pages):
        return None, rep
    comps, places = list[Component](), _read_places(pages, focus, rep)
    for path, page in sorted(pages.items()):
        if kind_of(path) != "component":
            continue
        name, mine = path.split("/")[0], [b for b in page.blocks if b.group == "Component"]
        if not mine:
            flag(rep, path, f"needs the block '### Component: {name}' under 'Component'", [name], focus)
        for b in mine:
            c, one = read_component(b)
            if c and c.name != name:
                one.err(path, f"describes component '{c.name}', so it must be {component_page(c.name)}")
            elif c:
                c.built = all(b.built for b in page.blocks if b.group == "Component")
                c.owns = sorted(x for p in pages if p.startswith(f"{name}/") and (x := capability(p)))
                comps.append(c)
                lint_component(c, one, path, [p.name for p in places if name in p.covers])
            for e in one.errors:
                flag(rep, path, e.removeprefix(f"{path}: "), [name], focus)
            rep.warnings += [x if x.startswith(path) else f"{path}: {x}" for x in one.warnings]
    shared, one = shared_paths(ws)
    for e in one.errors:
        flag(rep, "project.md", e.removeprefix("project.md "), [SHARED], focus)
    if ws.linked:
        _only_taken_in(comps, places)
    m = SystemMap(shared, comps, places, ws.name)
    if gates:
        _add_gates(ws, m, focus, rep)
    return m, rep


def _only_taken_in(comps: list[Component], places: list[Place]) -> None:
    """The copy of a linked project holds only the components that it needs, and their blocks may name others: that is no mistake."""
    there = {c.name for c in comps}
    for c in comps:
        c.fields["supports"] = ", ".join(x for x in c.supports if x in there)
    for p in places:
        p.covers = {x: ids for x, ids in p.covers.items() if x in there}
    places[:] = [p for p in places if p.covers]


def _read_places(pages: Pages, focus: set | None, rep: Report) -> list[Place]:
    out = []
    for b in pages[IMPLEMENTATIONS].blocks if IMPLEMENTATIONS in pages else ():
        p, one = read_place(b)
        for e in one.errors:
            flag(rep, IMPLEMENTATIONS, e, list(p.covers), focus)
        # a signed implementation is there, unless the page of a component says that nothing is finished in it yet
        p.built = b.built and not any(p.name in pages[x].unfinished for name in p.covers if (x := component_page(name)) in pages)
        out.append(p)
    return out


def _add_gates(ws: Workspace, m: SystemMap, focus: set | None, rep: Report) -> None:
    pm = ws.root / "project.md"
    if pm.is_file() and (never := unclosed(read(pm))):
        rep.err("project.md", f"line {never}: {OPEN_BLOCK}, so a shared path or a gate could be missed; repair it first")
        return
    known: dict[str, Component | Place] = {**{x: c for x, c in m.comps.items() if not m.places(x)[0].named}, **m.named}
    for name, of in component_gates(ws).items():
        if name not in known and name in m.comps:
            flag(rep, "project.md", f"has gates of '{name}', which is built in {', '.join(p.name for p in m.places(name))}: gates belong to the implementation", [name], focus)
        elif name not in known:
            rep.warn("project.md", f"has gates of '{name}', which is no component" + (" and no implementation" if m.named else ""))
        if name not in known:
            continue
        if (at := known[name].project if isinstance(known[name], Place) else HERE) != ws.name:
            flag(rep, "project.md", f"has gates of '{name}', which is built in the project '{at}': its gates belong into the project.md there", [name], focus)
            continue
        known[name].gates = [(g.name, g.cmd, g.results) for g in of]
        names = [g.name for g in of]
        for g in sorted({g for g in names if names.count(g) > 1}):
            flag(rep, "project.md", f"{'implementation' if name in m.named else 'component'} '{name}' has more than one gate named '{g}'; give each gate its own name", [name], focus)


def living_capabilities(ws: Workspace) -> set:
    return {cap for p in load_master(ws).pages if (cap := capability(p))}


def living_system(ws: Workspace, pages: Pages | None = None, gates: bool = True) -> tuple[SystemMap | None, Report]:
    """The map in the master, or None when it describes no component yet. `pages`: the master as a change found it.
    `gates`: False for who only asks where things are; a gate line that can't be read stops the others."""
    return build_map(ws, load_master(ws).pages if pages is None else pages, gates=gates)

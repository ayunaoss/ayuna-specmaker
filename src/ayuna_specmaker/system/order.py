"""The lists that the script keeps on the pages: the components in the order they are built, and the pages of each."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from graphlib import CycleError, TopologicalSorter

from ..model.blocks import CONTRACTS, IMPLEMENTATIONS, INDEX, Page, capability, component_page, kind_of
from .component import read_component
from .map import Component
from .places import place_table

HEAD = ("| Component | Needs | Signed | Built |", "|---|---|---|---|")


def components(pages: Mapping[str, Page]) -> dict[str, Component]:
    found = (read_component(b)[0] for path, page in pages.items() if kind_of(path) == "component" for b in page.blocks if b.group == "Component")
    return {c.name: c for c in found if c}


def needs(c: Component) -> list[str]:
    """The components that must be there first: its code dependencies, and the owners of the contracts it uses."""
    return sorted({*c.depends, *(u.split("/")[0] for u in c.uses)} - {c.name})


def build_order(comps: Mapping[str, Component]) -> list[str]:
    """What is needed comes first, and names decide the rest. Tools and scripts come after what they support, where that is
    possible. A cycle in what is needed is refused by the checks; a master from 1.0 can have one through `Uses`."""
    todo = None
    for of in (lambda c: (*needs(c), *c.supports), needs, lambda c: c.depends):
        todo = TopologicalSorter({name: {x for x in of(c) if x in comps and x != name} for name, c in comps.items()})
        try:
            todo.prepare()
            break
        except CycleError:
            todo = None
    if todo is None:
        return sorted(comps)
    out: list[str] = []
    while todo.is_active():
        ready = sorted(todo.get_ready())
        out += ready
        todo.done(*ready)
    return out


def component_table(pages: Mapping[str, Page], top: str = "") -> list[str]:
    """`top`: the way from the page that shows the table to docs/design/. What is built comes from the line on each component's page."""
    def built(signed: int, done: int, rework: bool) -> str:
        return f"r{signed} | " + (f"r{done}" if done else "not yet") + (", rework open" if rework else "")
    comps = components(pages)
    rows = [f"| [{x}]({top}{component_page(x)}) | {', '.join(needs(comps[x])) or 'none'} | {built(*pages[component_page(x)].standing)} |"
            for x in build_order(comps) if component_page(x) in pages]
    return [*HEAD, *rows] if rows else []


def own_lists(pages: Mapping[str, Page], files: Iterable[str]) -> dict[str, tuple[str, ...]]:
    """Page -> the list at its end. `files`: the signed contract files in docs/design/."""
    out = {INDEX: tuple(component_table(pages)), IMPLEMENTATIONS: tuple(place_table(pages))}
    for path in pages:
        if kind_of(path) == "component":
            name = path.split("/")[0]
            inside = sorted(p for p in pages if p.startswith(f"{name}/") and capability(p))
            inside += sorted(f for f in files if f.startswith(f"{name}/{CONTRACTS}/"))
            out[path] = tuple(f"- [{x.removeprefix(name + '/').removesuffix('.md')}]({x.removeprefix(name + '/')})" for x in inside)
    return out

"""A `build` change builds signed designs and decides nothing (design 4.8). Its build file names the components, their revisions and the
designs. What it has to build is what those designs changed, so everything that reads a record works for it too."""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from typing import NamedTuple

from ..markdown import Line, scan
from ..system.map import norm_path
from ..system.places import read_places
from ..util import read
from .archived import archived_changes, finished_designs
from .blocks import CONTRACTS, IMPLEMENTATIONS, component_of, component_page
from .completions import completions
from .master import Pages, find, load_master
from .record import LINES, PageChange, Record, own_record, parse_record, record_path
from .shown import Design, Replaced, on_disk, read_replaced, undo
from .state import Places, Rework, left_at, same_place
from .workspace import Change, Workspace

COLUMNS = ("Component", "Implementation", "Revision", "Designs")
HEAD = "| " + " | ".join(COLUMNS) + " |"
KEEP_HEAD = "### Must keep working"


class Target(NamedTuple):
    """A row of the table in the build file."""

    component: str
    where: str                          # the name of an implementation, or the Path of the component
    revision: int
    designs: tuple[str, ...]

    def line(self) -> str:
        return f"| {self.component} | {self.where} | r{self.revision} | {', '.join(self.designs)} |"


def targets(record: Record) -> tuple[list[Target], list[str]]:
    """(the rows, what is wrong with the table)."""
    table = [[" ".join(x.strip("*_` ").split()) for x in ln.shape.cells] for ln in record.sections.get(11, []) if ln.shape.cells and not ln.shape.rule]
    if not table or tuple(table[0]) != COLUMNS:
        return [], [f"'## Components' needs the table '{HEAD}'"]
    out, odd = [], []
    for cells in table[1:]:
        name, where, number, said = [*cells, "", "", "", ""][:4]
        designs = tuple(x.strip("` ") for x in said.split(",") if x.strip("` "))
        if not name or not where or not (number[:1] == "r" and number[1:].isdigit()) or not designs:
            odd.append(f"the row '{' | '.join(cells)}' must say the component, where it is built, its revision (r2) and the designs that are built")
        else:
            out.append(Target(name, norm_path(where), int(number[1:]), designs))
    return out, odd


class Source(NamedTuple):
    """A finished `design` change."""

    id: str
    at: str
    record: Record
    replaced: Replaced | None
    components: set[str]


@lru_cache(maxsize=512)
def _parsed(text: str) -> Record:
    return parse_record(text)


def sources(ws: Workspace) -> dict[str, Source]:
    """The finished `design` changes, the oldest first."""
    out = []
    for cid, folder, state in finished_designs(ws):
        f = record_path(ws, cid)
        if state.get("kind") == "design" and not state.get("dropped") and f.is_file():
            record, was = _parsed(read(f)), read_replaced(folder)
            names = {x for page, _ in record.changes if (x := component_of(page))} | {x.split("/")[0] for x in (was.files if was else ())}
            out.append(Source(cid, (state.get("approval") or {}).get("at", ""), record, was, names))
    return {x.id: x for x in sorted(out, key=lambda x: (x.at, x.id))}


Built = dict[str, set[tuple[str, str]]]     # design -> (component, where) of what is built from it


def _mine(c: Change) -> tuple[Built, list[Source]]:
    """(what is built, the designs it comes from)."""
    of = Built()
    for t in targets(own_record(c))[0]:
        for cid in t.designs:
            of.setdefault(cid, set()).add((t.component, t.where))
    return of, [s for cid, s in sources(c.ws).items() if cid in of] if of else []


def _concerns(pages: Pages, built: set[tuple[str, str]]) -> Callable[[str, str, str], bool]:
    """Does a page, group and block belong to what is built? An implementation that covers some requirements of a component has those, and
    all of the component that is no requirement. One that is covered nowhere, because it goes, belongs to every implementation."""
    named = {p.name: p for p in read_places(pages)}
    def concerns(page: str, group: str, key: str) -> bool:
        if page == IMPLEMENTATIONS:
            return any(where == key for _, where in built)
        name = page.split("/")[0] if group == CONTRACTS else component_of(page)
        mine = [named.get(where) for x, where in built if x == name]
        if group != "Requirements" or not any(p.takes(name or "", key) for p in named.values()):
            return bool(mine)
        return any(p is None or p.takes(name or "", key) for p in mine)
    return concerns


def load_record(c: Change) -> Record:
    """The record of a change. For a `build` change: its own file, with what the designs it builds say about its components."""
    own = own_record(c)
    if c.kind != "build":
        return own
    of, found = _mine(c)
    names = {x for of_one in of.values() for x, _ in of_one}
    keep = [x.text for s in found for x in scan(s.record.field(2, "must keep working") or "") if x.shape.entry]
    decls = dict[str, str]()
    for s in found:
        for x in scan(s.record.field(7, "contracts") or ""):
            key = x.shape.entry.split(":")[0].strip("*_` ")
            if key.split("/")[0] in names and "breaking" not in decls.get(key, ""):        # one that broke stays broken
                decls[key] = x.text
    touchy = any("yes" in x.seen.lower() for s in found for x in s.record.sections.get(6, []) if LINES[1].lower() in x.seen.lower())
    parts = {**own.sections, 2: _lines([KEEP_HEAD, "", *dict.fromkeys(keep)]), 6: _lines([f"{LINES[0]}: none", f"{LINES[1]}: {'yes' if touchy else 'no'}"]),
             7: [*own.sections.get(7, []), *(_lines(["", "### Contracts", "", *decls.values()]) if decls else [])]}
    return own._replace(sections=dict(sorted(parts.items())), changes=tuple(_net(load_master(c.ws).pages, of, found)))


def _lines(text: list[str]) -> list[Line]:
    return list(scan("\n".join(text) + "\n"))


def _net(pages: Pages, of: Built, found: list[Source]) -> list[PageChange]:
    """What the designs together change in the components that are built: each block once, against what was there before the first of them."""
    was, new = dict[tuple[str, str], bool](), dict[tuple[str, str], PageChange]()
    for s in found:
        concerns = _concerns(pages, of[s.id])
        before = {(w.page, w.key): w.text is not None for w in (s.replaced.blocks if s.replaced else ())}
        for x in s.record.changes:
            if concerns(x.page, x.block.group, x.block.key):
                key = (x.page, x.block.key)
                was.setdefault(key, before.get(key, x.block.change != "added"))
                new.pop(key, None)
                new[key] = x
    out = []
    for key, x in new.items():
        gone = x.block.change == "removed"
        if not (gone and not was[key]):
            out.append(x._replace(block=x.block._replace(change="removed" if gone else "modified" if was[key] else "added")))
    return out


def before(c: Change) -> Design:
    """The design without what this change signed, or, for a `build` change, without what it builds: what its changes are compared with."""
    now = on_disk(c.ws)
    if c.kind != "build":
        return undo(c.ws, now, read_replaced(c.dir))[0]
    of, found = _mine(c)
    pages = now.pages
    for s in reversed(found):
        now = undo(c.ws, now, s.replaced, _concerns(pages, of[s.id]))[0]
    return now


def base_hashes(c: Change) -> dict[str, str]:
    """'<page>#<block>' -> fingerprint of each block of the master that this change modifies or removes."""
    pages, out = before(c).pages, {}
    for path, b in load_record(c).changes:
        old = find(pages, path, b.key)
        if b.change in ("modified", "removed") and old:
            out[f"{path}#{b.key}"] = old.fingerprint
    return out


def _approved(state: dict) -> tuple[list[Rework], Places]:
    """(the answered table, the implementations) of a finished change."""
    a = state.get("approval") or {}
    return [Rework.model_validate(r) for r in a.get("rework", [])], a.get("places", {})


def only_designed(ws: Workspace) -> dict[str, list[str]]:
    """Finished `design` change -> its components that no finished change has built yet in every implementation."""
    there, out, states = load_master(ws).pages, dict[str, list[str]](), {cid: state for cid, _, state in finished_designs(ws)}
    done = [(t, _approved(state)[1].get(t.component, {})) for _, folder, state in archived_changes(ws) if state.get("kind") == "build" and not state.get("dropped")
            and (f := ws.archive / folder / "build.md").is_file() for t in targets(_parsed(read(f)))[0]]
    done += [(Target(x, where, 0, tuple(ids)), r.said.places.get(x, {})) for r in completions(ws) for x, at in r.said.implements.items() for where, ids in at.items()]
    for cid, s in sources(ws).items():
        rows, places = _approved(states[cid])
        def built(name: str, where: str, cid: str = cid) -> bool:
            return any(t.component == name and cid in t.designs and same_place(where, t.where, then) for t, then in done)
        if left := sorted(x for x in s.components if component_page(x) in there and not all(built(x, where) for where in left_at(x, rows, places))):
            out[cid] = left
    return out

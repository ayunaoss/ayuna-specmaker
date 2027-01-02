"""Where components are built, when that isn't simply one folder for each (design 4.9): the blocks of docs/design/implementations.md."""

from __future__ import annotations

import re
from collections.abc import Mapping

from ..markdown import scan, strip_comments
from ..model.blocks import IMPLEMENTATIONS, NAME, Block, Page
from ..model.workspace import HERE
from ..util import ID_RE, Report
from .map import Carried, Place, norm_path, path_problem

PLACE_RE = re.compile(r"Implementation:\s*`?([^`]*?)`?")
FIELD_RE = re.compile(r"\**(Project|Folders|Covers|Contracts)\**\s*:\s*(.*)", re.IGNORECASE)
CARRIED_RE = re.compile(rf"({NAME}/{NAME}):\s*`?([^`()]+?)`?(\s*\(generated\))?")
HEAD = ("| Implementation | Project | Folders | Covers |", "|---|---|---|---|")


def read_place(b: Block) -> tuple[Place, Report]:
    """The implementation in a block. Line numbers are those of the file."""
    rep, m, fields = Report(), PLACE_RE.fullmatch(b.title), dict[str, str]()
    place = Place(m[1].strip() if m else "", [], {})
    if not m or not re.fullmatch(NAME, place.name):
        rep.err(f"line {b.line}", f"'### {b.title}' must read '### Implementation: <name>', with a kebab-case name")
    for x in scan(b.text)[1:]:
        if x.kind or not x.seen.strip():
            continue
        at, f = f"line {b.line + x.no - 1}", FIELD_RE.fullmatch(x.shape.entry) if not x.shape.indent else None
        if not f:
            rep.err(at, f"'{x.seen.strip()[:60]}' in the implementation '{place.name}' is none of its fields (Project, Folders, Covers, Contracts)")
        elif f[1].lower() in fields:
            rep.err(at, f"the implementation '{place.name}' sets '{f[1]}' twice")
        else:
            fields[f[1].lower()] = strip_comments(f[2]).strip()
    place.project = fields.get("project", HERE).strip("` ") or HERE
    if not re.fullmatch(NAME, place.project):
        rep.err(f"line {b.line}", f"the implementation '{place.name}' names the project '{place.project}': write `{HERE}` for the project of the design, or the kebab-case "
                "name that the other project gives itself in its project.md")
    place.folders = [norm_path(x) for x in fields.get("folders", "").split(",") if x.strip(" `")]
    if not place.folders:
        rep.err(f"line {b.line}", f"the implementation '{place.name}' needs '- Folders: `<folder>`', or more of them with commas")
    for folder in place.folders:
        if problem := path_problem(folder):
            rep.err(f"line {b.line}", f"the implementation '{place.name}': Folders {problem}")
    place.contracts = _carried(fields.get("contracts", ""), place.name, f"line {b.line}", rep)
    place.covers = _covers(fields.get("covers", ""), place.name, f"line {b.line}", rep)
    return place, rep


def _covers(said: str, name: str, at: str, rep: Report) -> dict[str, tuple[str, ...]]:
    """`lib-a, setup: DEP-01, DEP-02` -> component -> its requirements that are built here; none: all of them."""
    out, now = dict[str, tuple[str, ...]](), ""
    for x in (x.strip(" `") for x in said.split(",")):
        first, colon, more = (y.strip(" `") for y in x.partition(":"))
        if re.fullmatch(ID_RE, x) and out.get(now):
            out[now] = (*out[now], x)
        elif not re.fullmatch(NAME, first) or colon and not re.fullmatch(ID_RE, more):
            rep.err(at, f"the implementation '{name}': can't read '{x}' in Covers; write component names, or `<component>: <ID>, <ID>` for some of its requirements")
        elif first in out:
            rep.err(at, f"the implementation '{name}' covers '{first}' twice")
        else:
            now, out[first] = first, (more,) if colon else ()
    return out


def _carried(said: str, name: str, at: str, rep: Report) -> dict[str, Carried]:
    """`lib-a/api: src/api.yaml, lib-a/events: src/events.py (generated)` -> contract -> the file that carries it."""
    out = dict[str, Carried]()
    for x in (x.strip() for x in said.split(",") if x.strip(" -")):
        if not (m := CARRIED_RE.fullmatch(x)):
            rep.err(at, f"the implementation '{name}': can't read '{x}' in Contracts; write `<component>/<contract>: <file>`, with `(generated)` after a file that is no copy")
        elif m[1] in out:
            rep.err(at, f"the implementation '{name}' names the contract '{m[1]}' twice")
        elif problem := path_problem(path := norm_path(m[2])):
            rep.err(at, f"the implementation '{name}': the file of '{m[1]}' {problem}")
        else:
            out[m[1]] = Carried(path, not m[3])
    return out


def read_places(pages: Mapping[str, Page]) -> list[Place]:
    return [read_place(b)[0] for b in pages[IMPLEMENTATIONS].blocks] if IMPLEMENTATIONS in pages else []


def place_table(pages: Mapping[str, Page]) -> list[str]:
    rows = [f"| {p.name} | {p.project} | {', '.join(f'`{x}`' for x in p.folders)} | {covered(p)} |" for p in read_places(pages)]
    return [*HEAD, *rows] if rows else []


def covered(p: Place) -> str:
    return ", ".join(f"{x}: {', '.join(ids)}" if ids else x for x, ids in p.covers.items())

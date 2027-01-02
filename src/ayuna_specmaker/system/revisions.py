"""The design of one component as a whole, so that a change of it can be counted (design 4.7): the pages and contracts in its
folder, and the blocks of the overall design that apply to it."""

from __future__ import annotations

import re
from collections.abc import Mapping

from ..markdown import scan
from ..model.blocks import CONTRACTS, INDEX, Block, Page, component_of, kind_of
from ..model.building import before, load_record
from ..model.master import apply_changes
from ..model.shown import Design
from ..model.workspace import Change
from ..util import Report, digest
from .drafts import files_after
from .order import components

WIDE = ("Cross-cutting", "Technology and deployment", "Key decisions")      # groups of index.md whose blocks apply to components
APPLIES_RE = re.compile(r"[*_`]*Applies to[*_`]*\s*:[*_`]*\s*(.*)", re.IGNORECASE)


def applies_to(b: Block) -> list[str] | None:
    """The components in its line `Applies to: ...`. None: all of them, which is also meant without the line."""
    said = next((m[1] for x in scan(b.text)[1:] if not x.kind and (m := APPLIES_RE.fullmatch(x.shape.entry or x.seen.strip()))), "all")
    names = [x.strip(" `*_.") for x in said.split(",")]
    return None if "all" in names else [x for x in names if x]


def names_components(b: Block) -> bool:
    """Has it a line `Applies to:`? In Structure only such a block concerns components; the others describe."""
    return any(not x.kind and APPLIES_RE.fullmatch(x.shape.entry or x.seen.strip()) for x in scan(b.text)[1:])


def concerns(b: Block, name: str) -> bool:
    """Does this block of index.md apply to the component?"""
    return (b.group in WIDE or b.group == "Structure" and names_components(b)) and ((said := applies_to(b)) is None or name in said)


def check_applies(pages: Mapping[str, Page], rep: Report) -> None:
    known = components(pages)
    for b in pages[INDEX].blocks if INDEX in pages else ():
        if b.group not in (*WIDE, "Structure") or (said := applies_to(b)) is None:
            continue
        if not said:
            rep.err(INDEX, f"'{b.title}': 'Applies to:' is empty; write `all`, or the names of components")
        for name in said:
            if name not in known:
                rep.err(INDEX, f"'{b.title}' applies to '{name}', which is no component")


def designs(d: Design) -> dict[str, str]:
    """Component -> fingerprint of its design."""
    out = {}
    for name in components(d.pages):
        parts = {f"{path}#{b.group}#{b.key}": b.fingerprint for path, page in d.pages.items() for b in page.blocks
                 if component_of(path) == name or (kind_of(path) == INDEX and concerns(b, name))}
        out[name] = digest(parts | {f: digest(text) for f, text in d.files.items() if f.startswith(f"{name}/{CONTRACTS}/")})
    return out


def design_after(c: Change) -> Design:
    """docs/design/ as this change leaves it, whether its signature put it there already or not."""
    was = before(c)
    pages = apply_changes(c.ws, was.pages, load_record(c).changes, c.id)[0]
    return Design(pages, files_after(was.files, pages, c.p(CONTRACTS)))


def new_designs(c: Change) -> dict[str, dict]:
    """Component -> its new revision, for each one whose design this change alters. A `build` change alters none."""
    if c.kind == "build":
        return {}
    old, new = designs(before(c)), designs(design_after(c))
    return {name: {"fingerprint": x, "new": name not in old} for name, x in sorted(new.items()) if old.get(name) != x}

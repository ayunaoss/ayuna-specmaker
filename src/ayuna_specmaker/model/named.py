"""The parts of the design that a story names in its line `**Design**: D2, EXP-01, billing/export Data`."""

from __future__ import annotations

import re
from typing import NamedTuple

from ..util import ID_RE, read
from .blocks import COMPONENTS, README, Block, area_page, groups_of
from .master import load_master
from .record import REF_RE, Record, decisions, load_record, parse_record, record_path
from .workspace import Change

FORMS = "D2, <change>/D1, EXP-01, EXP-01.2, a page and its group (billing/export Data), a block (billing/export#export file), or Build"
ITEM_RE = re.compile(rf"({ID_RE})(\.\d{{1,3}})?")
PAGES = {"readme": README, "components": COMPONENTS}


class Part(NamedTuple):
    title: str
    text: str


def split_names(line: str) -> list[str]:
    """The entries of the line. The title of a block may hold a comma, so an entry with `#` takes the rest up to the
    next entry that can stand alone."""
    out: list[str] = []
    for x in (x.strip().strip("`").strip() for x in line.split(",")):
        if out and "#" in out[-1] and x and not re.match(rf"(?:D\d+|{ID_RE}|Build|[a-z0-9-]+/)", x):
            out[-1] += f", {x}"
        elif x:
            out.append(x)
    return out


def find_part(change: Change, name: str) -> Part | None:
    """What the name stands for: the text as it will be after this change, else the text of the master."""
    record = load_record(change)
    if name.lower() == "build":
        text = record.text(7).strip()
        return Part("Build (section 7)", text) if text else None
    if re.fullmatch(r"D\d+", name):
        return _decision(record, name, name)
    if m := REF_RE.fullmatch(name):
        f = record_path(change.ws, m[1])
        return _decision(parse_record(read(f)), m[2], name) if f.is_file() else None
    if m := ITEM_RE.fullmatch(name):
        return _requirement(change, record, m[1], name)
    return _of_page(change, record, name)


def _decision(record: Record, did: str, name: str) -> Part | None:
    found = next((d for d in decisions(record) if d.id == did), None)
    return Part(f"Decision {name}", found.text.strip()) if found else None


def _requirement(change: Change, record: Record, rid: str, name: str) -> Part | None:
    mine = next(((page, b) for page, b in record.changes if b.group == "Requirements" and b.key == rid), None)
    old = next(((page, b) for page, p in load_master(change.ws).pages.items() for b in p.blocks if b.group == "Requirements" and b.key == rid), None)
    found = mine or old
    if not found or (name != rid and not re.search(rf"\[{re.escape(name)}\]", found[1].text)):
        return None
    page, b = found
    return Part(f"{rid} ({page}{', ' + b.change if b.change else ''})", b.text.strip())


def _of_page(change: Change, record: Record, name: str) -> Part | None:
    """`<page> <Group>` or `<page>#<block>`; a page is a capability, or README or components."""
    m = re.fullmatch(r"([\w./-]+)(?:#(.+)|\s+(\S.*))", name)
    if not m:
        return None
    short = m[1].removesuffix(".md").removeprefix("areas/")
    page = PAGES.get(short.lower()) or area_page(short)
    if groups_of(page) is None:
        return None
    blocks: dict[str, Block] = {}
    living = load_master(change.ws).pages.get(page)
    for b in [*(living.blocks if living else ()), *(b for p, b in record.changes if p == page)]:
        blocks[b.key] = b
    want = " ".join((m[2] or m[3]).strip("`").lower().split())
    hits = [b for b in blocks.values() if want == (b.key.lower() if m[2] else b.group.lower())]
    text = "\n".join((f"({b.change})\n" if b.change else "") + b.text.strip() + "\n" for b in hits).strip()
    return Part(f"{page}{' - ' + (m[2] or m[3])}", text) if hits else None

"""The parts of the design that a story names in its line `**Design**: D2, EXP-01, billing/export Data`."""

from __future__ import annotations

import re
from typing import NamedTuple

from ..system.contracts import change_contracts, contract_paths
from ..system.drafts import contract_of, draft_files
from ..util import ID_RE, read
from .blocks import CONTRACTS, IMPLEMENTATIONS, INDEX, NAME, Block, component_page, groups_of
from .building import before, load_record
from .record import REF_RE, Record, decisions, parse_record, record_path
from .shown import on_disk
from .workspace import Change

FORMS = "D2, <change>/D1, EXP-01, EXP-01.2, a page and its group (billing/export Data), a block (billing/export#export file), a contract (billing/api), or Build"
ITEM_RE = re.compile(rf"({ID_RE})(\.\d{{1,3}})?")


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
    return _contract(change, name) or _of_page(change, record, name)


def _contract(change: Change, name: str) -> Part | None:
    """`<component>/<contract>`: where it is, how it changes, and its interface files, those of this change first."""
    m, decls, _ = change_contracts(change)
    if name not in (paths := contract_paths(m)):
        return None
    signed = (on_disk(change.ws) if change.kind == "build" else before(change)).files
    def of(files: dict[str, str]) -> dict[str, str]:
        return {p: text for p, text in files.items() if "/".join(contract_of(p)) == name}
    files = of({p: read(f) for p, f in draft_files(change.p(CONTRACTS)).items()}) or of({p.replace(f"/{CONTRACTS}/", "/", 1): text for p, text in signed.items()})
    kind, why = decls.get(name, ("", None))
    return Part(f"Contract {name}" + (f" ({kind})" if kind else ""), "\n\n".join([
        f"Path: {paths[name]}" + (f"\nThis change: {kind}" + (f" ({why})" if why else "") if kind else ""), *(f"{p}:\n\n{text.rstrip()}" for p, text in files.items())]))


def _decision(record: Record, did: str, name: str) -> Part | None:
    found = next((d for d in decisions(record) if d.id == did), None)
    return Part(f"Decision {name}", found.text.strip()) if found else None


def _requirement(change: Change, record: Record, rid: str, name: str) -> Part | None:
    mine = next(((page, b) for page, b in record.changes if b.group == "Requirements" and b.key == rid), None)
    old = next(((page, b) for page, p in before(change).pages.items() for b in p.blocks if b.group == "Requirements" and b.key == rid), None)
    found = mine or old
    if not found or (name != rid and not re.search(rf"\[{re.escape(name)}\]", found[1].text)):
        return None
    page, b = found
    return Part(f"{rid} ({page}{', ' + b.change if b.change else ''})", b.text.strip())


def _of_page(change: Change, record: Record, name: str) -> Part | None:
    """`<page> <Group>` or `<page>#<block>`; a page is a capability such as lib-a/parsing, a component, index or implementations."""
    m = re.fullmatch(r"([\w./-]+)(?:#(.+)|\s+(\S.*))", name)
    if not m:
        return None
    short = m[1].removesuffix(".md")
    page = component_page(short) if re.fullmatch(NAME, short) and f"{short}.md" not in (INDEX, IMPLEMENTATIONS) else f"{short}.md"
    if groups_of(page) is None:
        return None
    blocks: dict[str, Block] = {}
    living = before(change).pages.get(page)
    for b in [*(living.blocks if living else ()), *(b for p, b in record.changes if p == page)]:
        blocks[b.key] = b
    want = " ".join((m[2] or m[3]).strip("`").lower().split())
    hits = [b for b in blocks.values() if want == (b.key.lower() if m[2] else b.group.lower())]
    text = "\n".join((f"({b.change})\n" if b.change else "") + b.text.strip() + "\n" for b in hits).strip()
    return Part(f"{page}{' - ' + (m[2] or m[3])}", text) if hits else None

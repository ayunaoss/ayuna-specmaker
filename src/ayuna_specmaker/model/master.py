"""The master design in docs/design/: read all its pages, and update it with the changes of a record (design 3.6)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple

from ..util import read
from .blocks import AREA_RE, COMPONENTS, README, Block, Page, area_page, capability, groups_of, read_page, write_page
from .record import PageChange, load_record
from .workspace import Change, Workspace

UNCOVERED = Block("Not covered yet", "### Everything else\n\nThis project isn't described here yet. Read the code.\n")
KNOWN = "### Known differences\n"          # holds accepted departures that belong to no block
Pages = dict[str, Page]


class Master(NamedTuple):
    pages: Pages
    odd: dict[str, list[tuple[int, str]]]    # page -> (line, problem): it can't be written again without loss


class Known(NamedTuple):
    """An accepted departure of the code from a block, or from none."""

    page: str
    key: str
    text: str


def page_files(ws: Workspace) -> list[str]:
    """The pages that exist, without the records."""
    areas = ws.design / "areas"
    found = [area_page(f.relative_to(areas).as_posix()[:-3]) for f in sorted(areas.rglob("*.md"))] if areas.is_dir() else []
    return [p for p in (README, COMPONENTS) if (ws.design / p).is_file()] + [p for p in found if AREA_RE.fullmatch(p)]


def load_master(ws: Workspace) -> Master:
    return read_pages({p: read(ws.design / p) for p in page_files(ws)})


def read_pages(texts: dict[str, str]) -> Master:
    out = Master({}, {})
    for path, text in texts.items():
        out.pages[path], odd = read_page(path, text)
        if odd:
            out.odd[path] = odd
    return out


def has_master(ws: Workspace) -> bool:
    """Has docs/design/ its first page, as the script writes it?"""
    f = ws.design / README
    return f.is_file() and is_master_page(read(f))


def is_master_page(text: str) -> bool:
    page, odd = read_page(README, text)
    return bool(page.blocks) and not odd


def new_readme(ws: Workspace) -> Page:
    return Page(ws.project.name, (UNCOVERED,), tuple(p for p in page_files(ws) if capability(p)))


def new_page(ws: Workspace, path: str) -> Page:
    return new_readme(ws) if path == README else Page(capability(path) or "Components", ())


def find(pages: Pages, path: str, key: str) -> Block | None:
    return next((b for b in pages[path].blocks if b.key == key), None) if path in pages else None


def base_hashes(change: Change) -> dict[str, str]:
    """'<page>#<block>' -> fingerprint of each block of the master that this change modifies or removes."""
    pages = load_master(change.ws).pages
    out = {}
    for path, b in load_record(change).changes:
        old = find(pages, path, b.key)
        if b.change in ("modified", "removed") and old:
            out[f"{path}#{b.key}"] = old.fingerprint
    return out


def apply_changes(ws: Workspace, pages: Pages, changes: Iterable[PageChange], cid: str,
                  known: Iterable[Known] = ()) -> tuple[Pages, list[str], list[str]]:
    """(the pages after the change, a log line per block, problems). It adds, replaces or removes exactly the given
    blocks, and nothing is written."""
    out, log, problems = dict(pages), [], []
    for path, new in changes:
        if new.group not in (groups_of(path) or ()) or not new.change:
            problems.append(f"{path}: '{new.title}' has no place in the master")
            continue
        page = out.get(path) or new_page(ws, path)
        at = next((k for k, b in enumerate(page.blocks) if b.key == new.key), None)
        blocks = list(page.blocks)
        if new.change == "added":
            if at is not None:
                problems.append(f"{path}: '{new.title}' is there already")
                continue
            blocks.append(new._replace(change="", line=0, by=cid))
        elif at is None or blocks[at].group != new.group:
            problems.append(f"{path}: '{new.title}' is not there" + (f" under '{new.group}'" if at is not None else ""))
            continue
        elif new.change == "modified":
            blocks[at] = new._replace(change="", line=0, by=cid, known=blocks[at].known)
        else:
            del blocks[at]
        out[path] = page._replace(blocks=tuple(blocks))
        log.append(f"{new.change:8s} {path}: {new.title}")
    for d in known:
        _add_known(ws, out, d, log)
    return finish(out), log, problems


def _add_known(ws: Workspace, pages: Pages, d: Known, log: list[str]) -> None:
    path = d.page if find(pages, d.page, d.key) else README
    page = pages.get(path) or new_page(ws, path)
    block = find(pages, path, d.key) if path == d.page else None
    if not block:
        rest = Block("Not covered yet", KNOWN)
        block = find(pages, README, rest.key)
        if not block:
            block, page = rest, page._replace(blocks=(*page.blocks, rest))
    text = " ".join(d.text.split())
    pages[path] = page._replace(blocks=tuple(
        b._replace(known=(*b.known, text)) if b is block and text not in b.known else b for b in page.blocks))
    log.append(f"noted    {path}: {block.title}: known difference")


def finish(pages: Pages) -> Pages:
    """Without pages that lost their last block, and with the list of area pages brought up to date."""
    out = {p: page for p, page in pages.items() if page.blocks or p == README}
    if README in out:
        out[README] = out[README]._replace(pages=tuple(sorted(p for p in out if capability(p))))
    return out


def differences(before: Pages, after: Pages, changes: Iterable[PageChange], texts: dict[str, str]) -> list[str]:
    """Reads the texts to be written again, as a second look: every approved block is there word for word, and
    nothing else changed but the lines of the script."""
    problems = []
    now = read_pages({**{p: write_page(p, page) for p, page in after.items() if p not in texts}, **texts})
    problems += [f"{p} line {n}: {what}" for p, odd in now.odd.items() for n, what in odd]
    ours = {(p, b.key): b for p, b in changes}
    for (path, key), b in ours.items():
        got = find(now.pages, path, key)
        if b.change == "removed" and got:
            problems.append(f"{path}: '{b.title}' is still there")
        elif b.change != "removed" and (not got or (got.text, got.group) != (b.text, b.group)):
            problems.append(f"{path}: '{b.title}' differs from the approved text")
    def others(pages: Pages) -> dict[tuple[str, str], list[tuple[str, str, str]]]:
        out: dict[tuple[str, str], list[tuple[str, str, str]]] = {}
        for p, page in pages.items():
            for b in page.blocks:
                if (p, b.key) not in ours and b.text != KNOWN:
                    out.setdefault((p, b.group), []).append((page.title, b.text, b.by))
        return out
    if others(before) != others(now.pages):
        problems.append("a block that this change doesn't name would change")
    return problems

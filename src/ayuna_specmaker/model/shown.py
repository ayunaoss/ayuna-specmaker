"""What a signed design put into docs/design/, and what stood there before (design 3.7). The master shows the latest signed design, so
a change needs the earlier text to say what it changes, and a drop puts that text back."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Literal, NamedTuple

from pydantic import ValidationError

from ..util import die, digest, read, sha256
from .blocks import CONTRACTS, Block, Page, groups_of, read_page, write_page
from .master import Pages, contract_files, find, finish, load_master, new_page
from .record import PageChange
from .state import Strict, first_problem
from .workspace import Change, Workspace

FILE = "replaced.json"


class Design(NamedTuple):
    """The pages of docs/design/ and its signed contract files."""

    pages: Pages
    files: dict[str, str]


class WasBlock(Strict):
    """A block that a signed design changed."""

    page: str
    key: str
    group: str
    title: str                          # of the page
    text: str | None                    # as it was before; None: it wasn't there
    after: str | None                   # the block before it in its group
    known: list[str]
    by: str
    built: bool
    put: str                            # the fingerprint of what the design put there, "" when it took the block away


class WasFile(Strict):
    """The same for a signed contract file."""

    text: str | None
    put: str


class Replaced(Strict):
    format: Literal[1] = 1
    blocks: list[WasBlock]
    files: dict[str, WasFile]


def on_disk(ws: Workspace) -> Design:
    return Design(load_master(ws).pages, {f: read(ws.design / f) for f in contract_files(ws)})


def read_replaced(folder: Path) -> Replaced | None:
    f = folder / FILE
    if not f.is_file():
        return None
    try:
        return Replaced.model_validate_json(f.read_bytes())
    except ValidationError as e:
        die(f"{folder.name}/{FILE} can't be read ({first_problem(e)}): restore it from Git")


def file_digest(c: Change) -> str | None:
    f = c.p(FILE)
    return sha256(f) if f.is_file() else None


def as_text(r: Replaced) -> str:
    return r.model_dump_json(indent=2) + "\n"


def replaced_by(before: Design, after: Design, changes: list[PageChange]) -> Replaced:
    """What this design replaces, to keep beside the statement."""
    blocks = []
    for path, b in changes:
        old, page = find(before.pages, path, b.key), before.pages.get(path)
        new = find(after.pages, path, b.key)
        group = [x for x in page.blocks if x.group == (old or b).group] if page else []
        at = group.index(old) if old else 0
        blocks.append(WasBlock(page=path, key=b.key, group=b.group, title=(page or after.pages.get(path) or Page("", ())).title,
                               text=old.text if old else None, after=group[at - 1].key if old and at else None, known=list(old.known) if old else [],
                               by=old.by if old else "", built=old.built if old else True, put=new.fingerprint if new else ""))
    names = sorted(f for f in before.files.keys() | after.files.keys() if before.files.get(f) != after.files.get(f))
    return Replaced(blocks=blocks, files={f: WasFile(text=before.files.get(f), put=digest(after.files[f]) if f in after.files else "") for f in names})


def undo(ws: Workspace, now: Design, was: Replaced | None, only: Callable[[str, str, str], bool] | None = None) -> tuple[Design, list[str]]:
    """(the design without what this change put there, what a later design changed since and is left as it is). `only`: does it concern this page,
    group and block?"""
    if was is None:
        return now, []
    pages, files, later = dict(now.pages), dict(now.files), list[str]()
    for w in reversed(was.blocks):
        if only and not only(w.page, w.group, w.key):
            continue
        here = find(pages, w.page, w.key)
        if (here.text if here else None) == w.text:
            continue
        if (here.fingerprint if here else "") != w.put:
            later.append(f"{w.page}: '{here.title if here else w.key}'")
            continue
        pages[w.page] = _put_back(pages.get(w.page) or new_page(ws, w.page)._replace(title=w.title), w, here)
    for f, x in was.files.items():
        if only and not only(f, CONTRACTS, f) or files.get(f) == x.text:
            continue
        if (digest(files[f]) if f in files else "") != x.put:
            later.append(f)
        elif x.text is None:
            files.pop(f, None)
        else:
            files[f] = x.text
    return Design(finish(pages, files), files), later


def _put_back(page: Page, w: WasBlock, here: Block | None) -> Page:
    blocks = list(page.blocks)
    at = blocks.index(here) if here else None
    if at is not None:
        del blocks[at]
    if w.text is not None:
        if at is None:
            first = next((k + 1 for k, b in enumerate(blocks) if b.group == w.group and b.key == w.after), None)
            at = first if first is not None else next((k for k, b in enumerate(blocks) if b.group == w.group), len(blocks))
        blocks.insert(at, Block(w.group, w.text, known=here.known if here else tuple(w.known), by=w.by, built=w.built))
    return page._replace(blocks=tuple(blocks))


def texts(ws: Workspace, want: Design) -> dict[str, str | None]:
    """What has to be written so that docs/design/ holds this design: path -> text, None for a file that goes."""
    now = on_disk(ws)
    out: dict[str, str | None] = {p: write_page(p, page) for p, page in want.pages.items() if page != now.pages.get(p)}
    out |= {f: text for f, text in want.files.items() if now.files.get(f) != text}
    return out | dict.fromkeys([*(now.pages.keys() - want.pages.keys()), *(now.files.keys() - want.files.keys())])


def plain(page: Page) -> Page:
    """A page without what the script says about how far it is built."""
    return page._replace(state="", listed=(), blocks=tuple(b._replace(built=True) for b in page.blocks))


def same_design(path: str, a: str, b: str) -> bool:
    """Do two texts of a page say the same, apart from the script's marks? A page that isn't as the script writes it is compared as it is."""
    def of(text: str) -> str:
        page, odd = read_page(path, text)
        return text if odd or groups_of(path) is None or write_page(path, page) != text else write_page(path, plain(page))
    return a == b or of(a) == of(b)


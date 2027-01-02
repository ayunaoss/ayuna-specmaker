"""What signed designs did to docs/design/, done again from the base of a pull request (design 8.5, rule 5). Each block must hold the
text whose fingerprint a statement covers, in the place where the script puts it."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from ..approvals.statement import approved
from ..checks.changes import open_departures
from ..linked.reported import departures_of, in_order
from ..model.blocks import Block
from ..model.completions import completion_folders
from ..model.master import apply_changes
from ..model.record import PageChange
from ..model.shown import Design, Replaced, on_disk, read_replaced, undo
from ..model.workspace import Change, Workspace
from ..util import Report, digest


class Texts:
    """Every text that a block or a contract file has now or had before, by its fingerprint."""

    def __init__(self, now: Design, all_replaced: list[Replaced]) -> None:
        self.blocks = {b.fingerprint: b.text for page in now.pages.values() for b in page.blocks}
        self.blocks |= {Block(w.group, w.text).fingerprint: w.text for r in all_replaced for w in r.blocks if w.text is not None}
        self.files = {digest(t): t for t in (*now.files.values(), *(x.text for r in all_replaced for x in r.files.values() if x.text is not None))}


def _signed_at(c: Change) -> float:
    return max((datetime.fromisoformat(s.at).timestamp() for _, s in approved(c) if s.design), default=0.0)


def replay(before: Workspace, now: Workspace, touched: list[Change], folder_before: Callable[[Change], Path | None], archived: list[Change],
           rep: Report) -> Design:
    """docs/design/ as it must be. What can't be done again is an error."""
    here = {c.id: read_replaced(c.dir) for c in touched}
    texts, d = Texts(on_disk(now), [r for r in here.values() if r]), on_disk(before)
    order = sorted(touched, key=lambda c: (_signed_at(c), c.id))
    again = []
    for c in reversed(order):
        folder = folder_before(c)
        was, new = read_replaced(folder) if folder else None, here[c.id]
        if was == new and not c.state["dropped"]:
            continue
        again.append(c)
        d, later = undo(before, d, was)
        for x in later:
            rep.err(c.id, f"replaced a design that main has changed since ({x}): merge the base, and take its design in with `amend`")
    for c in reversed(again):
        r = here[c.id]
        if r and not c.state["dropped"]:
            d = _put(before, d, c, r, texts, rep)
    for c in archived:
        if known := open_departures(c):
            d = d._replace(pages=apply_changes(before, d.pages, (), c.id, known, d.files)[0])
    had = {x.relative_to(before.root) for x in completion_folders(before)}
    for folder in in_order([x for x in completion_folders(now) if x.relative_to(now.root) not in had]):
        if known := departures_of(folder):
            d = d._replace(pages=apply_changes(before, d.pages, (), folder.name, known, d.files)[0])
    return d


def _put(ws: Workspace, d: Design, c: Change, r: Replaced, texts: Texts, rep: Report) -> Design:
    changes, files = list[PageChange](), dict(d.files)
    for w in r.blocks:
        text = texts.blocks.get(w.put) if w.put else w.text
        if text is None:
            rep.err(f"docs/design/{w.page}", f"'{w.key}' isn't the text that '{c.id}' signed: restore it from Git")
            continue
        changes.append(PageChange(w.page, Block(w.group, text, change="added" if w.text is None else "modified" if w.put else "removed")))
    for f, x in r.files.items():
        if not x.put:
            files.pop(f, None)
        elif x.put in texts.files:
            files[f] = texts.files[x.put]
        else:
            rep.err(f"docs/design/{f}", f"isn't the contract that '{c.id}' signed: restore it from Git")
    pages, _, problems = apply_changes(ws, d.pages, changes, c.id, contracts=files)
    for x in problems:
        rep.err(c.id, f"its signed design can't be repeated from the base: {x}; merge the base, and take its design in with `amend`")
    return Design(pages, files)

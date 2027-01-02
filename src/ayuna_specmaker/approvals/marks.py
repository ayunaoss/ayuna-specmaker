"""The lines on the pages of docs/design/ that say how far each component and each block is built (design 3.7). They follow from
signed statements, so the script can write them again at any time."""

from __future__ import annotations

from ..model.blocks import INDEX, component_of, component_page, kind_of
from ..model.master import Pages, finish
from ..model.shown import Design, on_disk, texts
from ..model.workspace import Workspace
from ..system.places import read_places
from .progress import State, Works, state_of, waiting_designs, works


def state_line(s: State, top: str = "../") -> str:
    rework = ", ".join(f"[{x}]({top}decisions/{x}.md)" for x in s.rework)
    return (f"Signed: r{s.signed}. Built: " + (f"r{s.built}." if s.built else "not yet.") + (f" Rework: open, from {rework}." if rework else "")
            + (f" Not finished in: {', '.join(s.places)}." if s.places else ""))


def marked(pages: Pages, files: dict[str, str], found: Works) -> Pages:
    """The pages with what these statements say. A block of the overall design is built when every component of its change is."""
    waits, out = {cid: {x for x in names if component_page(x) in pages} for cid, names in waiting_designs(found).items()}, Pages()
    open_ids = {w.id for w in found.values() if w.open}
    places = read_places(pages)
    for path, page in pages.items():
        name = component_of(path)
        def built(by: str, name: str | None = name) -> bool:
            return by not in waits or not (name in waits[by] if name else waits[by] or by in open_ids)
        blocks = tuple(b._replace(built=built(b.by)) for b in page.blocks)
        line = state_line(state_of(found, name, [p.name for p in places if name in p.covers])) if name and kind_of(path) == "component" else ""
        out[path] = page._replace(blocks=blocks, state=line)
    return finish(out, files)


def stale(ws: Workspace) -> list[str]:
    """Pages whose lines aren't what the statements say, for example after a merge of two branches."""
    now = on_disk(ws)
    want = marked(now.pages, now.files, works(ws))
    return [p for p in sorted(want, key=lambda p: (p != INDEX, p)) if want[p] != now.pages[p]]


def renewed(ws: Workspace) -> dict[str, str | None]:
    """Path -> text of the pages whose lines have to be written again."""
    now = on_disk(ws)
    want = marked(now.pages, now.files, works(ws))
    return texts(ws, Design({**now.pages, **want}, now.files)) if want != now.pages else {}

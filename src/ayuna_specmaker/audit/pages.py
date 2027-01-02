"""Only signed designs change the master: they are repeated from the base and compared (design 8.5, rules 5 and 6)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from ..approvals.moved import MOVED, read_moved
from ..model.blocks import INDEX, Page, read_page
from ..model.header import FINISHED
from ..model.layout10 import ROADMAP, is_old, new_charter, new_layout, old_files
from ..model.master import has_master, is_master_page, new_index
from ..model.oldrecords import OLD_FILE, fingerprint, load_old
from ..model.record import record_ids, record_path
from ..model.shown import same_design, texts
from ..model.workspace import MASTER_PAGE_RE, Change, Workspace
from ..system.guarded import guarded
from ..util import Report, read, sha256
from .project import Project
from .replay import replay

Texts = dict[str, str]


def _pages(ws: Workspace) -> Texts:
    """Every page that belongs to the master by its name, also one that specmaker wouldn't read."""
    found = {f.relative_to(ws.project).as_posix(): f for f in sorted(ws.design.rglob("*")) if f.is_file()} if ws.design.is_dir() else {}
    return {path.removeprefix("docs/design/"): f.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n") for path, f in found.items()
            if MASTER_PAGE_RE.fullmatch(path) and not path.startswith("docs/design/decisions/") and path != f"docs/design/{ROADMAP}"}


def check_pages_written(p: Project, before: Workspace, touched: list[Change], folder_before: Callable[[Change], Path | None], archived: list[Change],
                        rep: Report) -> None:
    for cid in record_ids(p.ws):            # the update links to them
        f = record_path(before, cid)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(record_path(p.ws, cid).read_bytes())
    if is_old(before) and not is_old(p.ws):
        _repeat_move(p, before, rep)
    index = before.design / INDEX
    first = not index.is_file() or not is_master_page(read(index))
    for page, text in texts(before, replay(before, p.ws, touched, folder_before, archived, rep)).items():
        f = before.design / page
        if text is None:
            f.unlink(missing_ok=True)
        else:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
    want, now = _pages(before), _pages(p.ws)
    for page in sorted(want.keys() | now.keys()):
        if want.get(page) == now.get(page) or (page in want and page in now and same_design(page, want[page], now[page])):
            continue
        if first and page == INDEX and page in now and _content(read_page(page, now[page])[0]) == _content(new_index(p.ws)):
            continue                        # as `init` writes it; its title is the folder's name, which differs between clones
        where = f"docs/design/{page}"
        rep.err(where, "differs from what the signed designs say; docs/design/ changes only with the signature on a design"
                + (" (if main changed since, merge main, and take its design in with `amend`)" if touched else ""))


def _content(page: Page) -> list[tuple]:
    return [(b.group, b.text.strip(), b.known, b.by) for b in page.blocks]


def _repeat_move(p: Project, before: Workspace, rep: Report) -> None:
    """Lays the copy of the base out as `update` did, with the components that the person named. Any page that says something else
    than before then differs from it."""
    said, problem = read_moved(p.ws)
    if not said:
        rep.err(MOVED, f"{problem}, so nobody confirmed the new layout of the design: a person moves it with `specmaker update`")
        return
    files, roadmap = old_files(before), before.root / ROADMAP
    here = {f.relative_to(before.project).as_posix(): sha256(f) for f in [*(before.design / x for x in files), *([roadmap] if roadmap.is_file() else [])]}
    if here != said.before:
        rep.err(MOVED, "the base holds another design than the one that was moved: take the move back, merge the base, and run `specmaker update` again")
        return
    new = new_layout({x: read(before.design / x) for x in files}, said.chosen, said.described)
    for x in new.problems:
        rep.err(MOVED, x)
    was = before.root / "project.md"
    if guarded(read(p.ws.root / "project.md")) != guarded(new_charter(read(was) if was.is_file() else "", new)):
        rep.err("project.md", "its shared paths or the gates of components differ from those in components.md before the move: edit them in a pull request of its own")
    for x in files:
        (before.design / x).unlink()
    for path, text in new.pages.items():
        f = before.design / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    if roadmap.is_file():
        roadmap.rename(before.design / ROADMAP)
    for name in said.described:
        rep.warn(MOVED, f"the move describes the component '{name}', which no record holds; whoever confirmed the move confirmed that too")


def check_old_list(p: Project, before: Workspace, rep: Report) -> None:
    """The list of old records is written once, by the pull request that starts again, from records that main had."""
    was, now, had = load_old(before), load_old(p.ws), (before.root / OLD_FILE).is_file()
    if not had:
        if now and (before.root / "project.md").is_file() and has_master(before):
            rep.err(OLD_FILE, "is new, but the base has a workspace already: only `init` writes it, when a project starts again")
        for cid, e in now.items():
            f = record_path(before, cid)
            if not f.is_file() or fingerprint(read(f)) != e.get("fingerprint"):
                rep.err(OLD_FILE, f"lists '{cid}', which was not on main like this before, so it is no old record")
        return
    for cid in sorted(was.keys() | now.keys()):
        old, new = was.get(cid), now.get(cid)
        if old == new:
            continue
        note = old is not None and new is not None and "dropped" not in old and old.get("status") not in FINISHED \
            and {k: v for k, v in new.items() if k != "dropped"} == old
        if not note:
            rep.err(OLD_FILE, f"the entry of '{cid}' was changed; only a note that it is dropped can be added: restore it from Git")

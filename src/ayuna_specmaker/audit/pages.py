"""Only `archive` writes the master: its update is repeated from the base and compared (design 8.5, rules 5 and 6)."""

from __future__ import annotations

import re

from ..checks.changes import open_departures, updated_master
from ..model.blocks import COMPONENTS, README, Block, Page, read_page
from ..model.header import FINISHED
from ..model.master import new_readme
from ..model.oldrecords import OLD_FILE, fingerprint, load_old
from ..model.record import load_record, record_ids, record_path
from ..system.map import COMP_FIELD_RE
from ..util import Report, read
from ..workspace import MASTER_PAGE_RE, Change, Workspace
from .project import Project

Texts = dict[str, str]


def _pages(ws: Workspace) -> Texts:
    """Every page that belongs to the master by its name, also one that specmaker wouldn't read."""
    found = {f.relative_to(ws.project).as_posix(): f for f in sorted(ws.design.rglob("*.md")) if f.is_file()} if ws.design.is_dir() else {}
    return {path.removeprefix("docs/design/"): read(f) for path, f in found.items()
            if MASTER_PAGE_RE.fullmatch(path) and not path.startswith("docs/design/decisions/")}


def has_workspace(ws: Workspace) -> bool:
    """Is this a 1.0 workspace? 0.x had a project.md too, but no master."""
    readme = ws.design / README
    return (ws.root / "project.md").is_file() and readme.is_file() and is_master(read(readme))


def is_master(text: str) -> bool:
    page, odd = read_page(README, text)
    return bool(page.blocks) and not odd


def check_pages_written(p: Project, before: Workspace, archived: list[Change], alone: bool, rep: Report) -> None:
    """`alone`: the pull request touches no change and no code, so shared paths and gates may be edited directly."""
    for cid in record_ids(p.ws):            # the update links to them
        f = record_path(before, cid)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(record_path(p.ws, cid).read_bytes())
    readme = before.design / README
    first = not readme.is_file() or not is_master(read(readme))
    for c in archived:
        texts, _, problems = updated_master(before, load_record(c), c.id, open_departures(c))
        for x in problems:
            rep.err(c.id, f"its archive can't be repeated from the base: {x}; revert the archive commit, merge the base and archive again")
        for page, text in texts.items():
            f = before.design / page
            if text is None:
                f.unlink(missing_ok=True)
            else:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(text, encoding="utf-8")
    want, now = _pages(before), _pages(p.ws)
    for page in sorted(want.keys() | now.keys()):
        if want.get(page) == now.get(page):
            continue
        if first and page == README and page in now and _content(read_page(page, now[page])[0]) == _content(new_readme(p.ws)):
            continue                        # as `init` writes it; its title is the folder's name, which differs between clones
        where = f"docs/design/{page}"
        if page == COMPONENTS and page in want and page in now and _without_shared(want[page]) == _without_shared(now[page]):
            if alone:
                rep.warn(where, "shared paths or gates were edited, and no statement covers that")
            else:
                rep.err(where, "shared paths or gates were edited: that goes into a pull request of its own")
        else:
            rep.err(where, "differs from what `archive` writes; the master changes only through a change that is archived"
                    + (" (if main changed since, revert the archive commit, merge main and archive again)" if archived else ""))


def _content(page: Page) -> list[tuple]:
    return [(b.group, b.text.strip(), b.known, b.by) for b in page.blocks]


def _without_shared(text: str) -> tuple[Page, list]:
    """components.md without what may be edited directly: the block of shared paths, and the gates of each component."""
    page, odd = read_page(COMPONENTS, text)
    return page._replace(blocks=tuple(_without_gates(b) for b in page.blocks if b.group != "Shared paths")), odd


def _without_gates(b: Block) -> Block:
    out, inside = [], False
    for line in b.text.splitlines():
        m = COMP_FIELD_RE.match(line)
        inside = bool(m and m.group(1).lower() == "gates") or (inside and bool(re.match(r"\s+\S", line)))
        if not inside and line.strip():
            out.append(line)
    return b._replace(text="\n".join(out), line=0)


def check_old_list(p: Project, before: Workspace, rep: Report) -> None:
    """The list of old records is written once, by the pull request that starts again, from records that main had."""
    was, now, had = load_old(before), load_old(p.ws), (before.root / OLD_FILE).is_file()
    if not had:
        if now and has_workspace(before):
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

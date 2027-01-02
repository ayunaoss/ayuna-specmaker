"""The checks of the master design: its form, its links, and that nothing is defined twice (design 3.6)."""

from __future__ import annotations

import re

from ..markdown import links
from ..model.attempts import attempts
from ..model.blocks import INDEX, capability, component_of, component_page, kind_of
from ..model.header import read_head
from ..model.master import Master, contract_files, page_files, read_pages
from ..model.record import record_ids, record_path
from ..model.workspace import Workspace
from ..specs import lint_requirement, parse_requirement
from ..system.order import own_lists
from ..system.revisions import check_applies
from ..util import CHANGE_ID_RE, Report, read

OUTSIDE_RE = re.compile(r"[a-z][a-z0-9+.-]*:|//", re.IGNORECASE)          # a link that leaves the project

REPEATED = "is defined more than once"
OLD_INDEX = "../README.md"


def link_problem(page: str, target: str, there: set[str]) -> str | None:
    """Why a link on a page of docs/design/ is wrong. That folder is complete on its own."""
    if OUTSIDE_RE.match(target) or target.startswith("#"):
        return None
    parts = page.split("/")[:-1]
    for step in re.split(r"[?#]", target)[0].split("/"):
        if step == ".." and parts:
            parts.pop()
        elif step == ".." or target.startswith("/"):
            return f"link '{target}' leaves docs/design/: name the file as plain text instead"
        elif step not in ("", "."):
            parts.append(step)
    return None if "/".join(parts) in there else (f"link '{target}' leads to no page or record in docs/design/; "
                                                  f"name code files as plain text")


def check_master(ws: Workspace, texts: dict[str, str | None] | None = None) -> Report:
    """All pages of the master, or how they will be with `texts` (None: a page or contract file that goes away)."""
    now: dict[str, str | None] = {p: read(ws.design / p) for p in page_files(ws)}
    now.update({p: t for p, t in (texts or {}).items() if kind_of(p)})
    files = set(contract_files(ws)) - {p for p, t in (texts or {}).items() if t is None} | {p for p, t in (texts or {}).items() if t is not None and not kind_of(p)}
    return check_pages({p: t for p, t in now.items() if t is not None},
                       {f"decisions/{cid}.md": read(record_path(ws, cid)) for cid in record_ids(ws)}, files)


def repeated_ids(ws: Workspace) -> list[str]:
    """Two changes that were merged one after the other can bring the same ID."""
    return [e for e in check_master(ws).errors if REPEATED in e]


def unknown_records(ws: Workspace) -> Report:
    """Every record belongs to a change of this workspace, or is on the list of old records."""
    rep = Report()
    known = {a.id for tries in attempts(ws).values() for a in tries}
    for cid in record_ids(ws):
        if cid not in known:
            rep.err(f"decisions/{cid}.md", "belongs to no change of this workspace and is not on the list of old records")
    folder = ws.design / "decisions"
    for f in sorted(folder.rglob("*.md")) if folder.is_dir() else []:
        if f.parent != folder or f.stem not in known and not CHANGE_ID_RE.fullmatch(f.stem):
            rep.err(f.relative_to(ws.design).as_posix(), "is no decision record, because its name is no ID of a change: move it out of decisions/")
    return rep


def check_pages(pages: dict[str, str], records: dict[str, str], contracts: set[str]) -> Report:
    rep = Report()
    master, there = read_pages(pages), {*pages, *records, *contracts}
    for path, odd in master.odd.items():
        for no, what in odd:
            rep.err(path, f"line {no}: {what}")
    for path, text in {**pages, **records}.items():
        for no, target in links(text):
            if path in records and target == OLD_INDEX:
                continue                    # a record from 1.0 was signed with this link, and the page is index.md now
            if problem := link_problem(path, target, there):
                rep.err(path, f"line {no}: {problem}")
    for path, text in records.items():
        if not read_head(text)[1]:
            rep.err(path, "its header is not as the script writes it: restore it from Git")
    _check_blocks(master, rep)
    check_applies(master.pages, rep)
    for path, lines in own_lists(master.pages, contracts).items():
        if path in master.pages and master.pages[path].listed != lines:
            rep.err(path, "the list at its end is not up to date; only the script writes it: `specmaker update`")
    for name in sorted({component_of(p) or "" for p in master.pages if capability(p)}):
        if component_page(name) not in master.pages:
            rep.err(f"{name}/", f"has the page of a capability, and no {component_page(name)} that describes the component '{name}'")
    if INDEX not in master.pages:
        rep.err(INDEX, "is missing: run `specmaker init`")
    return rep


def _check_blocks(master: Master, rep: Report) -> None:
    seen: dict[str, str] = {}
    for path, page in master.pages.items():
        if capability(path) and not any(b.key == "purpose" for b in page.blocks):
            rep.err(path, "has no block 'Purpose' under 'Overview'")
        for b in page.blocks:
            ids = [b.key] if re.match(r"### (?:Requirement|Component):", b.text) else []
            if b.group == "Requirements":
                r, one = parse_requirement(b)
                rep.errors += [f"{path}: {e}" for e in one.errors]
                if r:
                    lint_requirement(r, path, rep)
                    ids += [sid for sid, _, _ in r.scenarios]
            elif ids and not (kind_of(path) == "component" and b.group == "Component"):
                rep.err(path, f"line {b.line}: '{b.title}' is in the wrong place")
            for name in ids:
                if name in seen and seen[name] != path:
                    rep.err(path, f"[{name}] {REPEATED} (also in {seen[name]})")
                seen.setdefault(name, path)

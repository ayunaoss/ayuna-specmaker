"""The pull request check: what a pull request adds, against where it meets the branch it goes to (design 8.5)."""

from __future__ import annotations

import difflib
import tempfile
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from ..approvals.progress import state_of, unfinished
from ..approvals.statement import approved, content, signed_code
from ..documents import boundary_paths
from ..files import TEXTS, path_named
from ..git.compare import Signed, differ, in_order, latest, not_on, unsigned_in_pull_request
from ..git.history import blobs
from ..git.states import Files
from ..model.blocks import IMPLEMENTATIONS
from ..model.completions import FOLDER
from ..model.master import page_files
from ..model.roadmap import ROADMAP_FILE
from ..model.shown import FILE
from ..model.workspace import MASTER_PAGE_RE, SITE_FILES, Change, Workspace, active_sprint, decided, read_state
from ..rework import signed_works
from ..rows import uncovered
from ..setup.site import without_marked
from ..system.guarded import guarded_edits, with_gates
from ..system.map import place_of
from ..system.page import living_system
from ..util import STATE_FILE, Report, read
from .pages import check_old_list, check_pages_written
from .project import Project, change_folder, named

# no statement covers these, and a person should see what was edited
LISTED = ("project.md", *SITE_FILES)


class Before(NamedTuple):
    """The base: its files, and a copy of its design and of the state of its changes."""

    files: Files
    ws: Workspace
    states: dict[str, tuple[str, dict]]         # change ID -> (its folder, its state)

    def folder(self, c: Change) -> Path | None:
        return self.ws.root / self.states[c.id][0] if c.id in self.states else None


def check_pull_request(p: Project, base: str, rep: Report) -> list[Change]:
    """Returns the changes that the pull request touches."""
    if p.repo.is_ancestor("HEAD", base):
        rep.err("--base", "there is nothing to check: this commit is on the target branch already. Check out the pull request, and name the branch that it goes to")
        return []
    with tempfile.TemporaryDirectory(prefix="specmaker-") as d:
        before = _before(p, p.repo.files(p.repo.meets(base)), Path(d))
        touched = _touched(p, before)
        _check_kept(p, before, rep)
        _check_code(p, before, base, touched, rep)
        for c in touched:
            if n := active_sprint(c):
                rep.err(c.id, f"sprint {n} is not signed yet; use a draft pull request until it is")
        check_old_list(p, before.ws, rep)
        _check_guarded(p, before, touched, rep)
        if not p.ws.linked:             # there the copy of the design is compared with the design project
            check_pages_written(p, before.ws, touched, before.folder, _archived_now(p, before), rep)      # writes into the copy, so it comes last
        _list_settings(p, before, rep)
    return touched


def _before(p: Project, files: Files, folder: Path) -> Before:
    """Writes what later steps read of the base into a folder that looks like the project."""
    root = p.ws.folder
    wanted = {f: x for f, x in files.items() if x.mode != "120000" and (f in SITE_FILES or MASTER_PAGE_RE.fullmatch(f) or (
        f.startswith(root + "/") and (f.count("/") == 1 or f.startswith((f"{root}/design/", f"{root}/completions/")) or f.endswith(("/" + STATE_FILE, "/" + FILE)))))}
    data = blobs(p.repo, [x.id for x in wanted.values()])
    top = folder / p.ws.project.name
    for f, x in wanted.items():
        (top / f).parent.mkdir(parents=True, exist_ok=True)
        # a file that isn't text is named when it is in the pull request; what the base had is only compared
        (top / f).write_text(data[x.id].decode("utf-8", "replace"), encoding="utf-8", newline="")
    ws, states = Workspace(top / root), {}
    for f in wanted:
        if (name := change_folder(p.ws, f)) and f.endswith(f"{name}/{STATE_FILE}"):
            state, problem = read_state(ws.root / name)
            if not problem:
                states[state["id"]] = (name, state)
    return Before(files, ws, states)


def _touched(p: Project, before: Before) -> list[Change]:
    now = p.repo.files("HEAD")
    paths = [f for f in now.keys() | before.files.keys() if now.get(f) != before.files.get(f)]
    folders = {x for f in paths if (x := change_folder(p.ws, f))}
    ids = {cid for cid, (name, _) in before.states.items() if name in folders}
    records = {f.rsplit("/", 1)[-1][:-3] for f in paths if f.startswith("docs/design/decisions/")}
    return [c for c in p.changes if c.id in ids or c.id in records or c.dir.relative_to(p.ws.root).as_posix() in folders]


def _check_kept(p: Project, before: Before, rep: Report) -> None:
    """Every statement of the base is still there, word for word, with a change that is checked. Moving one is fine."""
    here = {c.dir.relative_to(p.ws.root).as_posix() for c in p.changes}
    now = {(f.rsplit("/", 1)[-1], x.id) for f, x in p.repo.files("HEAD").items() if "/approvals/" in f and change_folder(p.ws, f) in here}
    for f, x in sorted(before.files.items()):
        if "/approvals/" in f and change_folder(p.ws, f) and (f.rsplit("/", 1)[-1], x.id) not in now:
            rep.err(f, "was changed or lost, and a statement on main never changes: restore it from Git")
    here = p.repo.files("HEAD")
    for f, x in sorted(before.files.items()):
        if f.startswith(f"{p.ws.folder}/{FOLDER}/") and here.get(f) != x:
            rep.err(f, "was changed or lost, and what another project reported stays as it is: restore it from Git")
    _check_grown(p, before, rep)
    ids = {c.id for c in p.changes}
    for cid, (_, state) in sorted(before.states.items()):
        if cid not in ids and state["approval"]:
            rep.err(cid, f"was {state['approval']['status']} and is gone: restore it, then `ask {cid} drop`")


def _check_grown(p: Project, before: Before, rep: Report) -> None:
    """What a change on main has written down only grows, also what no statement covers."""
    for c in p.changes:
        folder, was = before.states.get(c.id, ("", {}))
        if not was:
            continue
        ledger, now = f"{p.ws.folder}/{folder}/ledger.md", c.p("ledger.md")
        if ledger in before.files:
            old = blobs(p.repo, [before.files[ledger].id])[before.files[ledger].id].decode("utf-8", "replace").splitlines()
            lines = iter(read(now).splitlines() if now.is_file() else [])
            if not all(x in lines for x in old):        # in the same order; a merge may put this branch's entries between them
                rep.err(f"{c.id}/ledger.md", "entries of main were changed, moved or lost: a ledger only grows")
        if c.state["amendments"][:len(was["amendments"])] != was["amendments"]:
            rep.err(f"{c.id}/change.json", "an amendment that main has was changed or lost: restore it from Git")
        if c.state["title"] != was["title"]:
            rep.warn(c.id, f"its title was '{was['title']}'; no statement covers it")
        if new := [f for f, x in c.state["accepted_code"].items() if was["accepted_code"].get(f, 0) != x]:
            rep.warn(c.id, f"code that nobody signed, accepted by a person: {named(new)}")


def early_signed(c: Change) -> list[Signed]:
    """Code from before a design or a sprint, which its statement lists and a person accepted."""
    folder = c.dir.relative_to(c.ws.project).as_posix()
    parts = ((name, s, s.design.early if s.design else s.sprint.early if s.sprint else {}) for name, s in approved(c))
    return [Signed(f"{folder}/{name}", {f: content(x) for f, x in early.items()}, s.at) for name, s, early in parts if early]


def _check_code(p: Project, before: Before, base: str, touched: list[Change], rep: Report) -> None:
    """Rules 1 to 4: whose is each code file that differs from the base?"""
    now = p.repo.files("HEAD")
    changed = differ(p.repo, now, before.files)
    mine = {c.id: not_on(p.repo, before.files, signed_code(c)) for c in p.changes}
    if len(two := sorted(cid for cid, new in mine.items() if any(s.code for s in new))) > 1:
        rep.err("code", f"this pull request holds newly signed code of {' and '.join(two)}: use one pull request for each")
    # early code first: a sprint that changed such a file signed it again
    signed = in_order(s for c in p.changes for s in [*early_signed(c), *signed_code(c)])
    new, old = latest(not_on(p.repo, before.files, signed)), latest(signed)
    if any(decided(c) or p.archived(c) for c in touched) or new:
        for f in unsigned_in_pull_request(p.repo, signed, base):
            if f in new:
                rep.err(f, "was changed after it was signed: run the sprint again, and sign what is there now")
            else:
                rep.err(f, "is not covered by a signature that is new in this pull request"
                        + (" (an earlier one is on main already, and what happened since is not signed)" if old.get(f, 0) == now.get(f) else ""))
    elif changed and touched:
        rep.err("code", f"stands beside a design that isn't being built ({', '.join(c.id for c in touched)}): {named(changed)}")
    else:
        _check_no_change(p, changed, rep)


def _moment(at: str) -> float:
    return datetime.fromisoformat(at).timestamp()


def _check_no_change(p: Project, changed: list[str], rep: Report) -> None:
    """Code without a change: small work that needs no design, unless a design says that it is the one to touch the file."""
    held: set[str] = set()
    for c in p.changes:
        if decided(c) and not p.archived(c):
            allowed = boundary_paths(c)
            for f in (f for f in changed if path_named(f, allowed)):
                rep.err(f, f"belongs to the change '{c.id}', which is approved and still open: change it there")
                held.add(f)
    found, m = signed_works(p.ws), living_system(p.ws, gates=False)[0]
    for f in (f for f in changed if f not in held):
        place = place_of(f, m) if m else None
        waits = {x: why[0] for x in (place.covers if place else ()) if (why := unfinished(found, x))}
        if not waits or f.endswith(TEXTS):
            continue
        held.add(f)
        new = all(not state_of(found, x).built for x in waits)          # one that is in use can need a small correction before its next design is built
        (rep.err if new else rep.warn)(f, f"belongs to {' and '.join(waits)}, and no change is there that builds it: {next(iter(waits.values()))}")
    if rest := [f for f in changed if f not in held]:
        rep.warn("code", f"{len(rest)} file(s) changed without a change: {named(rest)}")


def _archived_now(p: Project, before: Before) -> list[Change]:
    """The changes that this pull request archives, in the order of their archive commits."""
    def when(c: Change) -> float:
        return max((_moment(e["at"]) for e in c.state["history"] if e["event"] == "archive"), default=0.0)
    return sorted((c for c in p.changes if p.archived(c) and not c.state["dropped"]
                   and not before.states.get(c.id, ("",))[0].startswith("archive/")), key=when)


def _check_guarded(p: Project, before: Before, touched: list[Change], rep: Report) -> None:
    """Shared paths and the gates of components are edited alone, so that no work weakens what checks it."""
    was, now = (with_gates(set(page_files(ws)), read(f) if (f := ws.design / IMPLEMENTATIONS).is_file() else "") for ws in (before.ws, p.ws))
    old, new = (read(f) if (f := ws.root / "project.md").is_file() else "" for ws in (before.ws, p.ws))
    edits = guarded_edits(old, new, was & now)
    if edits and (touched or differ(p.repo, p.repo.files("HEAD"), before.files)):
        rep.err("project.md", f"{', '.join(edits)}: edited beside other work; that goes into a pull request of its own")


def _list_settings(p: Project, before: Before, rep: Report) -> None:
    """What no signature covers. Signatures cover the rows of the roadmap, so of that only the others are listed."""
    def lines(ws: Workspace, name: str) -> list[str] | None:
        f = (ws.project if name in SITE_FILES else ws.root) / name
        text = f.read_bytes().decode("utf-8", "replace") if f.is_file() else None
        return None if text is None else (without_marked(name, text) if name in SITE_FILES else text).splitlines()
    for name in LISTED[:1] if p.ws.linked else LISTED:
        was, now = lines(before.ws, name), lines(p.ws, name)
        if was is None and now is not None:
            rep.warn(name, "is new; no statement covers it")
        elif edits := [x for x in difflib.unified_diff(was or [], now or [], lineterm="", n=0) if x[:1] in "+-" and x[:3] not in ("+++", "---") and x[1:].strip()]:
            rep.warn(name, "was edited, and no statement covers it: " + " | ".join(edits))
    old, new = (read(f) if (f := ws.design / ROADMAP_FILE).is_file() else "" for ws in (before.ws, p.ws))
    if old != new and not p.ws.linked and (rows := uncovered(p.ws)):
        rep.warn(ROADMAP_FILE, "was edited, and no statement covers it: " + " | ".join(rows))

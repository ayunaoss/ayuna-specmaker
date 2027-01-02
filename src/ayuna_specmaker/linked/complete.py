"""`complete --from <checkout>`: what another project has built, reported to the project of the design (design 4.10). The signed statements of each
finished `build` change are copied; they need no new signature. The code itself stays there, and `audit --with` compares it."""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

from ..approvals.mode import project_mode
from ..approvals.progress import Works, for_build, is_left, revisions, works
from ..approvals.statement import Statement, approved, root_commits
from ..asks.showing import Texts, design_texts
from ..audit.merged import check_merged
from ..audit.project import Project, open_project
from ..audit.rules import check_change
from ..audit.statements import check_statements
from ..git.snapshot import Snapshot, snapshot
from ..git.states import NoComparison, Repo
from ..model.building import sources
from ..model.completions import FILE, FOLDER, Completion, completions
from ..model.master import apply_changes
from ..model.shown import on_disk
from ..model.workspace import Change, Workspace
from ..system.order import components
from ..system.places import read_places
from ..system.revisions import designs
from ..util import Report
from .copy import read_copy
from .reported import departures_of, in_order


class New(NamedTuple):
    """A change that wasn't reported yet."""

    change: Change
    said: Completion
    last: Statement                     # its latest signed design


def complete(ws: Workspace, checkout: Path) -> tuple[Report, Texts, list[str]]:
    """(what stands in the way, the files to write, what they say)."""
    with snapshot(checkout) as there:
        rep = check_project(ws, there)
        if not rep.ok:
            return rep, {}, []
        p = open_project(there.ws, there.repo, rep)
        known = {r.said.uid for r in completions(ws)}
        new = [x for c in p.changes if p.archived(c) and c.kind == "build" and not c.state["dropped"] and c.state["change_uid"] not in known and (x := _new(there, c))] if rep.ok else []
        for x in new:
            _check(ws, p, x, rep)
        if rep.ok and new:
            _check_latest(ws, there.ws.name, new, rep)
        return (rep, _texts(ws, new), _told(there, new)) if rep.ok else (rep, {}, [])


def check_project(ws: Workspace, there: Snapshot) -> Report:
    """Is this a project that builds this design? (also for `audit --with`)"""
    rep, name = Report(), there.ws.name
    if not there.ws.linked:
        rep.err("project", "that checkout names no design project in its project.md, so it holds its own design and has nothing to report here")
        return rep
    said, problem = read_copy(there.ws)
    if not said:
        rep.err(name, problem)
    elif said.repo not in root_commits(ws):
        rep.err(name, "it takes its design from another repository than this one")
    if not any(p.project == name for p in read_places(on_disk(ws).pages)):
        rep.err(name, "implementations.md names no implementation in this project, so nothing that it reports counts")
    if others := {r.said.repo for r in completions(ws) if r.said.project == name} - root_commits(there.ws):
        rep.err(name, f"reported from another repository before (its first commit is {min(others)[:12]}): one name stands for one project")
    return rep


def _new(there: Snapshot, c: Change) -> New | None:
    """None for work from before the project took its design from here."""
    last = next((s for _, s in reversed(approved(c)) if s.design), None)
    if not last or not last.design or not last.linked:
        return None
    return New(c, Completion(project=there.ws.name, repo=last.repo, commit=there.commit, date=there.date, change=c.id, uid=c.state["change_uid"],
                             implements={x: i.at for x, i in last.design.implements.items()}, places=last.design.places), last)


def _check(ws: Workspace, p: Project, x: New, rep: Report) -> None:
    """Its signatures, its code, and the design that it says it has built."""
    c, d, linked = x.change, x.last.design, x.last.linked
    assert d and linked
    rep.errors += [f"{c.id}: {e}" for e in check_change(p, c, False).errors]
    check_statements(p, c, rep, project_mode(ws) == "unsigned", False)
    check_merged(p, rep, c)
    mine, signed = {i.name for i in read_places(on_disk(ws).pages) if i.project == p.ws.name}, sources(ws)
    for name, i in d.implements.items():
        if foreign := sorted(i.at.keys() - mine):
            rep.err(c.id, f"says that '{name}' is built in {', '.join(foreign)}, which implementations.md doesn't give to the project '{p.ws.name}'")
        if unknown := sorted(i.designs - signed.keys()):
            rep.err(c.id, f"builds {', '.join(unknown)}, which is no finished design here")
    try:
        with snapshot(ws.root, linked.commit) as then:
            was = designs(on_disk(then.ws))
    except NoComparison as e:
        rep.err(c.id, f"was built from commit {linked.commit[:12]} of the design, which can't be read here: {e}")
        return
    if not ws_has(ws, linked.commit):
        rep.err(c.id, f"was built from commit {linked.commit[:12]} of the design, which is not on main here")
    for name, i in d.implements.items():
        if was.get(name) != i.fingerprint:
            rep.err(c.id, f"its statement holds another design of '{name}' than commit {linked.commit[:12]} here")


def ws_has(ws: Workspace, commit: str) -> bool:
    """Is this commit of the design on main?"""
    repo = Repo(ws)
    return repo.is_ancestor(commit, "HEAD") or repo.is_ancestor(commit, repo.main())


def _check_latest(ws: Workspace, project: str, new: list[New], rep: Report) -> None:
    """Work on an older revision alone is no completion: with what is reported now, nothing signed may be left where it was built."""
    after: Works = {**works(ws), **{uid: w for uid, w in works(new[0].change.ws).items() if uid in {x.said.uid for x in new}}}
    pages = on_disk(ws).pages
    there, known, numbers = components(pages), sources(ws), revisions(after, components(pages))
    for name, where in sorted({(name, where) for x in new for name, at in x.said.implements.items() for where in at if name in there}):
        now = [p.name for p in read_places(pages) if name in p.covers]
        left = list(dict.fromkeys(d for d, at in for_build(after, name, known) if is_left(at, where, now)))
        if left:
            done = max(x.last.design.implements[name].revision for x in new if x.last.design and name in x.last.design.implements)
            rep.err(name, f"{project} has built r{done} in '{where}', and r{numbers[name]} is signed, with work left there from {', '.join(left)}: build that there first, and report both together")


def _texts(ws: Workspace, new: list[New]) -> Texts:
    """The statements, and the pages of the design: how far each component is, and the differences that a person accepted."""
    if not new:
        return {}
    out, now = Texts(), on_disk(ws)
    by_folder = {x.change.dir: x for x in new}
    for d in in_order([*by_folder]):
        x = by_folder[d]
        to = ws.root / FOLDER / x.said.project / x.said.change
        out[to / FILE] = x.said.model_dump_json(indent=2) + "\n"
        for f in sorted(x.change.p("approvals").glob("*")):
            out[to / "approvals" / f.name] = f.read_bytes().decode("utf-8")
        now = now._replace(pages=apply_changes(ws, now.pages, (), x.said.change, departures_of(d), now.files)[0])
    mine = {x.said.uid for x in new}
    return {**out, **design_texts(ws, now, {**works(ws), **{uid: w for uid, w in works(new[0].change.ws).items() if uid in mine}})}


def _told(there: Snapshot, new: list[New]) -> list[str]:
    if not new:
        return [f"'{there.ws.name}' has nothing new to report at commit {there.commit[:12]} ({there.main}, {there.date})"]
    return [f"{x.said.change}: " + ", ".join(f"{name} r{i.revision} in {', '.join(i.at)}" for name, i in x.last.design.implements.items())
            + f"; signed by {approved(x.change)[-1][1].name}" for x in new if x.last.design]

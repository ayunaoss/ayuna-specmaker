"""Several repositories (design 4.10, 10): what other projects reported as built, and the copy of the design in a project that builds it. Alone, an
audit can check the signed statements. With a checkout of the other project it also compares the code, or the design."""

from __future__ import annotations

from pathlib import Path

from ..approvals.progress import state_of, unfinished
from ..approvals.statement import Statement, chain_in
from ..git.snapshot import Snapshot, snapshot, workspace_in
from ..git.states import NoComparison
from ..linked.complete import check_project
from ..linked.current import check_current, design_checkout
from ..linked.projects import other_projects
from ..linked.trust import check_copy, check_reported
from ..model.completions import Completion, completion_folders, completions, read_completion
from ..model.shown import on_disk
from ..model.workspace import Workspace
from ..rework import signed_works
from ..system.order import components
from ..system.places import read_places
from ..util import Report
from .merged import check_merged, on_main_lines
from .project import Project, open_project
from .rules import check_change
from .statements import check_statements, signed_with


def check_reports(p: Project, rep: Report, hardware: bool, allow_unsigned: bool) -> None:
    """In the project of the design: every completion record says what the signed statements beside it say."""
    ws, seen = p.ws, dict[str, str]()
    listed = set(other_projects(ws))
    for d in completion_folders(ws):
        where = d.relative_to(ws.root).as_posix()
        said = read_completion(d)[0]
        if not said:
            continue                    # `check_text` stops before
        one = Report()
        statements = check_reported(d, {said.repo}, False, one, hardware)
        rep.errors += [f"{where}: {x.split(': ', 1)[-1]}" for x in one.errors]
        if problem := _differs(d, said, statements):
            rep.err(where, f"{problem}: restore it from Git, or take it in again with `specmaker complete --from`")
        if seen.setdefault(said.project, said.repo) != said.repo:
            rep.err(where, f"comes from another repository than what '{said.project}' reported before: one name stands for one project")
        if said.project not in listed:
            rep.warn(where, f"implementations.md names no implementation in '{said.project}' any more")
        _check_signers(p, d, where, rep, allow_unsigned)


def _differs(d: Path, said: Completion, statements: list[Statement]) -> str:
    """Whatever a person can edit in the record must follow from a signed statement."""
    last = next((s for s in reversed(statements) if s.design and s.verdict == "approved"), None)
    if not statements:
        return ""                       # the chain is broken, which is named already
    if not last or not last.design or not last.linked:
        return "no statement in it says what was built"
    if (d.parent.name, d.name) != (said.project, said.change):
        return f"it is about '{said.change}' of '{said.project}'"
    return "its record doesn't say what the statements say" if (
        (said.project, said.change, said.uid, said.repo, said.implements, said.places)
        != (last.linked.project, last.change, last.change_uid, last.repo, {x: i.at for x, i in last.design.implements.items()}, last.design.places)) else ""


def _check_signers(p: Project, d: Path, where: str, rep: Report, allow_unsigned: bool) -> None:
    for x in chain_in(d):
        who = signed_with(x)[1] if x.signed else None
        if x.said and not x.signed:
            (rep.warn if allow_unsigned else rep.err)(f"{where}/{x.name}", ("" if allow_unsigned else "not verifiable: ")
                                                      + f"{x.said.action} {x.said.verdict} by {x.said.name or '?'} is unsigned, so nothing proves who decided")
        elif who and who.ended and not ((here := p.arrival(x)) and here.date < who.ended):
            rep.warn(f"{where}/{x.name}", f"was signed with a key of {who.name} that ended on {who.ended}, and it came here later: `audit --with <checkout of the other project>` "
                     "tells whether it was on main there before that day")


def check_with(p: Project, checkouts: list[str], rep: Report, hardware: bool, allow_unsigned: bool) -> list[str]:
    """Each record against the project that it comes from. Returns what the code there looks like today."""
    out, records = list[str](), completions(p.ws)
    for folder in checkouts:
        try:
            with snapshot(Path(folder).expanduser().resolve()) as there:
                name, one = there.ws.name, check_project(p.ws, there)
                if one.ok:
                    q = open_project(there.ws, there.repo, one)
                    merged = check_merged(q, one) if one.ok else None
                    for said in (r for r in records if r.said.project == name):
                        _compare(q, there, said.folder, said.said, one, hardware, allow_unsigned)
                    known = {r.said.uid for r in records}
                    if new := [c.id for c in q.changes if q.archived(c) and c.kind == "build" and not c.state["dropped"] and c.state["change_uid"] not in known]:
                        one.warn("completions", f"built there, and not reported here yet: {', '.join(new)} (`specmaker complete --from {folder}`)")
                    if merged:
                        out += [f"{name}, commit {there.commit[:12]} of {there.date}: {x}" for x in on_main_lines(merged)]
                rep.errors += [f"{name}: {x}" for x in one.errors]
                rep.warnings += [f"{name}: {x}" for x in one.warnings]
        except NoComparison as e:
            rep.err(folder, f"can't be compared: {e}")
    return out


def _compare(q: Project, there: Snapshot, d: Path, said: Completion, rep: Report, hardware: bool, allow_unsigned: bool) -> None:
    c = next((c for c in q.changes if c.state["change_uid"] == said.uid), None)
    if not c or not q.archived(c):
        rep.err(said.change, "is reported here as built, and main there has no such finished change")
        return
    mine, theirs = ({f.name: f.read_bytes() for f in sorted((x / "approvals").glob("*"))} for x in (d, c.dir))
    if mine != theirs:
        rep.err(said.change, "the statements that were reported aren't those that main there has")
    if not there.repo.has(said.commit) or not there.repo.is_ancestor(said.commit, "HEAD"):
        rep.err(said.change, f"was reported at commit {said.commit[:12]}, which is not on main there")
    rep.errors += [f"{c.id}: {x}" for x in check_change(q, c, hardware).errors]
    check_statements(q, c, rep, allow_unsigned, False)


def check_linked(ws: Workspace, checkouts: list[str], rep: Report, hardware: bool, allow_unsigned: bool, strict: bool) -> None:
    """In a project that builds a design from elsewhere: the copy is what was signed, and it is current. `strict`: a pull request can't do without."""
    rep.extend(check_copy(ws, hardware, allow_unsigned))
    if len(checkouts) > 1:
        rep.err("--with", f"this project has one design project, '{ws.design_project}': name one checkout of it")
    try:
        folder = Path(checkouts[0]).expanduser().resolve() if checkouts else design_checkout(ws)
        workspace_in(folder)
    except NoComparison as e:
        (rep.err if strict or checkouts else rep.warn)("design", f"{e}. So nothing shows whether the copy is current: `audit --with <checkout of '{ws.design_project}'>`")
        return
    rep.errors += [x for x in check_current(ws, folder).errors if x not in rep.errors]


def component_lines(ws: Workspace) -> list[str]:
    """How far each component is, as the signed statements say. Nothing else is read, so a mistake in project.md doesn't stop it."""
    found, pages, out = signed_works(ws), on_disk(ws).pages, list[str]()
    for x in components(pages):
        now, left = state_of(found, x, [p.name for p in read_places(pages) if x in p.covers]), unfinished(found, x)
        out.append(f"{x}: signed r{now.signed}, built {f'r{now.built}' if now.built else 'not yet'}, " + (f"not complete: {'; '.join(left)}" if left else "complete"))
    return out


def reported_lines(ws: Workspace) -> list[str]:
    return [f"{r.said.project}: {r.said.change}, " + ", ".join(f"{x} in {', '.join(at)}" for x, at in r.said.implements.items()) + f"; reported at commit {r.said.commit[:12]} of {r.said.date}"
            for r in completions(ws)]


def not_checked(ws: Workspace, checkouts: list[str]) -> list[str]:
    """What this audit can't say, because it is in another repository."""
    if ws.linked:
        return [f"reviews and other evidence of the design: the audit of '{ws.design_project}' checks them"]
    names = other_projects(ws)
    return [f"the code of {', '.join(names)}: it isn't in this repository" + (". Only the checkouts given with `--with` were compared" if checkouts else
            ", and its signed statements were checked here. `audit --with <checkout>` compares the code too")] if names else []

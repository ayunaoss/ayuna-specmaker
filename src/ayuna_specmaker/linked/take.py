"""`design --from <checkout>`: take the signed design into a linked project (design 4.10). Every signature is checked first."""

from __future__ import annotations

import shutil
from pathlib import Path

from ..approvals.mode import project_mode
from ..approvals.progress import revisions
from ..approvals.statement import root_commits
from ..audit.project import open_project
from ..audit.rules import check_change
from ..audit.statements import check_statements
from ..checks.master import check_master
from ..git.snapshot import Snapshot
from ..model.workspace import Workspace
from ..util import VERSION, Report, sha256
from .copy import FILE, Content, Copy, content, read_copy
from .current import design_project


def take_in(ws: Workspace, checkout: Path) -> tuple[Report, list[str]]:
    """(what stands in the way, what was done). Nothing is written when something does."""
    with design_project(ws, checkout) as there:
        rep = _check(ws, there, new := content(there.ws, ws.name))
        if not rep.ok:
            return rep, []
        old = read_copy(ws)[0]
        before = dict(old.files) if old else {}
        _write(ws, there, new)
        now = read_copy(ws)[0]
        assert now
        out = [f"{k} {f}" for k, names in (("new    ", now.files.keys() - before.keys()), ("removed", before.keys() - now.files.keys()),
                                           ("changed", {f for f in now.files.keys() & before.keys() if now.files[f] != before[f]})) for f in sorted(names) if f.startswith("pages/")]
        numbers = revisions(new.works, new.components)
        return rep, [*out, f"took in the design of '{ws.design_project}' at commit {there.commit[:12]} ({there.main}, {there.date}): " + ", ".join(f"{x} r{n}" for x, n in numbers.items())]


def _check(ws: Workspace, there: Snapshot, new: Content) -> Report:
    """The design project is in order, and everything that is taken in is signed by someone on the list of approvers."""
    rep = Report()
    if not new.components:
        rep.err("design", f"no implementation in implementations.md of '{ws.design_project}' names the project '{ws.name}': a change there adds it, with `Project: {ws.name}`")
        return rep
    rep.errors += check_master(there.ws).errors
    p = open_project(there.ws, there.repo, rep)
    for c in p.changes if rep.ok else ():
        if c.state["change_uid"] in new.works:
            rep.errors += [f"{c.id}: {x}" for x in check_change(p, c, False).errors]
            check_statements(p, c, rep, project_mode(ws) == "unsigned", False)
    return rep


def _write(ws: Workspace, there: Snapshot, new: Content) -> None:
    """As a whole: the new folder is complete before it takes the place of the old one."""
    fresh, last = ws.root / ".design-new", ws.root / ".design-old"
    for d in (fresh, last):
        shutil.rmtree(d, ignore_errors=True)
    for name, data in new.files.items():
        f = fresh / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
    said = Copy(design=ws.design_project, project=ws.name, repo=min(root_commits(there.ws)), commit=there.commit, date=there.date, release=VERSION,
                components=new.components, files={name: sha256(fresh / name) for name in sorted(new.files)})
    (fresh / FILE).write_text(said.model_dump_json(indent=2) + "\n", encoding="utf-8")
    if ws.copy.exists():
        ws.copy.rename(last)
    fresh.rename(ws.copy)
    shutil.rmtree(last, ignore_errors=True)

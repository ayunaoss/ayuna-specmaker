"""Is the copy of the design what the design project has signed? (design 4.10). It is compared with the main branch of a checkout on this machine,
which is as current as its last fetch."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from ..approvals.statement import root_commits
from ..git.snapshot import Snapshot, snapshot, workspace_in
from ..git.states import NoComparison, Repo
from ..model.workspace import Workspace
from ..util import Report
from .copy import TAKE, check_locked, content, moved_on, read_copy

DESIGN_AT = "SPECMAKER_DESIGN"


def design_checkout(ws: Workspace) -> Path:
    said = os.environ.get(DESIGN_AT, "").strip()
    if not said:
        raise NoComparison(f"the design is in the project '{ws.design_project}', and no checkout of it is known here: set {DESIGN_AT} to its folder on this machine")
    return Path(said).expanduser()


@contextmanager
def design_project(ws: Workspace, checkout: Path | None = None) -> Iterator[Snapshot]:
    """The main branch of the design project."""
    with snapshot(checkout or design_checkout(ws)) as there:
        if there.ws.linked:
            raise NoComparison(f"{checkout or design_checkout(ws)} is a checkout of '{there.ws.name}', which takes its design from '{there.ws.design_project}' itself: "
                               f"name one of '{ws.design_project}'")
        said = read_copy(ws)[0]
        if said and said.repo not in root_commits(there.ws):
            raise NoComparison(f"{checkout or design_checkout(ws)} is another repository than the one that the copy of the design comes from")
        yield there


def check_current(ws: Workspace, checkout: Path | None = None, also: Callable[[Workspace], Report] | None = None) -> Report:
    """`also`: a check that needs the whole design project."""
    rep = check_locked(ws)
    if not rep.ok:
        return rep
    try:
        with design_project(ws, checkout) as there:
            if moved := moved_on(ws, content(there.ws, ws.name)):
                rep.err("design", f"the design moved on since the copy was made ({there.main} of '{ws.design_project}', {there.date}): {'; '.join(moved)}. Take it in with {TAKE}")
            elif also:
                rep.extend(also(there.ws))
    except NoComparison as e:
        rep.err("design", str(e))
    return rep


def seen(ws: Workspace) -> str:
    """Which state of the design the last comparison saw: no fetch happens here, so a person can tell whether it is old."""
    try:
        repo = Repo(workspace_in(design_checkout(ws)))
        main = repo.commit(repo.main())
        return f"the design: {ws.design_project}, commit {main[:12]} of {repo.run('log', '-1', '--format=%cs', main).strip()}, as it was fetched last"
    except NoComparison as e:
        return str(e)

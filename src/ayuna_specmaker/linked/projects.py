"""The checkouts of the projects that build this design, on this machine (design 4.10). Impact analysis and reviewers read existing code there. What
can't be read because a checkout is missing is unknown, and nobody guesses it."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from ..git.snapshot import workspace_in
from ..git.states import NoComparison, Repo
from ..model.master import load_master
from ..model.workspace import Workspace
from ..system.places import read_places
from ..util import die

PROJECTS_AT = "SPECMAKER_PROJECTS"
HOW = f"{PROJECTS_AT}=<project>=<its folder>" + f", and more of them with '{os.pathsep}' between"
LINES_RE = re.compile(r"(?::\d+(?:-\d+)?)+$")


class Checkout(NamedTuple):
    project: str
    folder: Path | None         # None: none is known here
    main: str = ""              # its main branch
    date: str = ""
    files: frozenset[str] = frozenset()
    problem: str = ""


def other_projects(ws: Workspace) -> list[str]:
    """The projects of the implementations that aren't in this one."""
    return sorted({p.project for p in read_places(load_master(ws).pages)} - {ws.name}) if not ws.linked else []


def checkouts(ws: Workspace) -> dict[str, Checkout]:
    said = dict[str, str]()
    for x in os.environ.get(PROJECTS_AT, "").split(os.pathsep) if (names := other_projects(ws)) else ():
        name, eq, folder = x.partition("=")
        if x.strip() and not (eq and name.strip() and folder.strip()):
            die(f"{PROJECTS_AT} must read {HOW} (got '{x}')")
        said[name.strip()] = folder.strip()
    return {name: _read(name, said[name]) if name in said else Checkout(name, None, problem="no checkout of it is known here") for name in names}


@lru_cache(maxsize=64)
def _read(name: str, folder: str) -> Checkout:
    """Its main branch: what somebody tries out there is no evidence."""
    at = Path(folder).expanduser()
    try:
        ws = workspace_in(at)
        if ws.name != name:
            return Checkout(name, None, problem=f"{folder} is a checkout of '{ws.name}'")
        repo = Repo(ws)
        main = repo.main()
        return Checkout(name, ws.project, main.removeprefix("refs/remotes/").removeprefix("refs/heads/"), repo.run("log", "-1", "--format=%cs", main).strip(), frozenset(repo.files(main)))
    except NoComparison as e:
        return Checkout(name, None, problem=str(e))


def project_lines(ws: Workspace) -> list[str]:
    """One line for each other project: where its code can be read."""
    return [f"{x.project}: {x.folder} ({x.main}, {x.date})" if x.folder else f"{x.project}: UNKNOWN, {x.problem} ({HOW})" for x in checkouts(ws).values()]


EVIDENCE_RE = re.compile(r"code:([^\s`,;|)]+)")


def evidence_of(ws: Workspace, said: str) -> tuple[str, str]:
    """(project, path) of what follows `code:`, such as app-b-repo:src/session.py:42."""
    path = LINES_RE.sub("", said.rstrip("."))
    name, colon, rest = path.partition(":")
    return (name, rest) if colon and name in other_projects(ws) else (ws.name, path)


def evidence_problem(ws: Workspace, said: str, folders: list[str]) -> str:
    """Why `code:<said>` shows nothing about code in these folders, or "". It names a line of a file that is there."""
    name, path = evidence_of(ws, said)
    path, lines = path.removeprefix("./"), LINES_RE.search(said.rstrip("."))
    if not path or ".." in path.split("/") or path.startswith("/"):
        return "no path inside the project"
    if not any(f in (".", "") or path == f.rstrip("/") or path.startswith(f"{f.rstrip('/')}/") for f in folders):
        return f"not in {', '.join(folders)}, where this is built"
    if not lines:
        return "names no line"
    if name == ws.name:
        text = (ws.project / path).read_text(encoding="utf-8", errors="replace") if (ws.project / path).is_file() else None
    else:
        text = _text(checkouts(ws)[name], path)
    if text is None:
        return "no file is there"
    last = max(int(n) for n in re.findall(r"\d+", lines[0]))
    return "" if 0 < last <= len(text.splitlines()) else f"the file has {len(text.splitlines())} lines"


def _text(x: Checkout, path: str) -> str | None:
    """A file of another project, as its main branch has it."""
    return Repo(workspace_in(x.folder)).run("show", f"{x.main}:{path}") if x.folder and path in x.files else None

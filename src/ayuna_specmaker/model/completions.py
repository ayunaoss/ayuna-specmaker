"""What implementation projects reported as built (design 4.10). `specmaker complete` copies the signed statements of a finished `build` change into
specmaker/completions/<project>/<change>/, so the design project knows how far each component is, without the code."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, NamedTuple

from pydantic import ValidationError

from ..util import die
from .state import Commit, Name, Places, Strict, first_problem
from .workspace import Workspace

FOLDER, FILE = "completions", "completion.json"


class Completion(Strict):
    """Where the statements beside it come from, and what they say was built."""

    format: Literal[1] = 1
    project: Name
    repo: Commit                        # the root commit of that repository
    commit: Commit                      # its main branch when this was reported
    date: str                           # of that commit
    change: Name
    uid: str
    implements: dict[str, dict[str, list[str]]]         # component -> implementation -> the designs that were built there
    places: Places


class Reported(NamedTuple):
    folder: Path
    said: Completion


def read_completion(folder: Path) -> tuple[Completion | None, str]:
    try:
        return Completion.model_validate_json((folder / FILE).read_bytes()), ""
    except ValidationError as e:
        return None, first_problem(e)
    except OSError:
        return None, "it is missing"


def completion_folders(ws: Workspace) -> list[Path]:
    """In a linked project, those that its copy of the design holds."""
    top = (ws.copy if ws.linked else ws.root) / FOLDER
    return sorted(d for d in top.glob("*/*") if d.is_dir()) if top.is_dir() else []


def completions(ws: Workspace) -> list[Reported]:
    out = []
    for d in completion_folders(ws):
        said, problem = read_completion(d)
        if not said:
            die(f"{d.relative_to(ws.project).as_posix()}/{FILE} can't be read ({problem}): restore it from Git")
        out.append(Reported(d, said))
    return out

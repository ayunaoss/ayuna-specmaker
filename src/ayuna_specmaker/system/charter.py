"""What project.md says about the code: the paths that no component owns, and the quality gates, of the whole project and of
each component. They belong to the repository with the code and not to the design, so a person edits them directly."""

from __future__ import annotations

import re
from typing import NamedTuple

from ..evidence.results import gate_command
from ..markdown import OPEN_BLOCK, scan, sections, unclosed
from ..model.blocks import NAME
from ..model.workspace import Workspace
from ..util import Report, die, find_section, read
from .map import norm_path, path_problem

PROJECT_GATE_RE = re.compile(r"\**([A-Za-z][\w .-]*?)\**(\s*\(always\))?\s*:\s*(`.*`)", re.IGNORECASE)
OF_COMPONENT_RE = re.compile(rf"`?({NAME})`?")
SHARED_PATH_RE = re.compile(r"`([^`]+)`(?:\s+-\s.*)?")
LOOSE_ENTRY_RE = re.compile(r"\s*[-*]\s*\S")         # also one without its space, which is no entry of a list
SHARED_PATHS = "shared paths"
SECURITY = "security"
IGNORES_RE = re.compile(r"(`.*`)\s+ignores\s+`([^`]+)`$", re.IGNORECASE)


class Gate(NamedTuple):
    name: str
    cmd: str
    results: str        # its JUnit XML results, a path or glob inside the folder where it runs; "" for none
    always: bool = False
    ignores: str = ""   # the scanner's own file with the weaknesses that are tolerated


def shared_paths(ws: Workspace) -> tuple[list[str], Report]:
    """Paths that belong to no component: one list entry each, under '## Shared Paths'."""
    rep, out, inside = Report(), list[str](), False
    for x in scan(_text(ws)):
        if x.kind:
            continue
        if 0 < x.shape.level <= 2:
            inside = x.shape.title.lower() == SHARED_PATHS
        elif inside and not x.shape.indent and (m := SHARED_PATH_RE.fullmatch(x.shape.entry)):
            out.append(norm_path(m[1]))
        elif inside and LOOSE_ENTRY_RE.match(x.seen):
            rep.err(f"project.md line {x.no}", f"'{x.seen.strip()[:50]}' in the shared paths must read '- `<path>`'")
    return out, rep


def quality_gates(ws: Workspace) -> list[Gate]:
    """The gates of the whole project. One named '<name> (always)' runs in every sprint, whatever it touches: a
    whole-repo check such as a dependency guard."""
    return all_gates(ws).get("", [])


def component_gates(ws: Workspace) -> dict[str, list[Gate]]:
    """Component -> its gates, which stand under '### <component>' in the Quality Gates."""
    return {name: gates for name, gates in all_gates(ws).items() if name}


def all_gates(ws: Workspace) -> dict[str, list[Gate]]:
    text = _text(ws)
    if never := unclosed(text):
        die(f"project.md line {never}: {OPEN_BLOCK}, so a Quality Gate could be missed; repair it first")
    out, name = dict[str, list[Gate]](), ""
    for x in scan(find_section(sections(text, 2), "quality gates") or ""):
        ln = x.seen
        if x.shape.level:
            if x.shape.level != 3 or not (head := OF_COMPONENT_RE.fullmatch(x.shape.title)):
                die(f"project.md: '{ln.strip()[:80]}' in the Quality Gates must read '### <component>'")
            if (name := head[1]) in out:
                die(f"project.md: the Quality Gates have '### {name}' twice")
            out[name] = []
        elif m := PROJECT_GATE_RE.fullmatch(x.shape.entry):
            out.setdefault(name, []).append(_gate(ln, m, name))
        elif name and LOOSE_ENTRY_RE.match(ln):
            die(f"project.md: '{ln.strip()[:80]}' in the gates of '{name}' must read - name: `command` -> `results.xml`, or without the arrow")
    return out


def _gate(ln: str, m: re.Match, component: str) -> Gate:
    name, tail = m.group(1).strip(), IGNORES_RE.fullmatch(m.group(3).strip())
    ignores, secure = tail[2].strip().removeprefix("./") if tail else "", name.lower() == SECURITY and not component
    if ignores and (not secure or path_problem(ignores)):
        die(f"project.md: '{ln.strip()[:80]}': " + (path_problem(ignores) or "" if secure else "only the gate `security` of the project names an ignore file"))
    if component and m.group(2):
        die(f"project.md: '{ln.strip()[:80]}': only a gate of the project can be '(always)', not one of '{component}'")
    if not (g := gate_command(tail[1] if tail else m.group(3))):
        die(f"project.md: can't read the gate '{ln.strip()[:80]}'; write - name: `command` -> `results.xml`, "
            f"or without the arrow")
    return Gate(name, *g, bool(m.group(2)) or secure, ignores)


def _text(ws: Workspace) -> str:
    pm = ws.root / "project.md"
    return read(pm) if pm.is_file() else ""


def security_gate(ws: Workspace) -> Gate | None:
    return next((g for g in quality_gates(ws) if g.name.lower() == SECURITY), None)

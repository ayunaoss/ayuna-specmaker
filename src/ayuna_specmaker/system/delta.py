"""The system delta: a change's changes/<id>/system.md, merged onto the living map.

The map as it will be after a change (for its checks), the components it touches, the
files it leaves unowned, and the merge that archive writes.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..markdown import OPEN_BLOCK, scan, unclosed
from ..specs import capability_of, load_living, parse_requirements
from ..util import Report, die, read
from ..workspace import Change
from .map import (
    COMP_LOOSE_RE,
    NEW_MAP_FRONT,
    OUTSIDE_CHANGE,
    SYSTEM_FILE,
    Component,
    SystemMap,
    build_map,
    lint_component,
    living_system,
    parse_components,
    parse_front_matter,
    unowned,
)


def split_map(text: str) -> tuple[str, list[Component], str]:
    """(front matter + text up to the first component, components, text after '## Components')."""
    n_fm = parse_front_matter(text)[2]
    lines = text.splitlines()
    start = end = first = None
    for i, (_, _, kind, _, ln) in enumerate(scan(text)):
        if i < n_fm or kind:
            continue
        if start is None:
            if re.match(r"^##\s+Components\s*$", ln, re.IGNORECASE):
                start = i
            continue
        if first is None and COMP_LOOSE_RE.match(ln):
            first = i
        if re.match(r"^#{1,2}\s", ln):
            end = i
            break
    if start is None:
        return text.rstrip() + "\n\n## Components\n", [], ""
    end = len(lines) if end is None else end
    first = end if first is None or first > end else first
    comps = [c for c in parse_components(text, delta=False)[0] if c.section == "LIVING"]
    return "\n".join(lines[:first]).rstrip() + "\n", comps, "\n".join(lines[end:])


def merge_system(living: str | None, delta: str, where: str) -> tuple[str, list[str], Report]:
    """Apply a system delta to the living map text (None: the change creates the map)."""
    rep = Report()
    dcomps, drep, _, n_fm = parse_components(delta, delta=True)
    for e in drep.errors:
        rep.err(where, e)
    for w in drep.warnings:
        rep.warn(where, w)
    if not dcomps:
        rep.err(where, "no components: use '## ADDED Components' / '## MODIFIED Components' / "
                "'## REMOVED Components' with '### Component: <name>' blocks")
    log: list[str] = []
    if living is None:
        front = "\n".join(delta.splitlines()[:n_fm]) + "\n" if n_fm else NEW_MAP_FRONT
        if not n_fm:
            rep.warn(where, "creates the system map without front matter: no shared paths, so root files "
                     "(README, CI, workspace manifests) are owned by no component")
        pre, comps, trailer = front + "\n# System map\n\n## Components\n", [], ""
        log.append(f"create  {SYSTEM_FILE}")
    else:
        if n_fm:
            rep.err(where, "front matter is only for the change that creates the map; edit "
                    "specmaker/system.md directly (a reviewed commit) to change settings")
        if never := unclosed(living):
            rep.err(where, f"{SYSTEM_FILE} line {never}: {OPEN_BLOCK}; repair the living map first")
        pre, comps, trailer = split_map(living)
    index = {c.name: k for k, c in enumerate(comps)}
    seen = set()
    for c in dcomps:
        if c.section == "REMOVED":       # the others are linted in the merged map
            lint_component(c, rep, where)
        if c.name in seen:
            rep.err(where, f"component '{c.name}' appears more than once in the delta")
            continue
        seen.add(c.name)
        k = index.get(c.name)
        if c.section == "ADDED":
            if k is not None:
                rep.err(where, f"ADDED component '{c.name}' already exists; use MODIFIED")
                continue
            index[c.name] = len(comps)
            comps.append(c)
            log.append(f"add     component {c.name}")
        elif k is None:
            rep.err(where, f"{c.section} component '{c.name}' is not in the system map")
        elif c.section == "MODIFIED":
            comps[k] = c
            log.append(f"modify  component {c.name}")
        else:
            comps[k] = None  # type: ignore[call-overload]
            log.append(f"remove  component {c.name}")
    blocks = "\n".join(c.text for c in comps if c is not None)
    out = pre.rstrip() + "\n\n" + blocks
    if trailer.strip():
        out = out.rstrip() + "\n\n" + trailer.strip() + "\n"
    return out.rstrip() + "\n", log, rep


def change_focus(change: Change) -> set | None:
    """Components a change is answerable for: those its system delta names. None (all of them)
    when the change creates the map."""
    delta = change.p(SYSTEM_FILE)
    if not change.ws.system.is_file():
        return None
    return {c.name for c in parse_components(read(delta), delta=True)[0]} if delta.is_file() else set()


def effective_system(change: Change) -> tuple[SystemMap | None, Report, list[str], str | None]:
    """The map as it will be after this change: living map + the change's system delta.
    Returns (map or None when no map is in use, report, merge log, merged text). Problems with
    components the change does not name are warnings: they are the living map's to fix."""
    ws = change.ws
    delta = change.p(SYSTEM_FILE)
    living = read(ws.system) if ws.system.is_file() else None
    focus = change_focus(change)
    if not delta.is_file():
        if living is None:
            return None, Report(), [], None
        m, rep = build_map(living, SYSTEM_FILE, focus)
        return m, rep, [], living
    text, log, rep = merge_system(living, read(delta), change.rel(delta))
    if living is not None:   # line-level problems are reported against the file that has them
        lrep = parse_components(living, delta=False)[1]
        for e in lrep.errors:
            rep.warn(SYSTEM_FILE, e + OUTSIDE_CHANGE)
        for w in lrep.warnings:
            rep.warn(SYSTEM_FILE, w)
    m, mrep = build_map(text, f"{SYSTEM_FILE} after this change", focus)
    rep.errors += [e for e in mrep.errors if not re.search(r": line \d+: ", e)]
    rep.warnings += [w for w in mrep.warnings if not re.search(r": line \d+: ", w)]
    return m, rep, log, text


def change_capabilities(change: Change) -> dict[str, set]:
    """capability -> requirement IDs it will hold after this change."""
    out: dict[str, set] = {}
    for rid, (cap, _) in load_living(change.ws).items():
        out.setdefault(cap, set()).add(rid)
    for f in change.delta_specs():
        cap = capability_of(change, f)
        out.setdefault(cap, set())
        for r in parse_requirements(read(f), delta=True)[0]:
            (out[cap].discard if r.section == "REMOVED" else out[cap].add)(r.id)
    return out


def change_unowned(change: Change, paths: list[str], must_be_gone: bool) -> list[str] | None:
    """Paths owned by no component once this change is done, or None when the map does not merge
    with this change (ownership cannot be judged; `check <id> system` says why). A path the living
    map still owns is allowed when it is removed (a REMOVED component's files are deleted): in
    the backlog always, in a sprint's diff only if the file is gone."""
    m, rep, _, _ = effective_system(change)
    if m is None:
        return []
    if not rep.ok:
        return None
    living_m = living_system(change.ws)[0] if change.p(SYSTEM_FILE).is_file() else None
    out = []
    for p in unowned(paths, m):
        if living_m and not unowned([p], living_m) and not (must_be_gone and (change.ws.project / p).exists()):
            continue
        out.append(p)
    return out


def system_plan(change: Change, plan: dict[Path, str]) -> list[str]:
    """Plan the merged map for archive and verify it in memory (nothing is written here)."""
    delta = change.p(SYSTEM_FILE)
    if not delta.is_file():
        return []
    m, rep, log, text = effective_system(change)
    if not rep.ok or m is None or text is None:
        die("system map merge failed; nothing was written:\n  " + "\n  ".join(rep.errors))
    before = living_system(change.ws)[0]
    dcomps = parse_components(read(delta), delta=True)[0]
    touched = {c.name: c for c in dcomps}
    problems = []
    for c in dcomps:
        hit = m.comps.get(c.name)
        if c.section == "REMOVED":
            if hit:
                problems.append(f"component '{c.name}' still present after REMOVED")
        elif not hit or hit.text != c.text:
            problems.append(f"component '{c.name}' differs from the delta after merge")
    for name, c in (before.comps.items() if before else []):
        if name not in touched and (name not in m.comps or m.comps[name].text != c.text):
            problems.append(f"component '{name}' was not part of this change but changed during merge")
    if problems:
        die("system map verification failed; nothing was written:\n  " + "\n  ".join(problems))
    plan[change.ws.system] = text
    return log + [f"verified: system map has {len(m.comps)} component(s)"]

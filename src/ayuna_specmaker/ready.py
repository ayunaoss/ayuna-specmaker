"""May a component be built now? Only when everything that it needs, through the whole chain, is complete and up to date with its
latest signed design, rework included (design 4.7)."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection
from typing import NamedTuple

from .approvals.progress import State, Works, awaited, state_of, unfinished, works
from .files import path_named, task_paths
from .git.states import NoComparison, Repo
from .linked.current import check_current
from .model.attempts import attempts
from .model.backlog import Backlog, Story, parse_backlog
from .model.building import before, targets
from .model.record import own_record
from .model.roadmap import ROADMAP_FILE
from .model.state import CODE, Places
from .model.workspace import Change, Workspace
from .needs import check_needs
from .plan_order import all_needs
from .rework import amend_first, signed_works
from .rows import plan_now
from .specs import change_requirements, load_living
from .system.delta import effective_system
from .system.map import Place, SystemMap, owners_of, place_of
from .system.order import needs
from .system.page import living_system
from .system.revisions import new_designs
from .targets import check_milestone, check_targets, check_unbuilt
from .util import Report, read


def built_components(c: Change, b: Backlog | None = None) -> list[str]:
    """The components that the tasks of the plan change."""
    return sorted({x for _, x, _ in _built(c, b, effective_system(c)[0])})


def built_places(c: Change, b: Backlog | None = None) -> Places:
    """Each component with named implementations -> all of them -> do the tasks of the plan change it?"""
    m = effective_system(c)[0]
    done = {(x, p.name) for _, x, p in _built(c, b, m)}
    return {x: {p.name: (x, p.name) in done for p in m.places(x)} for x in m.comps if m.places(x)[0].named} if m and m.named else {}


def _built(c: Change, b: Backlog | None, m: SystemMap | None) -> list[tuple[str, str, Place]]:
    """(story, component, implementation) for each task. Where an implementation has several components, the requirements and parts that the story
    names say which of them it is about; without such a name, all of them."""
    f, out = c.p("backlog.md"), list[tuple[str, str, Place]]()
    if m is None or c.kind not in CODE:
        return out
    b = b or (parse_backlog(read(f))[0] if f.is_file() else Backlog())
    of = {rid: cap for rid, (cap, _) in load_living(c.ws, before(c).pages).items()} | {r.id: cap for cap, r in change_requirements(c)} if m.named else {}
    for s in b.stories.values():
        for p in (place_of(x, m) for x in task_paths(s)) if not s.wont else ():
            there = [x for x in p.covers if x in m.comps] if p else []
            out += [(s.id, x, p) for x in ([x for x in there if x in _about(s, of)] if len(there) > 1 else []) or there if p]
    return out


def files_of(c: Change, b: Backlog, sid: str) -> dict[str, list[str]]:
    """Component -> the files there that the tasks of this story name."""
    m, out, one = effective_system(c)[0], dict[str, list[str]](), Backlog()
    one.stories = {sid: b.stories[sid]}
    for _, x, p in _built(c, one, m):
        out[x] = [f for f in task_paths(b.stories[sid]) if m and (at := place_of(f, m)) and at.name == p.name]
    return out


def _about(s: Story, of: dict[str, str]) -> set[str]:
    """The components whose requirements or parts the story names."""
    ids = {*(sc.rsplit(".", 1)[0] for sc in s.covers), *s.removes, *(re.sub(r"\.\d+$", "", x) for x in s.design)}
    return {*(of[x].split("/")[0] for x in ids if x in of), *(re.split(r"[/#\s]", x)[0] for x in s.design)}


def needed(m: SystemMap, names: list[str]) -> dict[str, list[str]]:
    """Component -> the way to it from one of these, for everything that they need, directly or not."""
    out, todo = dict[str, list[str]](), [(x, [x]) for x in names if x in m.comps]
    while todo:
        name, way = todo.pop(0)
        for x in needs(m.comps[name]):
            if x in m.comps and x not in out:
                out[x] = [*way, x]
                todo.append((x, out[x]))
    return out


def designs_built(c: Change) -> set[str]:
    """The components whose latest signed design this change itself builds: that it designs, that its build file names, or whose rework it has."""
    rows = (c.state["approval"] or {}).get("rework", [])
    return {*new_designs(c), *(t.component for t in (targets(own_record(c))[0] if c.kind == "build" else ())), *(r["component"] for r in rows if r["here"])}


def waits_for(m: SystemMap, found: Works, names: list[str], uid: str = "", mine: Collection[str] = ()) -> list[str]:
    """Why these components can't be built now. `mine`: what the change brings up to date itself; the plan has that first (`out_of_order`)."""
    out = []
    for name, way in needed(m, names).items():
        if name not in mine and (why := unfinished(found, name, uid)):
            out.append(f"'{way[0]}' needs '{name}'" + (f" (through {', '.join(way[1:-1])})" if len(way) > 2 else "") + f", and {'; '.join(why)}")
    return out


def out_of_order(c: Change, b: Backlog | None = None) -> list[str]:
    """Stories that build a component before this change has finished what that component needs (design 4.7)."""
    m, f = effective_system(c)[0], c.p("backlog.md")
    b = b or (parse_backlog(read(f))[0] if f.is_file() else Backlog())
    at, by, mine, out = {sid: n for n, ids in b.plan.items() for sid in ids}, dict[str, set[str]](), designs_built(c), list[str]()
    for sid, x, _ in _built(c, b, m):
        by.setdefault(x, set()).add(sid)
    for name in by if m else ():
        for need in (x for x in needed(m, [name]) if x in mine and x in by):
            for sid in sorted(by[name] & at.keys()):
                if late := sorted(x for x in by[need] & at.keys() - {sid} if at[x] >= at[sid] and x not in all_needs(b, sid)):
                    out.append(f"{sid} builds '{name}', which needs '{need}', and {', '.join(late)} builds that: it must be finished first, "
                               f"in an earlier sprint, or named under **Depends** of {sid}")
    return out


def check_ready(c: Change, repo: Repo, also: Callable[[Workspace], Report] | None = None, files: Collection[str] = ()) -> Report:
    """Everything that stops the work on this change until something else is built. `also`: a check in the project of the design. `files`: what was
    changed in fact, so that a component counts too when no task names it."""
    rep = Report()
    if c.ws.linked:
        rep.extend(check_current(c.ws, also=also))
    elif also:
        rep.extend(also(c.ws))
    m = effective_system(c)[0] if c.kind in CODE else None
    if m is None:
        return rep
    found, b = works(c.ws, repo), parse_backlog(read(f))[0] if (f := c.p("backlog.md")).is_file() else Backlog()
    tasks = [x for s in b.stories.values() for x in task_paths(s)]
    names = sorted({*built_components(c, b), *owners_of([x for x in files if not path_named(x, tasks)], m)})
    for why in amend_first(c, found):
        rep.err("out of date", why)
    if c.kind == "build":
        for why in check_targets(c, found).errors:
            rep.err("out of date", why)
    else:
        rep.extend(check_unbuilt(names, found))
    for why in waits_for(m, found, names, c.state["change_uid"], designs_built(c)):
        rep.err("not ready", why)
    for why in out_of_order(c, b):
        rep.err("backlog.md", why)
    return rep


def check_agrees(c: Change) -> Report:
    """`Needs` in the roadmap names each feature that the components of this change wait for (design 4.4). The other way round is free: a
    feature can need another for its own reasons. A later phase doesn't ask again: `check_start` says what a sprint waits for."""
    rep, rows, m = Report(), plan_now(c.ws).rows, effective_system(c)[0]
    if c.kind not in ("code", "design") or c.phase not in ("propose", "accredit", "scrum") or not rows or m is None:
        return rep
    mine, tries, found = {*new_designs(c), *built_components(c)}, attempts(c.ws), signed_works(c.ws)
    named, todo = set[str](), list(rows[c.feature].needs) if c.feature in rows else []
    while todo:
        if (x := todo.pop()) in rows and x not in named:
            named.add(x)
            todo += rows[x].needs
    for name, way in needed(m, sorted(mine)).items():
        for cid in awaited(found, name, c.state["change_uid"]) if name not in mine else ():
            feature = next((f for f, t in tries.items() if any(a.id == cid for a in t)), cid)
            why = f"'{way[0]}' needs '{name}'" + (f" (through {', '.join(way[1:-1])})" if len(way) > 2 else "") + f", and '{cid}' changes that"
            if feature in named or feature == c.feature:
                continue
            if feature not in rows:
                rep.warn(ROADMAP_FILE, f"{why}. It has no row, so the order of the roadmap doesn't show that '{c.feature}' waits for it")
            elif c.feature in rows:
                rep.err(ROADMAP_FILE, f"{why}: name '{feature}' under `Needs` of '{c.feature}'")
            else:
                rep.err(ROADMAP_FILE, f"{why}: add a row for '{c.feature}' with '{feature}' under `Needs`")
    return rep


def check_start(c: Change, repo: Repo) -> Report:
    """The same, and what only the start of a sprint needs."""
    mine = {d for t in targets(own_record(c))[0] for d in t.designs} if c.kind == "build" else set()
    rep = check_ready(c, repo, (lambda ws: check_milestone(ws, mine)) if mine else None)
    rep.extend(check_needs(c, repo))
    return rep


class Standing(NamedTuple):
    """Where a component is, and why it isn't complete (empty: it is)."""

    state: State
    open: list[str]


def standings(ws: Workspace) -> dict[str, Standing]:
    m = living_system(ws)[0]
    found = signed_works(ws)
    return {name: Standing(state_of(found, name, [p.name for p in m.places(name) if p.named]), unfinished(found, name)) for name in m.comps} if m else {}


def why_waiting(c: Change, start: bool = False) -> list[str]:
    """The same for `next` and `status`, which also work where Git can't compare. `start`: a sprint is to start."""
    try:
        return (check_start if start else check_ready)(c, Repo(c.ws)).errors
    except NoComparison:
        return []

"""What a `build` change builds (design 4.8): the table in its build file, against the designs that are signed and wait."""

from __future__ import annotations

from collections.abc import Iterable

from .approvals.progress import Works, for_build, is_left, revisions, to_build
from .model.attempts import attempts, newest
from .model.building import HEAD, Target, sources, targets
from .model.record import WHERE, own_record
from .model.roadmap import all_features, living_roadmap
from .model.shown import on_disk
from .model.workspace import HERE, Change, Workspace
from .rows import plan_now
from .spikes import is_spike
from .system.order import build_order, components
from .system.places import read_places
from .system.revisions import designs
from .util import Report


def waiting(ws: Workspace, found: Works) -> list[Target]:
    """A row for each component with a finished design that nothing has built, and each implementation of it in this project, in the order to
    build them."""
    pages = on_disk(ws).pages
    comps, places, known, out = components(pages), read_places(pages), sources(ws), list[Target]()
    numbers = revisions(found, comps)
    for x in build_order(comps):
        left = for_build(found, x, known)
        named = {p.name: p.project for p in places if x in p.covers}
        now = list(named) or [comps[x].path]
        for where in (w for w in now if named.get(w, HERE) == ws.name):
            if ids := tuple(dict.fromkeys(d for d, at in left if is_left(at, where, now))):
                out.append(Target(x, where, numbers[x], ids))
    return out


def check_targets(c: Change, found: Works) -> Report:
    """Each row names the latest signed design of a component, and everything of it that isn't built. Nothing else may be designed meanwhile."""
    rep = Report()
    rows, odd = targets(own_record(c))
    for x in odd:
        rep.err(WHERE, x)
    want = {(t.component, t.where): t for t in waiting(c.ws, found)}
    seen = set[tuple[str, str]]()
    for t in rows:
        if (t.component, t.where) in seen:
            rep.err(WHERE, f"'{t.component}' ({t.where}) is there twice")
        seen.add((t.component, t.where))
        w = want.get((t.component, t.where))
        if not w and (mine := [x for x in want.values() if x.component == t.component]):
            rep.err(WHERE, f"'{t.component}' has nothing that waits to be built in '{t.where}'. Its rows are:\n      " + "\n      ".join(x.line() for x in mine))
        elif not w:
            rep.err(WHERE, f"'{t.component}' has no finished design that waits to be built: take the row out")
        elif (w.revision, set(w.designs)) != (t.revision, set(t.designs)):
            rep.err(WHERE, f"the row of '{t.component}' isn't its latest signed design. It must be:\n      {w.line()}")
        for other in found.values():
            if other.open and other.uid != c.state["change_uid"] and t.component in other.now.revisions:
                rep.err(WHERE, f"'{other.id}' changes the design of '{t.component}', and isn't finished: finish it, and take the row that `check` prints then")
            if other.open and other.uid != c.state["change_uid"] and t.component in other.now.implements and t.where in other.now.implements[t.component].at:
                rep.err(WHERE, f"'{other.id}' builds '{t.component}' ({t.where}) already: one change builds it at a time")
    if not rows and not odd:
        rep.err(WHERE, "names no component. " + ("These designs wait to be built:\n      " + "\n      ".join([HEAD, "|---|---|---|---|", *(t.line() for t in want.values())])
                                               if want else "No finished design waits to be built: a change of kind `design` comes first"))
    return rep


def check_unbuilt(names: Iterable[str], found: Works) -> Report:
    """What another kind of change can't build or sign: a design that waits for its `build` change."""
    rep = Report()
    for name in names:
        for x in to_build(found, name):
            rep.err("not ready", f"the design '{x}' of '{name}' isn't built yet: a change of kind `build` builds it first (`new <id> --kind build`)")
    return rep


def implemented(c: Change) -> dict[str, dict]:
    """The table as a statement holds it."""
    if c.kind != "build":
        return {}
    now = designs(on_disk(c.ws))
    out = dict[str, dict]()
    for t in targets(own_record(c))[0]:
        out.setdefault(t.component, {"revision": t.revision, "fingerprint": now.get(t.component, ""), "at": {}})["at"][t.where] = list(t.designs)
    return out


def check_milestone(ws: Workspace, mine: set[str]) -> Report:
    """Building starts when the whole milestone is designed, so that a later design of it doesn't change what was just built. `ws`: the
    project of the design, `mine`: the designs to build."""
    rep = Report()
    features, rows, tries = all_features(living_roadmap(ws)[0]), plan_now(ws).rows, attempts(ws)
    of = {rows[x].milestone for x, found in tries.items() if x in rows and any(a.id in mine for a in found)}
    for x in features:
        if x not in rows or rows[x].milestone not in of or is_spike(ws, x, rows):
            continue
        a = newest(tries, x)
        signed = a and (a.state in ("designed", "archived") or a.state == "active" and (ws.change(a.id).state["approval"] or {}).get("status") == "approved")
        if not signed:
            rep.err("not ready", f"milestone '{rows[x].milestone}' isn't designed completely: '{x}' has no signed design")
    return rep


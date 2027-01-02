"""The rework table in section 2: what a changed design means for each place where a component is built (design 4.7)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import NamedTuple

from .approvals.progress import CHANGE_RE, STORY_RE, Works, asked_to_amend, is_left, open_rework, state_of, unbuilt, works
from .documents import boundary_paths
from .git.states import NoComparison, Repo
from .linked.projects import EVIDENCE_RE, HOW, checkouts, evidence_of, evidence_problem
from .model.blocks import INDEX, component_of
from .model.building import before, load_record
from .model.master import find
from .model.parts import named_rows, plain
from .model.record import WHERE, Record
from .model.state import CODE, Places, Rework
from .model.workspace import Change, Workspace
from .system.contracts import change_contracts
from .system.delta import effective_system, living_before, place_changes
from .system.drafts import replaced
from .system.map import Component, Place, SystemMap, place_of
from .system.revisions import concerns
from .util import Report

COLUMNS = ("Component", "Implementation", "Because", "Outcome", "What, or why not")
HEAD = "| " + " | ".join(COLUMNS) + " |"
OUTCOMES = ("rework", "not affected")
UNBUILT = "nothing of it is built there yet, so it is built to this design"


class Wanted(NamedTuple):
    """A row that the table must have."""

    component: str
    where: str                          # an implementation, the Path of the component, or `change <id>`
    because: tuple[str, ...]
    settles: tuple[str, ...] = ()       # finished changes whose open rework it answers
    design: str | None = None           # of the change in progress
    unbuilt: bool = False               # nothing is built there: the script answers it

    def line(self) -> str:
        return f"| {self.component} | {self.where} | {'; '.join(self.because)} | | |"


def read_rows(record: Record) -> list[Rework | str]:
    """The rows as they are written, or what is wrong with one."""
    out: list[Rework | str] = []
    for r in named_rows(record.seen(2), "component"):
        if [x.lower() for x in r] != [x.lower() for x in COLUMNS]:
            return [f"the table of components needs exactly the columns '{HEAD}'"]
        comp, where, because, outcome, why = (" ".join(x.split()) for x in r.values())
        comp, where, name = plain(comp), plain(where), plain(outcome).lower()
        if not any((comp, where, because, outcome, why)):
            continue
        label = f"the row of {comp or '(no component)'} ({where or 'no implementation'})"
        if lacks := [c for c, x in zip(COLUMNS, (comp, where, because, outcome, why), strict=True) if not x.strip("-–— ")]:
            out.append(f"{label} doesn't say: {', '.join(lacks)}")
        elif name not in OUTCOMES:
            out.append(f"{label} has the outcome '{plain(outcome)[:40]}'; write 'rework' or 'not affected'")
        else:
            out.append(Rework(component=comp, where=where, because=because, outcome="rework" if name == "rework" else "not affected", why=why))
    return out


def is_story(r: Rework) -> bool:
    return bool(STORY_RE.fullmatch(r.where))


def signed_works(ws: Workspace) -> Works:
    """Also what is signed on main. Without Git only what is here: nothing is approved then anyway."""
    try:
        return works(ws, Repo(ws))
    except NoComparison:
        return works(ws)


Why = dict[str, list[str]]              # component -> why it could be wrong now


def _changed(c: Change, living: SystemMap, after: SystemMap) -> tuple[Why, Why]:
    """Those whose own design changes, and those to which a changed block of index.md applies."""
    own, wide = dict[str, list[str]](), dict[str, list[str]]()
    record, pages = load_record(c), before(c).pages
    there = [x for x in living.comps if x in after.comps]
    for name in dict.fromkeys(n for page, _ in record.changes if (n := component_of(page))):
        own[name] = ["section 8 changes its design"]
    for key in sorted(set(change_contracts(c)[1]) | replaced(c)):
        own.setdefault(key.split("/")[0], []).append(f"its contract `{key.split('/')[1]}` changes")
    for page, b in record.changes:
        if page == INDEX:
            old = find(pages, page, b.key)
            for name in there:
                if (b.change != "removed" and concerns(b, name)) or (old and concerns(old, name)):
                    wide.setdefault(name, []).append(f"'{b.title}' applies to it")
    return {x: why for x, why in own.items() if x in there}, wide


def _relation(c: Component, changed: set[str]) -> list[str]:
    return [*(f"depends on {x}" for x in c.depends if x in changed), *(f"uses `{u}`" for u in c.uses if u.split("/")[0] in changed),
            *(f"supports {x}" for x in c.supports if x in changed)]


def dependents(names: set[str], *maps: SystemMap | None) -> dict[str, list[str]]:
    """Component -> how it relates to these, for each one that depends on them, uses their contracts or supports them."""
    out = dict[str, list[str]]()
    for m in maps:
        for c in m.comps.values() if m else ():
            if why := _relation(c, names - {c.name}):
                out[c.name] = list(dict.fromkeys([*out.get(c.name, []), *why]))
    return out


def _places(name: str, living: SystemMap | None, after: SystemMap) -> list[Place]:
    """Where a component is built after the change. One that only moves keeps the Path it has now in the table."""
    was = living.places(name) if living and name in living.comps else []
    return was if was and not was[0].named and not after.places(name)[0].named else after.places(name)


def _places_changed(c: Change, living: SystemMap, after: SystemMap) -> dict[tuple[str, str], str]:
    """(component, implementation) -> what section 8 changes about that place. A new component is built in all its implementations."""
    out, keys = dict[tuple[str, str], str](), {b.key for b in place_changes(c)}
    for name in after.comps:
        places = after.places(name)
        if name not in living.comps and len(places) > 1 and c.kind == "code":
            out |= {(name, p.name): "it is new there" for p in places}
        for p in places if name in living.comps else ():
            was = living.named.get(p.name)
            if p.named and p.name in keys and (not was or name not in was.covers):
                out[name, p.name] = "it is built there now"
            elif p.named and was and p.name in keys and (was.folders, was.covers[name], was.project, was.contracts) != (p.folders, p.covers[name], p.project, p.contracts):
                out[name, p.name] = f"its part in {p.name} changes"
    return out


def _not_there(c: Change, name: str, p: Place) -> bool:
    """Is everything that section 8 changes in this component a requirement that this implementation doesn't cover?"""
    blocks = [b for page, b in load_record(c).changes if component_of(page) == name]
    return bool(blocks) and all(b.group == "Requirements" and not p.takes(name, b.key) for b in blocks) and not any(
        x.split("/")[0] == name for x in (*change_contracts(c)[1], *replaced(c)))


def wanted(c: Change, found: Works) -> list[Wanted]:
    """Every place that this design could make wrong, and what earlier designs left open where it builds."""
    if c.kind == "build":               # the designs that it builds had their table
        return []
    living, after = living_before(c)[0], effective_system(c)[0]
    if not living or not after:
        return []
    own, why = _changed(c, living, after)
    only = {(x, p.name) for x in own if x not in why for p in after.places(x) if p.named and _not_there(c, x, p)}
    for name, more in (*own.items(), *dependents({*own, *why}, living, after).items()):
        if name in living.comps and name in after.comps:
            why[name] = list(dict.fromkeys([*why.get(name, []), *more]))
    related = dependents({*own, *why}, living, after)
    builds = [(x, p) for path in (boundary_paths(c) if c.kind in CODE else ()) if (p := place_of(path, after)) for x in p.covers if x in living.comps]
    gone = [x for p in living.named.values() if p.name not in after.named for x in p.covers if x in after.comps]
    builds += [(x, p) for x in gone for p in after.places(x)]      # what was left there passes to the others
    return _rows(c, found, after, why, builds, _places_changed(c, living, after), {x for x in only if x[0] not in related})


def _rows(c: Change, found: Works, m: SystemMap, why: Why, builds: Iterable[tuple[str, Place]] = (), there: dict[tuple[str, str], str] | None = None,
          but: Iterable[tuple[str, str]] = ()) -> list[Wanted]:
    """One for each implementation. `builds`: what the change works on, `there`: why one of them is affected, `but`: those that aren't."""
    out, there, touched, living = [], there or {}, {(x, p.name) for x, p in builds}, living_before(c)[0]
    for name in sorted({*why, *(x for x, _ in there), *(x for x, _ in touched if open_rework(found, x))} & m.comps.keys()):
        new = living is not None and name not in living.comps
        if not new and not state_of(found, name).built and any(w.open and name in w.now.revisions for w in found.values()):
            continue                    # nothing of it is built, and the row of the change that designs it stands for it
        left, places = open_rework(found, name), _places(name, living, m)
        for p in places:
            mine = [x for x, at in left.items() if is_left(at, p.label, [y.label for y in places])]
            because = [*([] if (name, p.name) in but else why.get(name, ())), *([there[name, p.name]] if (name, p.name) in there else ())]
            if because or (mine and (name, p.name) in touched):
                out.append(Wanted(name, p.label, (*because, *(f"open rework from {x}" for x in mine)), tuple(mine), None, unbuilt(found, name, p.label)))
    for w in sorted(found.values(), key=lambda w: w.id):
        if w.open and w.uid != c.state["change_uid"] and (hit := sorted(why.keys() & {*w.now.builds, *w.now.revisions})):
            out.append(Wanted(hit[0], f"change {w.id}", (f"it is being built, and works on {', '.join(hit)}",), (), w.design))
    return out


def suggested(c: Change, names: set[str]) -> list[Wanted]:
    """For the analysis, before section 8 exists: these components and what relates to them."""
    living = living_before(c)[0]
    if not living:
        return []
    names = names & living.comps.keys()
    why = {x: ["its design changes"] for x in names} | {x: w for x, w in dependents(names, living).items() if x not in names}
    return [w for w in _rows(c, signed_works(c.ws), living, why) if not w.unbuilt]


def answers(c: Change, record: Record, found: Works) -> tuple[list[Rework], list[str]]:
    """(the rows with what they settle, everything that is wrong with the table)."""
    rows, need = [r for r in read_rows(record)], {(w.component if not CHANGE_RE.fullmatch(w.where) else "", w.where): w for w in wanted(c, found)}
    problems = [r for r in rows if isinstance(r, str)]
    good, seen, out = [r for r in rows if isinstance(r, Rework)], set[tuple[str, str]](), list[Rework]()
    living, after = living_before(c)[0], effective_system(c)[0]
    for r in good:
        what, key = f"the row of {r.component} ({r.where})", ("" if CHANGE_RE.fullmatch(r.where) else r.component, r.where)
        if (key if not is_story(r) else ("story", r.where)) in seen:
            problems.append(f"{what} is there twice")
        seen.add(key if not is_story(r) else ("story", r.where))
        new = after is not None and key in need and r.component in after.comps
        m = after if after and r.component in after.comps else living
        places = _places(r.component, living, m) if m and r.component in m.comps else []
        if not new and (not living or r.component not in living.comps):
            problems.append(f"{what}: '{r.component}' is no component of the master design; a new one needs no row")
        elif not is_story(r) and not CHANGE_RE.fullmatch(r.where) and r.where not in (labels := [p.label for p in places]):
            problems.append(f"{what}: Implementation is " + (f"one that covers the component ({', '.join(labels)})" if places and places[0].named
                            else f"the Path of the component, '{', '.join(labels)}'") + ", a change in progress (`change <id>`), or a story (S2)")
        if r.outcome == "not affected" and not is_story(r) and (why := _unproven(c, r, next((p for p in places if p.label == r.where), None))):
            problems.append(f"{what} {why}")
        w = need.get(key)
        if w and (silent := [x for x in w.settles if x not in r.because]):
            problems.append(f"{what} must say under Because: {', '.join(f'open rework from {x}' for x in silent)}")
        if w and not w.settles and (new_ones := [x for x in w.because if _bare(x) not in _bare(r.because)]):
            problems.append(f"{what} doesn't say under Because: {'; '.join(new_ones)}. The design changed since: look at the row again")
        out.append(r.model_copy(update={"settles": list(w.settles), "design": w.design}) if w else r)
    missing = [w for key, w in need.items() if key not in seen]
    out += [Rework(component=w.component, where=w.where, because="; ".join(w.because), outcome="rework", why=UNBUILT, settles=list(w.settles), unbuilt=True)
            for w in missing if w.unbuilt]
    if lacks := [w for w in missing if not w.unbuilt]:
        problems.append(f"the table of components lacks {len(lacks)} row(s). Add them, fill in Outcome (rework, or not affected) and the last column, and have "
                        "the user confirm section 2 again:\n      " + "\n      ".join([HEAD, "|" + "---|" * len(COLUMNS), *(w.line() for w in lacks)]))
    return out, problems


def _bare(text: str) -> str:
    return " ".join(re.sub(r"[`*'\"\\]", "", text).lower().split())


def _unproven(c: Change, r: Rework, place: Place | None) -> str:
    """Why a row that says 'not affected' can't be believed, or "". What shows it is in the project where the component is built."""
    found = EVIDENCE_RE.findall(r.why)
    project = place.project if place else c.ws.name
    if project != c.ws.name and (there := checkouts(c.ws)[project]).folder is None:
        return (f"says 'not affected', and the code of the project '{project}' can't be read: {there.problem}. So that is unknown, and no guess: set {HOW}, "
                "or answer `rework`")
    folders = place.folders if place else ["."]           # the row of another change can point anywhere in the code
    wrong = [f"{x}: {why}" for x in found if evidence_of(c.ws, x)[0] == project and (why := evidence_problem(c.ws, x, folders))]
    if len(wrong) < sum(evidence_of(c.ws, x)[0] == project for x in found):
        return ""
    how = "code:<path>:<line>" if project == c.ws.name else f"code:{project}:<path>:<line>"
    return f"says 'not affected' without evidence: name the place in the code that shows it, as {how}" + (f" ({'; '.join(wrong) or ', '.join(found) + ' is in another project'})" if found else "")


def check_rework(c: Change, record: Record, rep: Report) -> None:
    for x in answers(c, record, signed_works(c.ws))[1]:
        rep.err(WHERE, f"section 2: {x}")


def signed_rows(c: Change, builds: list[str], places: Places) -> list[dict]:
    """The rows as a statement holds them. Those of a design that is in force stay, and the plan says what is done here."""
    a = c.state["approval"]
    rows = [Rework.model_validate(r) for r in a["rework"]] if a else answers(c, load_record(c), signed_works(c.ws))[0]
    def here(r: Rework) -> bool:
        return places[r.component].get(r.where, False) if r.component in places else r.component in builds
    return [r.model_copy(update={"here": r.outcome == "rework" and not is_story(r) and not CHANGE_RE.fullmatch(r.where) and here(r)}).model_dump() for r in rows]


def left_open(rows: list[dict]) -> list[str]:
    return [f"{r['component']} ({r['where']}): {r['why']}" for r in rows
            if r["outcome"] == "rework" and not r["here"] and not r["unbuilt"] and not CHANGE_RE.fullmatch(r["where"]) and not STORY_RE.fullmatch(r["where"])]


def amend_first(c: Change, found: Works) -> list[str]:
    """What was signed elsewhere since this design was, and makes it wrong."""
    out = [f"'{x}' changed a design that this change relies on, and its signed table says that this change has to follow: take that in with a request and `amend`"
           for x in asked_to_amend(found, c.state["change_uid"])]
    settled = {x for r in (c.state["approval"] or {}).get("rework", []) for x in r["settles"]}
    mine = found.get(c.state["change_uid"])
    for name in mine.now.builds if mine else ():
        taken = mine.now.implements[name].designs if name in mine.now.implements else set()        # of a `build` change
        places = mine.now.places.get(name, {})
        out += [f"'{x}' left rework for '{name}' after this design was approved, and this change builds '{name}': take it in with a request and `amend`"
                for x, at in open_rework(found, name).items() if x not in settled and x not in taken and (not places or any(is_left(at, p, places) for p, does in places.items() if does))]
    return out

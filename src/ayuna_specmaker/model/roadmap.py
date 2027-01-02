"""The roadmap: milestones, each with a table of features, in the order that the script works out (design 4.4).

docs/design/roadmap.md is optional. Which signature covers a row is told in rows.py."""

from __future__ import annotations

import heapq
import re
from typing import NamedTuple

from ..markdown import OPEN_BLOCK, scan, unclosed
from ..shape import Shape
from ..system.map import COMP_NAME_RE, NONE_VALUES
from ..util import CHANGE_ID_RE, Report, find_cycle, read, whole_number
from .attempts import attempts, newest
from .state import Row
from .workspace import Workspace

ROADMAP_FILE = "roadmap.md"
COLUMNS = ("Feature", "What it gives", "Priority", "Needs", "Because", "Risk", "Sprints")
HEADER = "| " + " | ".join(COLUMNS) + " |\n" + "|---" * len(COLUMNS) + "|\n"
PRIORITIES, RISKS = ("Must", "Should", "Could"), ("High", "Medium", "Low")      # what goes first stands first
MOST_SPRINTS = 3
LOOSE_RE = re.compile(r"\**Milestone\**\s*:", re.IGNORECASE)
MILESTONE_RE = re.compile(r"Milestone:\s*`?([^`]*?)`?")
GOAL_RE = re.compile(r"\**Goal\**\s*:\**\s*(.*)", re.IGNORECASE)
FIELD_LIKE_RE = re.compile(r"\**([A-Za-z]+(?: [A-Za-z]+)?)\**\s*:(?!//)")       # a URL ('See https://...') is prose


class Feature(NamedTuple):
    """A row of the roadmap, as it is written."""

    id: str
    line: int
    gives: str
    priority: str
    needs: tuple[str, ...]
    because: str
    risk: str
    sprints: str


class Milestone(NamedTuple):
    name: str
    line: int
    goal: str
    features: tuple[Feature, ...]


def none_or(text: str) -> str:
    return "" if text.strip("*_` ").lower() in NONE_VALUES else text.strip()


def parse_roadmap(text: str) -> tuple[list[Milestone], Report]:
    """'## Milestone: <name>' with '- Goal: ...' and one table. Prose is allowed; what looks like a field or a feature
    and can't be read is an error, because nobody would notice that it doesn't count."""
    rep, out = Report(), list[Milestone]()
    open_, goal_open, columns = False, False, list[str]()
    for x in scan(text):
        i, line, shape = x.no, x.seen, x.shape
        if x.kind:
            continue
        if shape.level:
            goal_open, columns = False, []
            m = MILESTONE_RE.fullmatch(shape.title) if shape.level == 2 else None
            if LOOSE_RE.match(shape.title) and not m:
                rep.err(f"line {i}", f"'{line.strip()[:60]}' must read '## Milestone: <name>', or the milestone is not read")
            elif open_ and shape.level > 2:
                rep.err(f"line {i}", f"heading '{line.strip()[:60]}' inside milestone '{out[-1].name}' would hide what follows from the checks")
            open_ = bool(m)
            out += [Milestone(m[1].strip(), i, "", ())] if m else []
        elif not open_:
            if shape.cells and shape.cells[0].lower() == "feature":
                rep.err(f"line {i}", "a table of features stands under no '## Milestone: <name>'")
        elif shape.cells:
            goal_open = False
            columns = _read_row(shape, i, columns, out, rep)
        elif not shape.indent and (m := GOAL_RE.fullmatch(shape.entry)):
            if out[-1].goal:
                rep.err(f"line {i}", f"milestone '{out[-1].name}' has two goals")
            out[-1], goal_open = out[-1]._replace(goal=none_or(m[1])), True
        elif goal_open and re.match(r"\s+\S", line):
            out[-1] = out[-1]._replace(goal=f"{out[-1].goal} {line.strip()}")
        else:
            goal_open, columns = False, columns if line.strip() else []
            if not shape.indent and (m := FIELD_LIKE_RE.match(shape.entry)):
                rep.err(f"line {i}", f"'{m[1].strip()}' in milestone '{out[-1].name}' is not read: a milestone has '- Goal: ...' and "
                        f"a table with the columns {', '.join(COLUMNS)}")
    if never := unclosed(text):
        rep.err(f"line {never}", OPEN_BLOCK)
    return out, rep


def _read_row(shape: Shape, no: int, columns: list[str], out: list[Milestone], rep: Report) -> list[str]:
    """Adds the feature of a table line to the last milestone. Returns the columns of the table it is in."""
    cells = shape.cells
    if not columns:
        if [x.lower() for x in cells] != [x.lower() for x in COLUMNS]:
            rep.err(f"line {no}", f"the table of features needs exactly the columns {', '.join(COLUMNS)}")
        elif out[-1].features:
            rep.err(f"line {no}", f"milestone '{out[-1].name}' has two tables of features; make it one")
        return list(COLUMNS)
    if shape.rule:
        return columns
    if len(cells) != len(COLUMNS):
        rep.err(f"line {no}", f"this row has {len(cells)} cells instead of {len(COLUMNS)}")
        return columns
    name, gives, priority, needs, because, risk, sprints = cells
    wanted = tuple(x.strip("`* ") for x in none_or(needs).split(",") if x.strip("`* "))
    feature = Feature(name.strip("`* "), no, none_or(gives), priority.strip("*_ ").capitalize(), wanted, none_or(because),
                      risk.strip("*_ ").capitalize(), sprints)
    out[-1] = out[-1]._replace(features=(*out[-1].features, feature))
    return columns


def living_roadmap(ws: Workspace) -> tuple[list[Milestone], Report]:
    f = ws.design / ROADMAP_FILE
    return parse_roadmap(read(f)) if f.is_file() else ([], Report())


def all_features(ms: list[Milestone]) -> dict[str, tuple[int, Feature]]:
    """Feature -> (position of its milestone, its row)."""
    return {f.id: (k, f) for k, m in enumerate(ms) for f in m.features}


def row_from(milestone: str, f: Feature) -> Row:
    """The row as a statement holds it. Only a roadmap that passes its checks is signed."""
    return Row(milestone=milestone, gives=f.gives, priority=f.priority, needs=sorted(f.needs), because=f.because, risk=f.risk,
               sprints=whole_number(f.sprints) or 0)


def feature_order(ms: list[Milestone]) -> list[str]:
    """What to build first: by milestone, then needs, priority, higher risk, position."""
    out: list[str] = []
    for m in ms:
        here = {f.id: f for f in m.features}
        waits = {f.id: {n for n in f.needs if n in here} for f in m.features}
        rank = {f.id: (_place(f.priority, PRIORITIES), _place(f.risk, RISKS), k) for k, f in enumerate(m.features)}
        ready = [(rank[x], x) for x, needs in waits.items() if not needs]
        heapq.heapify(ready)
        while ready:
            _, x = heapq.heappop(ready)
            out.append(x)
            for y, needs in waits.items():
                if x in needs:
                    needs.discard(x)
                    if not needs:
                        heapq.heappush(ready, (rank[y], y))
        out += [x for x in here if x not in out]        # in a cycle, which the check refuses
    return out


def _place(value: str, order: tuple[str, ...]) -> int:
    return order.index(value) if value in order else len(order)


def check_roadmap(ws: Workspace) -> Report:
    """Everything in roadmap.md that would make its order wrong or unclear (design 4.4)."""
    ms, rep = living_roadmap(ws)
    features, names, seen = all_features(ms), dict[str, int](), dict[str, str]()
    for m in ms:
        here = f"{ROADMAP_FILE} line {m.line}"
        if not COMP_NAME_RE.fullmatch(m.name):
            rep.err(here, f"milestone name '{m.name}' must be kebab-case (m1-identity)")
        elif m.name in names:
            rep.err(here, f"milestone '{m.name}' is also defined on line {names[m.name]}")
        names.setdefault(m.name, m.line)
        if not m.goal:
            rep.err(here, f"milestone '{m.name}' needs a '- Goal: ...' line")
        if not m.features:
            rep.warn(here, f"milestone '{m.name}' lists no features yet, so it is never done")
        for f in m.features:
            where = f"{ROADMAP_FILE} line {f.line}"
            if not CHANGE_ID_RE.fullmatch(f.id) or len(f.id) > 64:
                rep.err(where, f"'{f.id}' is no feature name (kebab-case, at most 64 characters)")
            if f.id in seen:
                rep.err(where, f"'{f.id}' is listed in milestone '{seen[f.id]}' already; keep it in one place")
            seen.setdefault(f.id, m.name)
            _check_feature(where, f, features, rep)
    if ring := find_cycle({x: list(f.needs) for x, (_, f) in features.items()}):
        rep.err(ROADMAP_FILE, "features need each other: " + " -> ".join(ring))
    needed = {n for _, f in features.values() for n in f.needs}
    for name, (_, f) in features.items():
        if f.gives.strip("*_` ").lower().startswith("spike:") and name not in needed:
            rep.warn(f"{ROADMAP_FILE} line {f.line}", f"no feature needs the spike '{name}': name it under Needs of each feature that its answer can change, so that it comes first")
    if not ms and (ws.design / ROADMAP_FILE).is_file():
        rep.warn(ROADMAP_FILE, "no '## Milestone: <name>' blocks found")
    _warn_progress(ws, ms, rep)
    return rep


def _warn_progress(ws: Workspace, ms: list[Milestone], rep: Report) -> None:
    """Work that runs ahead of an open milestone, and changes without a row."""
    progress = roadmap_progress(ws, ms)
    for k, p in enumerate(progress):
        for r in (r for r in p["features"] if r["state"] == "active"):
            if e := next((e for e in progress[:k] if not e["done"]), None):
                still = [f"{x['id']} {x.get('phase') or x['state']}" for x in e["features"] if x["state"] != "archived"] or ["no features listed"]
                rep.warn(ROADMAP_FILE, f"'{r['id']}' ({p['name']}) is active while earlier milestone '{e['name']}' is open ({', '.join(still)}); "
                         "if work there was dropped, take it out of the roadmap")
    for cid in ws.change_ids() if ms else ():
        c = ws.change(cid)
        if c.kind != "roadmap" and c.feature not in all_features(ms):
            rep.warn(ROADMAP_FILE, f"active change '{cid}' is in no milestone")


def _check_feature(where: str, f: Feature, features: dict[str, tuple[int, Feature]], rep: Report) -> None:
    for column, value, allowed in (("Priority", f.priority, PRIORITIES), ("Risk", f.risk, RISKS)):
        if value not in allowed:
            rep.err(where, f"{column} of '{f.id}' must be {', '.join(allowed[:-1])} or {allowed[-1]}")
    if not f.gives:
        rep.err(where, f"'{f.id}' doesn't say what it gives")
    sprints = whole_number(f.sprints)
    if not sprints or f.sprints != str(sprints):
        rep.err(where, f"Sprints of '{f.id}' must be a whole number, at least 1")
    elif sprints > MOST_SPRINTS:
        rep.warn(where, f"'{f.id}' takes {sprints} sprints; more than {MOST_SPRINTS} means that it should be split")
    if f.needs and not f.because:
        rep.err(where, f"'{f.id}' needs {', '.join(f.needs)}: 'Because' must say what exactly it uses from it")
    for name in f.needs:
        if name == f.id:
            continue                    # a cycle, reported once for the whole roadmap
        if name not in features:
            rep.err(where, f"'{f.id}' needs '{name}', which is no feature of the roadmap")
            continue
        at, other = features[name]
        if at > features[f.id][0]:
            rep.err(where, f"'{f.id}' needs '{name}', which belongs to a later milestone")
        if _place(other.priority, PRIORITIES) > _place(f.priority, PRIORITIES):
            rep.err(where, f"'{f.id}' ({f.priority}) needs '{name}', which has the lower priority {other.priority}")


def roadmap_progress(ws: Workspace, ms: list[Milestone]) -> list[dict]:
    """Per milestone: its features in order with their state (planned, active, archived or dropped), done and current
    flags. A row keeps the name of its feature; its state is that of the newest attempt."""
    if not ms:
        return []
    found, order, out, current_seen = attempts(ws), feature_order(ms), list[dict](), False
    for m in ms:
        rows = []
        for f in sorted(m.features, key=lambda x: order.index(x.id)):
            a = newest(found, f.id)
            row = {"id": f.id, "state": "planned" if a is None or a.state == "old" else a.state, "gives": f.gives, "priority": f.priority,
                   "needs": list(f.needs), "risk": f.risk, "sprints": whole_number(f.sprints)}
            if a and a.id != f.id:
                row["attempt"] = a.id
            if a and a.state == "active":
                row["phase"] = a.phase
            elif a and a.folder:
                row["folder"] = a.folder
            rows.append(row)
        n = sum(r["state"] == "archived" for r in rows)
        done = bool(rows) and n == len(rows)
        current = not done and not current_seen
        current_seen = current_seen or current
        out.append({"name": m.name, "goal": m.goal, "features": rows, "archived": n, "total": len(rows), "done": done, "current": current})
    return out


def milestone_of(progress: list[dict], feature: str) -> dict | None:
    return next((p for p in progress if any(r["id"] == feature for r in p["features"])), None)


def epic_of(ws: Workspace, feature: str) -> str | None:
    """The milestone that has this feature now."""
    return next((m.name for m in living_roadmap(ws)[0] if any(f.id == feature for f in m.features)), None)

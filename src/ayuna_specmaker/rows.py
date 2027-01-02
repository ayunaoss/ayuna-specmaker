"""The roadmap changes only by signature: which statement covers a row, and what a change may sign (design 4.1, 4.4)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import NamedTuple

from .approvals.statement import NAME_RE, RoadmapPart, Statement, read_statement
from .model.attempts import attempts, newest
from .model.roadmap import ROADMAP_FILE, feature_order, living_roadmap, row_from
from .model.state import Row
from .model.workspace import Change, Workspace
from .util import Report


class Plan(NamedTuple):
    """A roadmap: as it is now, or as the signatures left it."""

    rows: dict[str, Row]
    goals: dict[str, str]               # milestone -> goal, in order
    by: dict[str, str]                  # feature -> the change whose signature covers its row

    @property
    def total(self) -> int:
        return sum(r.sprints for r in self.rows.values())


def statements(ws: Workspace) -> Iterator[Statement]:
    """Every approval in the workspace that touches the roadmap, the oldest first."""
    found = []
    for top in (ws.archive, ws.changes):
        for f in top.glob("*/approvals/*.json") if top.is_dir() else []:
            if NAME_RE.fullmatch(f.name) and (s := read_statement(f.read_bytes())[0]) and s.verdict == "approved" and s.roadmap:
                found.append((datetime.fromisoformat(s.at).timestamp(), top == ws.changes, s.change, s.seq, s))
    return (x[-1] for x in sorted(found, key=lambda x: x[:4]))


def signed_plan(ws: Workspace, without: str = "") -> Plan:
    """`without`: as if this change had signed nothing."""
    rows, goals, by = dict[str, Row](), dict[str, str](), dict[str, str]()
    for s in statements(ws):
        assert s.roadmap
        if s.change == without:
            continue
        for name, row in s.roadmap.rows.items():
            if row:
                rows[name], by[name] = row, s.change
            else:
                rows.pop(name, None)
                by.pop(name, None)
        for name, goal in s.roadmap.goals.items():
            if goal is None:
                goals.pop(name, None)
            else:
                goals[name] = goal
        said = s.roadmap.milestones
        goals = {m: goals[m] for m in sorted(goals, key=lambda m: said.index(m) if m in said else len(said))}
    return Plan(rows, goals, by)


def plan_now(ws: Workspace) -> Plan:
    ms = living_roadmap(ws)[0]
    return Plan({f.id: row_from(m.name, f) for m in ms for f in m.features}, {m.name: m.goal for m in ms}, {})


def own_row(c: Change) -> Row | None:
    return plan_now(c.ws).rows.get(c.feature)


def changed_rows(now: Plan, signed: Plan) -> dict[str, Row | None]:
    """Rows that no signature covers as they are. None: taken out."""
    return {x: now.rows.get(x) for x in [*now.rows, *(signed.rows.keys() - now.rows.keys())] if now.rows.get(x) != signed.rows.get(x)}


def drafts(c: Change) -> set[str]:
    """Features of other open changes: their own signature will cover their rows."""
    return {c.ws.change(x).feature for x in c.ws.change_ids() if x != c.id}


def rows_to_sign(c: Change) -> dict[str, Row | None]:
    """The rows that this change's next signature covers: its own, and for `roadmap` and `spike` every other one
    that changed and is not the draft of another change."""
    now, signed = plan_now(c.ws), signed_plan(c.ws)
    changed, own = changed_rows(now, signed), c.feature
    if c.kind in ("roadmap", "spike"):
        theirs = {x for x in drafts(c) if x not in signed.rows}
        return {x: row for x, row in changed.items() if x == own or x not in theirs}
    return {own: changed[own]} if own in changed else {}


def roadmap_part(c: Change, only: dict[str, Row | None] | None = None) -> RoadmapPart | None:
    """What the next signature says about the roadmap; None when it changes nothing there. `only`: these rows."""
    now, signed = plan_now(c.ws), signed_plan(c.ws)
    rows = rows_to_sign(c) if only is None else only
    names = {r.milestone for r in rows.values() if r}
    goals: dict[str, str | None] = {m: g for m, g in now.goals.items() if signed.goals.get(m) != g and (c.kind == "roadmap" or m in names)}
    if c.kind == "roadmap":
        goals |= dict.fromkeys(signed.goals.keys() - now.goals.keys())
    if not rows and not goals and not (c.kind == "roadmap" and moved(now, signed)):
        return None
    return RoadmapPart(rows=rows, goals=goals, milestones=list(now.goals), order=feature_order(living_roadmap(c.ws)[0]), total=now.total,
                       before=signed.total)


def moved(now: Plan, signed: Plan) -> bool:
    """The milestones that both have stand in another order."""
    return [m for m in now.goals if m in signed.goals] != [m for m in signed.goals if m in now.goals]


def started(ws: Workspace, feature: str) -> str:
    """The attempt at a feature that is being built or is finished, or ""."""
    a = newest(attempts(ws), feature)
    return a.id if a and a.state in ("active", "archived", "designed") else ""


def not_mine(c: Change) -> list[str]:
    """Edits of the roadmap that this change may not sign, each as one sentence."""
    now, signed = plan_now(c.ws), signed_plan(c.ws)
    changed, theirs, out = changed_rows(now, signed), drafts(c), []
    if c.kind == "roadmap":
        if c.feature in now.rows:
            out.append(f"'{c.feature}' is this change, and also a feature in the table: the feature would count as built with it. Give the row another name")
        for x in rows_to_sign(c):
            if x != c.feature and (a := started(c.ws, x)) and x in signed.rows:
                out.append(f"'{x}' has started ('{a}'), so its row changes only with its own signature: put the row back")
        return out
    if c.kind != "spike":               # which rows a spike may change depends on its answer
        out += [f"'{x}' was {'taken out' if row is None else 'changed' if x in signed.rows else 'added'}, and no signature covers that"
                for x, row in changed.items() if x != c.feature and x not in theirs]
    ours = {r.milestone for x, r in now.rows.items() if x == c.feature or x in theirs or x in changed}
    out += [f"the goal of milestone '{m}' changed" for m, g in now.goals.items() if signed.goals.get(m, g) != g]
    out += [f"milestone '{m}' was added without a feature that is being designed" for m in now.goals if m not in signed.goals and m not in ours]
    out += [f"milestone '{m}' was taken out" for m in signed.goals if m not in now.goals]
    if moved(now, signed):
        out.append("the milestones stand in another order")
    return out


def check_own_edits(c: Change) -> Report:
    rep = Report()
    for what in not_mine(c):
        rep.err(ROADMAP_FILE, f"{what}. " + ("" if c.kind == "roadmap" else "A change of kind `roadmap` signs that (`new <id> --kind roadmap`); put it back here"))
    return rep


def uncovered(ws: Workspace) -> list[str]:
    """Edits of the roadmap that no statement covers yet, for reports."""
    now, signed = plan_now(ws), signed_plan(ws)
    out = [f"{x} ({'taken out' if row is None else 'changed' if x in signed.rows else 'new'})" for x, row in changed_rows(now, signed).items()]
    out += [f"goal of {m}" for m, g in now.goals.items() if signed.goals.get(m) != g] + [f"{m} (taken out)" for m in signed.goals if m not in now.goals]
    return [*out, *(["order of the milestones"] if moved(now, signed) else [])]


def own_edits(c: Change) -> list[str]:
    """What this change has signed in the roadmap and is no longer as signed. Edits of anything else are listed by `audit`."""
    now, signed, mine = plan_now(c.ws), signed_plan(c.ws), [s.roadmap for s in statements(c.ws) if s.change == c.id and s.roadmap]
    theirs = drafts(c)
    rows = {x for part in mine for x in part.rows} - theirs
    goals = {m for part in mine for m in part.goals}
    return [*(x for x in changed_rows(now, signed) if x in rows), *sorted(m for m in goals if now.goals.get(m) != signed.goals.get(m)),
            *(["the order of the milestones"] if c.kind == "roadmap" and moved(now, signed) else [])]


def row_text(row: Row) -> str:
    """The row as reviewers compare it: one line for each column."""
    return "\n".join([f"Milestone: {row.milestone}", f"What it gives: {row.gives}", f"Priority: {row.priority}",
                      f"Needs: {', '.join(row.needs) or 'none'}", f"Because: {row.because}", f"Risk: {row.risk}", f"Sprints: {row.sprints}"])


def show_rows(part: RoadmapPart, signed: Plan) -> list[str]:
    """What a person sees of a roadmap edit: each row with the old and new figure, and the total."""
    out = []
    for name in sorted(part.rows, key=lambda x: part.order.index(x) if x in part.order else len(part.order)):
        row, old = part.rows[name], signed.rows.get(name)
        if not row:
            out.append(f"roadmap: {name} is taken out" + (f" (it had {old.sprints} sprint(s))" if old else ""))
            continue
        said = f"roadmap: {name} [{row.milestone}] {row.gives}; {row.priority}, needs {', '.join(row.needs) or 'nothing'}, risk {row.risk}, "
        out.append(said + (f"sprints {old.sprints} -> {row.sprints}" if old and old.sprints != row.sprints else f"{row.sprints} sprint(s)"))
        if old:
            out += [f"  before: {a}" for a, b in zip(row_text(old).splitlines(), row_text(row).splitlines(), strict=True) if a != b]
    out += [f"milestone {m}: " + (g if g is not None else "taken out") for m, g in part.goals.items()]
    out.append("roadmap in order: " + ", ".join(part.order))
    out.append(f"roadmap in total: {part.total} sprint(s)" + (f", before: {part.before}" if part.before != part.total else ""))
    return out


def dependents(ws: Workspace, feature: str) -> list[str]:
    """Features whose row needs this one, now or as it was signed."""
    rows, signed = plan_now(ws).rows, signed_plan(ws).rows
    return sorted(x for x in rows.keys() | signed.keys() if feature in {*(rows[x].needs if x in rows else ()), *(signed[x].needs if x in signed else ())})

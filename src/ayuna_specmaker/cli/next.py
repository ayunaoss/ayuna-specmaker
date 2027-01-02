"""Commands: next, which says what to do now and hands over what it takes, and guide."""

from __future__ import annotations

import argparse

from ..approvals.mode import mode_of
from ..git.states import NoComparison, Repo
from ..guides import guide, listing
from ..linked.copy import read_copy
from ..linked.current import check_current
from ..markdown import sections
from ..model.archived import archived_changes
from ..model.completions import completions
from ..model.record import named_items
from ..model.roadmap import living_roadmap, roadmap_progress
from ..model.workspace import Change, Workspace, project_rules
from ..needs import free_features
from ..ready import standings, why_waiting
from ..rework import signed_works
from ..steps import next_step, step
from ..system.repositories import not_shared
from ..targets import waiting
from ..util import die, find_section
from ..work import mark_done, packet
from .status import change_info, warnings


def cmd_next(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    if not a.id:
        if a.done:
            die("--done goes with a change: `next <id> --done T1.1`")
        print(overview(ws))
        return 0
    c = ws.change(a.id)
    if a.done:
        print("\n".join(mark_done(c, a.done)))
        c = ws.change(a.id)
        print(f"\n{'\n\n'.join(x for x in (f'Next: {next_step(c)}', packet(c)) if x)}")
        return 0
    s = step(c)
    parts = [state(c), f"Next: {next_step(c)}", phase_rules(c), packet(c) if s.guides[:1] == ("sprint",) else ""]
    if not a.brief:
        parts += [f"---- guide: {name} ----\n\n{guide(name).strip()}" for name in s.guides]
    print("\n\n".join(x for x in parts if x))
    return 0


def overview(ws: Workspace) -> str:
    """The active changes, and what is free to start."""
    if ws.linked and (why := read_copy(ws)[1]):
        return why
    out = [f"{x}  [{(c := ws.change(x)).phase}, {c.track}] {c.state['title']}\n  next: {next_step(c)}" for x in ws.change_ids()]
    out = [*out, "`next <id>` prints the state, the rules and the guide for one of them."] if out else ["no active changes. Start one with `new <id>`."]
    out += filter(None, [not_shared(ws)])
    if ws.linked:
        return "\n".join([*out, *_to_build(ws)])
    out += [f"component {name}: signed r{x.state.signed}, built {f"r{x.state.built}" if x.state.built else "not yet"}, not complete: {'; '.join(x.open)}" for name, x in standings(ws).items() if x.open]
    if living_roadmap(ws)[0]:
        try:
            free = free_features(ws, Repo(ws))
        except NoComparison as e:
            return "\n".join([*out, f"Git can't tell what is free to start: {e}"])
        out.append("free to start, in this order:\n" + "\n".join(f"  {x}" for x in free) if free else "free to start: nothing on the roadmap")
    return "\n".join(out)


def _to_build(ws: Workspace) -> list[str]:
    """In a project that builds the design of another one: what is left here, what the design project doesn't know yet, and whether the design moved on."""
    left = [f"to build here: {t.component} r{t.revision} in {t.where}" for t in waiting(ws, signed_works(ws))]
    known = {r.said.uid for r in completions(ws)}
    done = [cid for cid, _, s in archived_changes(ws) if s.get("kind") == "build" and not s.get("dropped") and s.get("change_uid") not in known]
    return [*(left or ["nothing in the copy of the design waits to be built here"]), *check_current(ws).errors,
            *([f"built, and not known to be reported: {', '.join(done)}. Once it is on main, in the project '{ws.design_project}': `specmaker complete --from <a checkout of this project>`"]
              if done else [])]


def state(c: Change) -> str:
    """Where the change stands, and what blocks it or waits for a person."""
    info = change_info(c, roadmap_progress(c.ws, living_roadmap(c.ws)[0]))
    out = [f"# {c.id} - {c.state['title']}",
           f"phase {c.phase.upper()}, track {c.track}" + ("" if c.kind == "code" else f", kind {c.kind}") + f", decisions: {mode_of(c)}"]
    if info["lock_drift"]:
        out.append("THE DESIGN CHANGED after it was approved: " + ", ".join(info["lock_drift"]))
    out += [f"STOPPED: {x['target']} ({x['reason']}); the user decides how to go on" for x in info["stopped"]]
    out += [f"waiting: {x['target']} for {x['for']}" for x in info["waiting"]]
    if c.phase in ("sprint", "retro"):
        out += [f"waits: {x}" for x in why_waiting(c)]
    if info["waiting_for_a_person"]:
        out.append("waiting for a person: the question in pending.json")
    out += [f"parked request {k}{' (blocker)' if r['blocker'] else ''}: {r['title']}" for k, r in info["requests"].items() if r["status"] == "parked"]
    return "\n".join([*out, *filter(None, [not_shared(c.ws)]), *(x.strip() for x in warnings(info))])


def phase_rules(c: Change) -> str:
    """The lines of project.md for this phase."""
    f = c.ws.root / "project.md"
    body = find_section(sections(project_rules(c.ws), 2), "rules by phase") if f.is_file() else None
    items = named_items(body or "", c.phase)
    return f"Rules of this project for {c.phase} (project.md):\n" + "\n".join(f"- {x}" for x in items) if items else ""


def cmd_guide(a: argparse.Namespace) -> int:
    print(guide(a.topic).rstrip() if a.topic else listing())
    return 0

"""Commands: next, which says what to do now and hands over what it takes, and guide."""

from __future__ import annotations

import argparse

from ..approvals.mode import mode_of
from ..git.states import NoComparison, Repo
from ..guides import guide, listing
from ..markdown import sections
from ..model.record import named_items
from ..model.roadmap import living_roadmap, roadmap_progress
from ..model.workspace import Change, Workspace, project_rules
from ..needs import free_features
from ..steps import next_step, step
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
    out = [f"{x}  [{(c := ws.change(x)).phase}, {c.track}] {c.state['title']}\n  next: {next_step(c)}" for x in ws.change_ids()]
    out = [*out, "`next <id>` prints the state, the rules and the guide for one of them."] if out else ["no active changes. Start one with `new <id>`."]
    if living_roadmap(ws)[0]:
        try:
            free = free_features(ws, Repo(ws))
        except NoComparison as e:
            return "\n".join([*out, f"Git can't tell what is free to start: {e}"])
        out.append("free to start, in this order:\n" + "\n".join(f"  {x}" for x in free) if free else "free to start: nothing on the roadmap")
    return "\n".join(out)


def state(c: Change) -> str:
    """Where the change stands, and what blocks it or waits for a person."""
    info = change_info(c, roadmap_progress(c.ws, living_roadmap(c.ws)[0]))
    out = [f"# {c.id} - {c.state['title']}",
           f"phase {c.phase.upper()}, track {c.track}" + ("" if c.kind == "code" else f", kind {c.kind}") + f", decisions: {mode_of(c)}"]
    if info["lock_drift"]:
        out.append("THE DESIGN CHANGED after it was approved: " + ", ".join(info["lock_drift"]))
    out += [f"STOPPED: {x['target']} ({x['reason']}); the user decides how to go on" for x in info["stopped"]]
    out += [f"waiting: {x['target']} for {x['for']}" for x in info["waiting"]]
    if info["waiting_for_a_person"]:
        out.append("waiting for a person: the question in pending.json")
    out += [f"parked request {k}{' (blocker)' if r['blocker'] else ''}: {r['title']}" for k, r in info["requests"].items() if r["status"] == "parked"]
    return "\n".join([*out, *(x.strip() for x in warnings(info))])


def phase_rules(c: Change) -> str:
    """The lines of project.md for this phase."""
    f = c.ws.root / "project.md"
    body = find_section(sections(project_rules(c.ws), 2), "rules by phase") if f.is_file() else None
    items = named_items(body or "", c.phase)
    return f"Rules of this project for {c.phase} (project.md):\n" + "\n".join(f"- {x}" for x in items) if items else ""


def cmd_guide(a: argparse.Namespace) -> int:
    print(guide(a.topic).rstrip() if a.topic else listing())
    return 0

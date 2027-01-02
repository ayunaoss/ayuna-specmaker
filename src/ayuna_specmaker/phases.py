"""The gates between phases."""

from __future__ import annotations

from .approvals.statement import not_committed
from .approvals.verify import check_approvals
from .checks.accreditation import check_challenger
from .checks.backlog import check_backlog
from .checks.lite import check_lite_early
from .checks.record import check_record
from .checks.reviews import check_reviews
from .documents import check_boundary_paths
from .model.backlog import parse_backlog
from .model.state import CODE, DESIGNS, NO_PLAN
from .model.versions import stage_of
from .model.workspace import Change
from .needs import check_row, unapproved
from .ready import check_agrees
from .requests import check_signed_plan
from .rework import signed_works
from .specs import check_removals
from .spikes import check_answer
from .system.check import check_system
from .targets import check_targets
from .unknowns import check_unknowns
from .util import PHASES, Report, read

OPEN = ("parked", "amend", "applying")      # requests that still wait for something


def design_report(change: Change) -> Report:
    """The whole design, as it must be before it is approved."""
    rep = check_record(change, strict=True)
    if change.kind == "build":
        rep.extend(check_targets(change, signed_works(change.ws)))
    else:
        rep.extend(check_unknowns(change, strict=True))
    rep.extend(check_row(change))
    if change.kind in (*CODE, *NO_PLAN):
        rep.extend(check_boundary_paths(change))
        rep.extend(check_system(change))
        rep.extend(check_agrees(change))
    if change.phase in ("propose", "accredit"):       # later `check_lite` says it, with what the plan shows
        rep.extend(check_lite_early(change))
    return rep


def review_report(change: Change) -> Report:
    """What must be right before reviewers spend their time on it."""
    stage = stage_of(change)
    if stage == "answer":
        rep = check_answer(change)
        rep.extend(check_row(change))
        return rep
    if stage == "design" or change.kind == "roadmap":
        rep = design_report(change)
        if change.phase == "scrum" and not change.state["approval"]:
            rep.extend(check_lite_early(change))
        return rep
    rep = check_record(change)
    if change.kind not in DESIGNS:
        rep.err("review", f"a {change.kind} change is reviewed as a whole, after `phase {change.id} propose`")
    rep.extend(check_unknowns(change, strict=False))
    return rep


def gate(change: Change, target: str) -> Report:
    """May the change enter this phase?"""
    rep, cur, docs = Report(), change.phase, change.kind in NO_PLAN
    order = PHASES.index
    if target == "archived":
        rep.err("phase", "use `archive` to archive a change")
        return rep
    if order(target) <= order(cur):
        rep.err("phase", f"'{target}' is not ahead of '{cur}'; use `amend` to reopen the design")
        return rep
    if change.kind == "roadmap":
        rep.err("phase", f"a roadmap change stays in ideate: `ask {change.id} design`, then `archive {change.id}`")
        return rep
    after = "retro" if docs and cur == "accredit" else PHASES[order(cur) + 1]
    if target != after:
        rep.err("phase", f"phases advance one at a time ({cur} -> {after})")
        return rep
    if waiting := not_committed(change):
        rep.err("approvals", f"commit the last decision first ({', '.join(waiting)})")
    if target == "propose":
        rep.extend(check_record(change))
        rep.extend(check_unknowns(change, strict=False))
        if change.kind in DESIGNS:
            rep.extend(check_challenger(change))
    elif target == "accredit":
        rep.extend(design_report(change))
    elif target == "scrum":     # a weaker item may still be open here: it is accepted when the design is approved
        rep.extend(design_report(change))
        rep.extend(check_reviews(change, at_ask=False))
    elif target == "sprint":
        rep.extend(check_backlog(change)[0])
        rep.extend(unapproved(change))
        rep.extend(check_approvals(change))
    elif target == "retro":
        rep.extend(unapproved(change))
        rep.extend(check_approvals(change))
        rep.extend(_all_done(change))
    return rep


def _all_done(change: Change) -> Report:
    rep = Report()
    for cid, r in sorted(change.state["requests"].items()):
        if r["status"] in OPEN:
            rep.err("requests", f"{cid} is still '{r['status']}'; decide or apply it before retro")
    if change.kind in NO_PLAN:
        return rep
    brep, b = check_backlog(change)
    rep.errors += brep.errors      # a missing or broken backlog cannot show that the planned work is done
    sprints = change.state["sprints"]
    if b is None or not b.plan:
        rep.err("backlog.md", "no readable sprint plan, so there is nothing to show every sprint was signed")
    for n in sorted(b.plan) if b else []:
        if (s := sprints.get(str(n), {"status": "not started"}))["status"] != "signed-off":
            rep.err("sprints", f"sprint {n} is not signed (it is {s['status']})")
    rep.extend(check_signed_plan(change))
    for n, s in sorted(sprints.items()):
        if s["status"] in ("active", "interrupted", "reopened") and (b is None or int(n) not in b.plan):
            rep.err("sprints", f"sprint {n} is {s['status']} but no longer in the sprint plan")
    rep.extend(check_removals(change))
    rep.extend(check_system(change, disk=True))
    return rep


def next_sprint(change: Change) -> int | None:
    """Reopened sprints go first, and the rest in order."""
    f, sprints = change.p("backlog.md"), change.state["sprints"]
    b = parse_backlog(read(f))[0] if f.is_file() else None
    todo = [n for n in sorted(b.plan) if sprints.get(str(n), {}).get("status") != "signed-off"] if b else []
    return next((n for n in todo if sprints.get(str(n), {}).get("status") == "reopened"), todo[0] if todo else None)

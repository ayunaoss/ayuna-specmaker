"""The gates between phases, and the next step."""

from __future__ import annotations

from .approvals.statement import last_statement, not_committed
from .approvals.verify import check_approvals
from .backlog import check_backlog, parse_backlog
from .checks.accreditation import check_challenger
from .checks.impact import confirmations
from .checks.record import check_record
from .checks.reviews import check_reviews
from .documents import check_boundary_paths
from .model.versions import stage_of
from .needs import check_row, edited_after, unapproved
from .requests import check_signed_plan
from .roadmap import ROADMAP_FILE
from .specs import check_removals
from .spikes import check_answer
from .system.check import check_system
from .unknowns import check_unknowns
from .util import PHASES, Report, read
from .workspace import Change

OPEN = ("parked", "amend", "applying")      # requests that still wait for something


def design_report(change: Change) -> Report:
    """The whole design, as it must be before it is approved."""
    rep = check_record(change, strict=True)
    rep.extend(check_unknowns(change, strict=True))
    rep.extend(check_row(change))
    if change.kind in ("code", "docs"):
        rep.extend(check_boundary_paths(change))
        rep.extend(check_system(change))
    return rep


def review_report(change: Change) -> Report:
    """What must be right before reviewers spend their time on it."""
    stage = stage_of(change)
    if stage == "answer":
        rep = check_answer(change)
        rep.extend(check_row(change))
        return rep
    if stage == "design" or change.kind == "roadmap":
        return design_report(change)
    rep = check_record(change)
    if change.kind != "code":
        rep.err("review", f"a {change.kind} change is reviewed as a whole, after `phase {change.id} propose`")
    rep.extend(check_unknowns(change, strict=False))
    return rep


def gate(change: Change, target: str) -> Report:
    """May the change enter this phase?"""
    rep, cur, docs = Report(), change.phase, change.kind == "docs"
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
        if change.kind == "code":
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
    if change.kind == "docs":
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


def next_step(change: Change) -> str:
    """One line; <id> stands for the change."""
    if change.p("pending.json").is_file():
        return "A person runs `sign <id>`: a question waits for their decision."
    if not_committed(change):
        return "Commit the last decision (approvals/) before more work."
    if why := edited_after(change):
        return f"{ROADMAP_FILE} {why}."
    ph, reqs, asked = change.phase, change.state["requests"], unapproved(change)
    if change.kind == "roadmap":
        return ("The rows are signed: `archive <id>`." if asked.ok else "Settle sections 1 to 5 and roadmap.md with the user (skill: specmaker-ideate), "
                "have the challenger review them (`check <id> design --prepare-review`), then `ask <id> design`.")
    if ph in ("ideate", "propose") and not confirmations(change):
        return "Settle the impact (section 2) with the user first: `impact <id>`, then `impact <id> --confirm \"<their words>\"`."
    if ph == "ideate":
        return "Settle sections 1 to 5 of the record with the user (skill: specmaker-ideate)" + (
            ", have the challenger review them (`check <id> design --prepare-review`)" if change.kind == "code" else "") + ", then `phase <id> propose`."
    if ph == "propose":
        if change.kind == "spike":
            return "Complete the record up to Experiment (skill: specmaker-propose), then `phase <id> accredit`."
        return "Complete the record, sections 6 to 8 last (skill: specmaker-propose), then `phase <id> accredit`."
    if ph == "accredit":
        if change.kind == "docs":
            return ("Run the reviews (skill: specmaker-accredit), then `ask <id> design`." if not asked.ok else "`phase <id> retro`.")
        return "Run the reviews: `check <id> design --prepare-review` (skill: specmaker-accredit), then `phase <id> scrum`."
    if ph == "scrum":
        if asked.ok:
            return "The design and the plan are approved: `phase <id> sprint` (skill: specmaker-sprint)."
        if change.kind == "spike":
            return "The plan is written. Ask the user, and `phase <id> sprint --agreed \"<their words>\"`."
        return "Build backlog.md with the sprint plan (skill: specmaker-scrum), then " + (
            "`ask <id> design`." if change.track == "full" else "ask the user, and `phase <id> sprint --agreed \"<their words>\"`.")
    if blockers := sorted(k for k, r in reqs.items() if r["status"] == "parked" and r["blocker"]):
        return f"Triage blocker request(s) {', '.join(blockers)} now: `impact <id>`, then `ask <id> request` (skill: specmaker)."
    if to_apply := ",".join(sorted(k for k, r in reqs.items() if r["status"] == "amend")):
        return f"Apply {to_apply}: if needed `ask <id> rewind`, then `amend <id> --cr {to_apply} --to ideate|propose`."
    if ph == "sprint":
        return _next_sprint(change, sorted(k for k, r in reqs.items() if r["status"] == "parked"), asked)
    if ph == "retro":
        if change.p("retro.md").is_file():
            return "Review `archive <id> --dry-run` with the user, then `archive <id>` (skill: specmaker-retro)."
        return "Write retro.md (skill: specmaker-retro), then `archive <id>`."
    return "Archived."


def _next_sprint(change: Change, parked: list[str], asked: Report) -> str:
    sprints = change.state["sprints"]
    if not asked.ok:
        return "The design or the plan changed after it was approved: put it back, `amend`, or `ask <id> design`."
    if active := [n for n, s in sprints.items() if s["status"] == "active"]:
        last = last_statement(change)
        if last and (last.action, last.verdict, last.wrong) == ("sprint", "rejected", "design"):
            return f"Sprint {active[0]} was rejected because the design is wrong: `amend <id> --reason \"{last.reason}\"`, then correct it."
        return f"Continue sprint {active[0]} (skill: specmaker-sprint); finish with `ask <id> sprint {active[0]}`."
    if parked:
        return f"Sprint boundary: decide the parked requests {', '.join(parked)} together (`cr list`, `ask <id> request`) before the next sprint."
    if n := next_sprint(change):
        st = sprints.get(str(n), {}).get("status")
        return f"Start sprint {n}{f' (it was {st})' if st else ''}: `sprint-start <id> {n}` (skill: specmaker-sprint)."
    return "All sprints are signed: `phase <id> retro`."


def next_sprint(change: Change) -> int | None:
    """Reopened sprints go first, and the rest in order."""
    f, sprints = change.p("backlog.md"), change.state["sprints"]
    b = parse_backlog(read(f))[0] if f.is_file() else None
    todo = [n for n in sorted(b.plan) if sprints.get(str(n), {}).get("status") != "signed-off"] if b else []
    return next((n for n in todo if sprints.get(str(n), {}).get("status") == "reopened"), todo[0] if todo else None)

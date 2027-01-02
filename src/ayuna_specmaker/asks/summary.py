"""What the person sees of a design before they sign it (design 6.1)."""

from __future__ import annotations

from ..checks.accreditation import nits, open_majors
from ..checks.answers import answer_lines
from ..checks.backlog import check_backlog, footprint
from ..checks.changes import SAME_RE
from ..checks.findings import judged, stance
from ..checks.fixes import fix_lines
from ..checks.reviews import preset_of
from ..model.building import load_record
from ..model.design_files import BUILDS
from ..model.ledger import conditions, entries
from ..model.record import LINES, decisions, named_line
from ..model.reports import reports_of
from ..model.rounds import restarts, used
from ..model.state import Row
from ..model.versions import of_this_count, versions
from ..model.workspace import Change
from ..rows import own_row, roadmap_part, show_rows, signed_plan
from ..unknowns import design_unknowns
from .shown import argued_lines, rework_lines


def show_design(c: Change, design: dict, accepted: dict[str, str]) -> list[str]:
    """What the person sees. Of a design that was approved before, only what is new."""
    changed, record = design["changed"], load_record(c)
    out = [f"new or changed: {', '.join(changed)}" + (" (wording only)" if design["wording_only"] else "")]
    if "design" in changed:
        out += [f"design file: {name}" for name in design["lock"]]
        out += [f"changes in {page}: {b.change} {b.key}" for page, b in record.changes]
        out += [f"decision {d.id}: {d.title} (decided by {d.fields.get('decided by', '') or 'nobody named'})" for d in decisions(record)]
        if c.state["skip_specs"]:
            why = SAME_RE.search(record.seen(5))
            out.append("NO REQUIREMENTS: this change says that nobody will see a different behaviour" + (f", because {why[1]}" if why else ""))
        out += [f"{label}: {said}" for label in LINES if (said := named_line(record.seen(6), label))]
        found = versions(c)
        reviewers = len(list(c.p("reviews").glob(f"accredit-r{found[-1].round}-*.md"))) if found else 0
        count = of_this_count(c, found)
        out.append(f"reviews: {len(found)} round(s), {used(count)} since {'the design was sent back' if restarts(c) else 'the last amendment' if c.state['amendments'] else 'the design was written'}, "
                   f"preset {preset_of(c)}, {reviewers} report(s) in the last one")
        out += [f"one more round of review, as you decided: {lid} {text}" for lid, kind, _, text in entries(c) if kind == "round"]
        out += [f"the design was sent back to {ref}: {lid} {text}" for lid, kind, ref, text in entries(c) if kind == "restart"]
        out += fix_lines(c)
        out += [f"accepted as weaker: {name} - {why}" for name, why in accepted.items()]
        out += argued_lines(c, record)
        said = {lid: (kind, text) for lid, kind, _, text in entries(c)}
        out += [f"Blocker carried into the plan: {lid} {said[lid][1]}" for lid in conditions(c)]
        out += [f"{j.finding.severity.capitalize()} {j.ref} '{j.finding.title}', settled as {how[1]}: {how[0]} {said[how[0]][1]}" for v in count for lens in reports_of(c, v.round)
                for j in judged(c, v, lens) if (how := stance(c, j)) and how[1] in ("contested", "escalated", "declined")]
        out += answer_lines(c, count)
        out += [f"open Major: {row}" for row in open_majors(c)] if found else []
        out += [f"remark that blocks nothing (Nit): {x}" for x in nits(c)]
        out += [f"assumption {u.id}: {u.question} - {u.answer}" for u in design_unknowns(c) if u.cls == "assume"]
        out += [f"early code, built before this approval: {f}{'' if x else ' (deleted)'}" for f, x in design["early"].items()]
    if c.kind in BUILDS and ("plan" in changed or "design" in changed):
        b = check_backlog(c)[1]
        for n, ids in sorted(b.plan.items()) if b else []:
            for s in (b.stories[x] for x in ids if x in b.stories):
                files, contracts = footprint(c, s)
                out.append(f"sprint {n}: {s.id} ({s.size}, {files} file(s)" + (f", {contracts} contract(s)" if contracts else "")
                           + f") {s.title}")
    if (part := roadmap_part(c)):
        out += show_rows(part, signed_plan(c.ws))
    elif "roadmap" in changed and (a := c.state["approval"]):       # signed by another change since: this design takes it over
        was = {c.feature: Row.model_validate(a["row"])} if a["row"] else {}
        if part := roadmap_part(c, {c.feature: own_row(c)}):
            out += show_rows(part, signed_plan(c.ws)._replace(rows=was))
    if c.kind in BUILDS:
        out.append(f"appetite: at most {c.state['appetite']} sprint(s)")
    out += [f"request that still waits for your decision: {k} {r['title']}" for k, r in sorted(c.state["requests"].items()) if r["status"] == "parked"]
    out += rework_lines(c, design, "design" in changed)
    return out + (gate_changes(c, design["gates"]) if last_gates(c) is not None else [f"quality gate: {g}" for g in design["gates"]])


def gate_changes(c: Change, gates: list[str]) -> list[str]:
    before = last_gates(c) or []
    return [*(f"quality gate removed or replaced: {g}" for g in before if g not in gates), *(f"quality gate now: {g}" for g in gates if g not in before)]


def last_gates(c: Change) -> list[str] | None:
    from ..approvals.statement import approved
    said = [s.design.gates for _, s in approved(c) if s.design]
    return said[-1] if said else None

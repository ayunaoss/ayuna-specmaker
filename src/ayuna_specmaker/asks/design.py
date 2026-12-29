"""`ask <id> design`: the design, the plan and the appetite in one decision (design 5, 6.1)."""

from __future__ import annotations

from ..approvals.statement import Statement, point_of, signed_code, start_of
from ..checks.accreditation import check_challenger, open_majors, write_accreditation
from ..checks.backlog import check_backlog, footprint
from ..checks.impact import confirmed
from ..checks.lite import check_lite
from ..checks.reviews import check_reviews, dropped_weaker, preset_of
from ..evidence.code import kept, not_others
from ..evidence.gates import gate_lines
from ..git.compare import Code, Start, early_code, first_start
from ..git.states import Repo
from ..markdown import strip_comments
from ..model.design_files import BUILDS, design_digests, lock_drift, plan_digest
from ..model.ledger import conditions, entries
from ..model.master import base_hashes
from ..model.record import LINES, load_record, named_line
from ..model.state import Code as KeptCode
from ..model.state import Row
from ..model.versions import settled_version, versions
from ..model.workspace import Change
from ..needs import check_needs, check_row, row_changed
from ..phases import design_report
from ..requests import check_signed_plan, delta_req_hashes, reopen_sprints
from ..rows import check_own_edits, own_row, roadmap_part, show_rows, signed_plan
from ..spikes import check_needed_results
from ..unknowns import design_unknowns
from ..util import Report, read
from .common import Ask, Prepared, one_at_a_time
from .shown import argued_lines


def carried_files(c: Change) -> set[str]:
    """What interrupted sprints have built: it is theirs, not early code."""
    return {f for s in c.state["sprints"].values() if s["status"] in ("interrupted", "reopened", "active") for f in s["carried"]}


def design_start(c: Change, repo: Repo) -> Start:
    if c.state["point"]:
        return start_of(c.state["point"])._replace(sprint_on_main=None)
    began = c.state["start"]
    return Start(began["commit"], {}, True) if began and began["on_main"] and repo.on_main() else first_start(repo)


def code_before_design(c: Change, repo: Repo) -> Code:
    """The code that is there although no design allowed it. On main nobody else's signed work counts."""
    now, start = repo.files("HEAD"), design_start(c, repo)
    return {f: now.get(f) for f in not_others(c, repo, start, set(early_code(repo, start, signed_code(c))) - carried_files(c), now)}


def what_changed(c: Change) -> list[str]:
    a = c.state["approval"]
    if not a:
        builds = ["plan", "appetite"] if c.kind in BUILDS else [] if c.kind == "roadmap" else ["appetite"]
        return ["design", *builds, *(["roadmap"] if roadmap_part(c) else [])]
    return [name for name, new in (("design", bool(lock_drift(c))), ("plan", plan_digest(c) != a["plan"]),
                                   ("appetite", c.state["appetite"] != a["appetite"]), ("roadmap", row_changed(c))) if new]


def design_part(c: Change, early: KeptCode, changed: list[str], wording_only: bool = False) -> dict:
    """What a signature or an agreement covers, as it is now."""
    b = check_backlog(c)[1] if c.kind in BUILDS else None
    found, row = versions(c), own_row(c)
    settled = settled_version(c, found[:-1]) if found else None
    since = [v.fingerprint for v in found if not settled or v.round > settled.round or v is found[-1]]
    return {"amendments": len(c.state["amendments"]), "reviewed": since, "lock": design_digests(c), "base": base_hashes(c),
            "requirements": delta_req_hashes(c), "plan": plan_digest(c),
            "sprints": {str(n): ids for n, ids in sorted(b.plan.items())} if b else {},
            "sizes": {k: s.size for k, s in b.stories.items()} if b else {},
            "gates": gate_lines(c), "impact": confirmed(c, load_record(c)), "row": row.model_dump() if row else None, "early": early, "changed": changed, "wording_only": wording_only}


def design_evidence(c: Change) -> list[str]:
    """The reviews: every report, and the instructions, versions and lists that the reviewers were given."""
    found = c.p("reviews")
    return sorted(c.rel(f) for pattern in ("accredit-r*.md", "ideate-r*.md", "design-r*", "instructions/design-r*", "instructions/ideate-r*") for f in found.glob(pattern) if f.is_file())


def check_design(c: Change, accepted: dict[str, str], wording_only: bool) -> Report:
    """Everything that must hold before a design is approved or agreed."""
    rep = design_report(c)
    rep.extend(check_challenger(c, tuple(accepted)) if c.kind == "roadmap" else check_reviews(c, wording_only, tuple(accepted)))
    rep.extend(check_own_edits(c))
    rep.extend(check_needed_results(c))
    carried = conditions(c)
    text = strip_comments(read(c.p("backlog.md"))) if c.kind in BUILDS and c.p("backlog.md").is_file() else ""
    if missing := [lid for lid in carried if lid not in text]:
        rep.err("backlog.md", f"no story names {', '.join(missing)}: a Blocker that is carried into the plan needs a story "
                f"with that ledger entry" if c.kind == "code" else
                f"{', '.join(missing)} carries a Blocker into a plan, and a {c.kind} change has none: fix it")
    return rep


def show_design(c: Change, design: dict, accepted: dict[str, str]) -> list[str]:
    """What the person sees. Of a design that was approved before, only what is new."""
    changed, record = design["changed"], load_record(c)
    out = [f"new or changed: {', '.join(changed)}" + (" (wording only)" if design["wording_only"] else "")]
    if "design" in changed:
        out += [f"design file: {name}" for name in design["lock"]]
        out += [f"changes in {page}: {b.change} {b.key}" for page, b in record.changes]
        out += [f"{label}: {said}" for label in LINES if (said := named_line(record.seen(6), label))]
        found = versions(c)
        reviewers = len(list(c.p("reviews").glob(f"accredit-r{found[-1].round}-*.md"))) if found else 0
        out.append(f"reviews: {len(found)} round(s), preset {preset_of(c)}, {reviewers} report(s) in the last one")
        out += [f"accepted as weaker: {name} - {why}" for name, why in accepted.items()]
        out += argued_lines(c, record)
        said = {lid: (kind, text) for lid, kind, _, text in entries(c)}
        out += [f"Blocker carried into the plan: {lid} {said[lid][1]}" for lid in conditions(c)]
        out += [f"finding settled as {kind}: {lid} {text}" for lid, (kind, text) in said.items()
                if kind in ("contested", "escalated", "declined")]
        out += [f"open Major: {row}" for row in open_majors(c)] if found else []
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
    return out + (gate_changes(c, design["gates"]) if last_gates(c) is not None else [f"quality gate: {g}" for g in design["gates"]])


def gate_changes(c: Change, gates: list[str]) -> list[str]:
    before = last_gates(c) or []
    return [*(f"quality gate removed or replaced: {g}" for g in before if g not in gates), *(f"quality gate now: {g}" for g in gates if g not in before)]


def last_gates(c: Change) -> list[str] | None:
    from ..approvals.statement import approved
    said = [s.design.gates for _, s in approved(c) if s.design]
    return said[-1] if said else None


def prepare_design(c: Change, ask: Ask, repo: Repo) -> Prepared:
    a, rep = c.state["approval"], Report()
    accepted, changed = ask.names("weaker"), what_changed(c)
    where = ("ideate",) if c.kind == "roadmap" else ("accredit",) if c.kind == "docs" else ("scrum", "sprint") if c.track == "full" or not a else ("sprint",)
    if c.track == "lite" and not a and c.kind in BUILDS:
        rep.err("phase", f"a lite design is agreed in chat: `phase {c.id} sprint --agreed \"<the user's words>\"`; one signature follows after the sprint")
    elif c.phase not in where and not (a and c.phase == "retro" and ask.wording_only):
        rep.err("phase", f"the change is in phase '{c.phase}'; its design is approved in {' or '.join(where)}")
    if not changed:
        rep.err("design", "nothing changed since it was approved" if a else "there is nothing to approve")
    if a and "design" in changed and not ask.wording_only:
        rep.err("design", f"changed after it was {a['status']}: `amend` first, or --wording-only for a pure wording fix")
    if ask.wording_only and (not a or "design" not in changed):
        rep.err("wording-only", "is for an approved design whose text was edited")
    if c.kind == "roadmap" and not roadmap_part(c):
        rep.err("roadmap.md", "nothing in it is new or changed, so there is nothing to approve")
    rep.extend(one_at_a_time(c, repo))
    if "roadmap" in changed and "design" not in changed:
        rep.extend(check_row(c))
        rep.extend(check_own_edits(c))
    if "design" in changed or (a and (a["row"] or {}).get("needs", []) != (row.needs if (row := own_row(c)) else [])):
        rep.extend(check_needs(c, repo))
    if "design" in changed:
        rep.extend(check_design(c, accepted, ask.wording_only))
        if ask.wording_only and (ids := [f"{x} ({how})" for x, how in versions(c)[-1].changed.items() if how != "changed"] if versions(c) else []):
            rep.err("wording-only", f"these are no wording fixes: {', '.join(ids)}; `amend`")
    if c.kind in BUILDS:
        rep.extend(check_backlog(c)[0])
        rep.extend(check_lite(c))
        rep.extend(check_signed_plan(c))
    renew = "design" in changed and not ask.wording_only
    early = kept(repo, code_before_design(c, repo)) if renew else a["early"] if a else {}
    part = design_part(c, early, changed, ask.wording_only)
    files = design_evidence(c)
    if rep.ok and "design" in changed and c.kind != "roadmap":
        files.append(write_accreditation(c))
    dropped = dropped_weaker(c) if "design" in changed else {}
    return Prepared(
        what="the " + {"code": "design and plan", "spike": "design and plan", "docs": "design", "roadmap": "roadmap"}[c.kind] + f" of {c.id}", report=rep,
        show=show_design(c, part, {**dropped, **accepted}), accepted=dropped,
        parts={"design": part, "roadmap": roadmap_part(c), "start": c.state["point"] or point_of(first_start(repo))},
        files=sorted({*files, *design_evidence(c)}), wrong=("design", "plan") if c.kind in BUILDS else ("design",),
        carry_out=lambda s, name: approve_design(c, s, name), rejected=lambda s, _name: reject_design(c, s))


def put_in_force(c: Change, design: dict, status: str, by: str, at: str, source: str) -> None:
    c.state["approval"] = {"status": status, "by": by, "at": at, "source": source, "appetite": c.state["appetite"],
                           **{k: design[k] for k in ("lock", "base", "requirements", "plan", "row", "early")}}
    for r in c.state["requests"].values():
        if r["status"] == "applying":
            r["status"] = "applied"


def approve_design(c: Change, s: Statement, name: str) -> list[str]:
    assert s.design and s.start
    part, was = s.design.model_dump(), c.state["approval"]
    put_in_force(c, part, "approved", s.name, s.at, name)
    c.state["point"] = s.start.model_dump()
    c.state["first_commit"] = c.state["first_commit"] or s.start.commit
    again = [] if s.design.wording_only or (was and "design" not in s.design.changed) else \
        reopen_sprints(c, s.design.requirements, c.track == "lite")
    if again and c.phase == "retro":
        c.state["phase"] = "sprint"
    if c.kind == "roadmap":
        return ["the rows are signed; next: `archive " + c.id + "`, and then `new <feature>` starts each one"]
    after = "retro" if c.kind == "docs" else "sprint"
    return [f"{len(part['lock'])} design file(s) are locked; a later edit needs `amend`", *again,
            *([] if c.phase in (after, "retro") else [f"next: `phase {c.id} {after}`"])]


def reject_design(c: Change, s: Statement) -> list[str]:
    if c.state["approval"]:
        return ["what was approved before stays in force: put the change back, or change it and ask again"]
    if c.kind == "roadmap":
        return ["the change stays in ideate: correct it, have it reviewed, and ask again"]
    c.state["phase"] = "scrum" if s.wrong == "plan" else "propose"
    return [f"the {'plan' if s.wrong == 'plan' else 'design'} goes back to {c.phase}"]

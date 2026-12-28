"""`ask <id> design`: the design, the plan and the appetite in one decision (design 5, 6.1)."""

from __future__ import annotations

from ..approvals.statement import Statement, point_of, signed_code, start_of
from ..backlog import check_backlog, footprint
from ..checks.lite import check_lite
from ..checks.reviews import check_reviews, open_majors, preset_of, write_accreditation
from ..evidence.code import kept, not_others
from ..gates import gate_lines
from ..git.compare import Code, Start, early_code, first_start
from ..git.states import Repo
from ..markdown import strip_comments
from ..model.design_files import design_digests, lock_drift, plan_digest
from ..model.ledger import conditions, entries
from ..model.master import base_hashes
from ..model.record import load_record
from ..model.state import Code as KeptCode
from ..model.versions import settled_version, versions
from ..phases import design_report
from ..requests import check_signed_plan, delta_req_hashes, reopen_sprints
from ..unknowns import design_unknowns
from ..util import Report, read
from ..workspace import Change
from .common import Ask, Prepared, one_at_a_time


def carried_files(c: Change) -> set[str]:
    """What interrupted sprints have built: it is theirs, not early code."""
    return {f for s in c.state["sprints"].values() if s["status"] in ("interrupted", "reopened", "active") for f in s["carried"]}


def code_before_design(c: Change, repo: Repo) -> Code:
    """The code that is there although no design allowed it. On main nobody else's signed work counts."""
    now = repo.files("HEAD")
    if c.state["point"]:
        start = start_of(c.state["point"])._replace(sprint_on_main=None)
    else:
        began = c.state["start"]
        start = Start(began["commit"], {}, True) if began and began["on_main"] and repo.on_main() else first_start(repo)
    return {f: now.get(f) for f in not_others(c, repo, start, set(early_code(repo, start, signed_code(c))) - carried_files(c), now)}


def what_changed(c: Change) -> list[str]:
    a = c.state["approval"]
    if not a:
        return ["design", *(["plan"] if c.kind == "code" else []), "appetite"]
    return [name for name, new in (("design", bool(lock_drift(c))), ("plan", plan_digest(c) != a["plan"]),
                                   ("appetite", c.state["appetite"] != a["appetite"])) if new]


def design_part(c: Change, early: KeptCode, changed: list[str], wording_only: bool = False) -> dict:
    """What a signature or an agreement covers, as it is now."""
    b = check_backlog(c)[1] if c.kind == "code" else None
    found = versions(c)
    settled = settled_version(c, found[:-1]) if found else None
    since = [v.fingerprint for v in found if not settled or v.round > settled.round or v is found[-1]]
    return {"amendments": len(c.state["amendments"]), "reviewed": since, "lock": design_digests(c), "base": base_hashes(c),
            "requirements": delta_req_hashes(c), "plan": plan_digest(c),
            "sprints": {str(n): ids for n, ids in sorted(b.plan.items())} if b else {},
            "sizes": {k: s.size for k, s in b.stories.items()} if b else {},
            "gates": gate_lines(c), "early": early, "changed": changed, "wording_only": wording_only}


def design_evidence(c: Change) -> list[str]:
    """The reviews: every report, and the versions and lists the reviewers were given."""
    found = c.p("reviews")
    return sorted(c.rel(f) for pattern in ("accredit-r*.md", "design-r*") for f in found.glob(pattern) if f.is_file())


def check_design(c: Change, accepted: dict[str, str], wording_only: bool) -> Report:
    """Everything that must hold before a design is approved or agreed."""
    rep = design_report(c)
    rep.extend(check_reviews(c, wording_only, tuple(accepted)))
    carried = conditions(c)
    text = strip_comments(read(c.p("backlog.md"))) if c.kind == "code" and c.p("backlog.md").is_file() else ""
    if missing := [lid for lid in carried if lid not in text]:
        rep.err("backlog.md", f"no story names {', '.join(missing)}: a Blocker that is carried into the plan needs a story "
                f"with that ledger entry" if c.kind == "code" else
                f"{', '.join(missing)} carries a Blocker into a plan, and a docs change has none: fix it")
    return rep


def show_design(c: Change, part: dict, accepted: dict[str, str]) -> list[str]:
    """What the person sees. Of a design that was approved before, only what is new."""
    changed, record = part["changed"], load_record(c)
    out = [f"new or changed: {', '.join(changed)}" + (" (wording only)" if part["wording_only"] else "")]
    if "design" in changed:
        out += [f"design file: {name}" for name in part["lock"]]
        out += [f"changes in {page}: {b.change} {b.key}" for page, b in record.changes]
        out += [f"{line.strip(' -*')}" for line in record.text(6).splitlines()
                if any(x in line for x in ("New dependencies or services", "Touches login"))]
        found = versions(c)
        reviewers = len(list(c.p("reviews").glob(f"accredit-r{found[-1].round}-*.md"))) if found else 0
        out.append(f"reviews: {len(found)} round(s), preset {preset_of(c)}, {reviewers} report(s) in the last one")
        out += [f"accepted as weaker: {name} - {why}" for name, why in accepted.items()]
        said = {lid: (kind, text) for lid, kind, _, text in entries(c)}
        out += [f"Blocker carried into the plan: {lid} {said[lid][1]}" for lid in conditions(c)]
        out += [f"finding settled as {kind}: {lid} {text}" for lid, (kind, text) in said.items()
                if kind in ("contested", "escalated", "declined")]
        out += [f"open Major: {row}" for row in open_majors(c)]
        out += [f"assumption {u.id}: {u.question} - {u.answer}" for u in design_unknowns(c) if u.cls == "assume"]
        out += [f"early code, built before this approval: {f}{'' if x else ' (deleted)'}" for f, x in part["early"].items()]
    if c.kind == "code" and ("plan" in changed or "design" in changed):
        b = check_backlog(c)[1]
        for n, ids in sorted(b.plan.items()) if b else []:
            for s in (b.stories[x] for x in ids if x in b.stories):
                files, contracts = footprint(c, s)
                out.append(f"sprint {n}: {s.id} ({s.size}, {files} file(s)" + (f", {contracts} contract(s)" if contracts else "")
                           + f") {s.title}")
    if c.kind == "code":
        out.append(f"appetite: at most {c.state['appetite']} sprint(s)")
    before = last_gates(c)
    if before is not None and before != part["gates"]:
        out += [f"quality gate removed or replaced: {g}" for g in before if g not in part["gates"]]
        out += [f"quality gate now: {g}" for g in part["gates"] if g not in before]
    elif before is None:
        out += [f"quality gate: {g}" for g in part["gates"]]
    return out


def last_gates(c: Change) -> list[str] | None:
    from ..approvals.statement import approved
    said = [s.design.gates for _, s in approved(c) if s.design]
    return said[-1] if said else None


def prepare_design(c: Change, ask: Ask, repo: Repo) -> Prepared:
    a, rep = c.state["approval"], Report()
    accepted, changed = ask.names("weaker"), what_changed(c)
    where = ("accredit",) if c.kind == "docs" else ("scrum", "sprint") if c.track == "full" or not a else ("sprint",)
    if c.track == "lite" and not a and c.kind == "code":
        rep.err("phase", f"a lite design is agreed in chat: `phase {c.id} sprint --agreed \"<the user's words>\"`; one signature follows after the sprint")
    elif c.phase not in where and not (a and c.phase == "retro" and ask.wording_only):
        rep.err("phase", f"the change is in phase '{c.phase}'; its design is approved in {' or '.join(where)}")
    if not changed:
        rep.err("design", "nothing changed since it was approved" if a else "there is nothing to approve")
    if a and "design" in changed and not ask.wording_only:
        rep.err("design", f"changed after it was {a['status']}: `amend` first, or --wording-only for a pure wording fix")
    if ask.wording_only and (not a or "design" not in changed):
        rep.err("wording-only", "is for an approved design whose text was edited")
    rep.extend(one_at_a_time(c, repo))
    if "design" in changed:
        rep.extend(check_design(c, accepted, ask.wording_only))
        if ask.wording_only and (ids := [f"{x} ({how})" for x, how in versions(c)[-1].changed.items() if how != "changed"] if versions(c) else []):
            rep.err("wording-only", f"these are no wording fixes: {', '.join(ids)}; `amend`")
    if c.kind == "code":
        rep.extend(check_backlog(c)[0])
        rep.extend(check_lite(c))
        rep.extend(check_signed_plan(c))
    renew = "design" in changed and not ask.wording_only
    early = kept(repo, code_before_design(c, repo)) if renew else a["early"] if a else {}
    part = design_part(c, early, changed, ask.wording_only)
    files = design_evidence(c)
    if rep.ok and "design" in changed:
        files.append(write_accreditation(c))
    return Prepared(
        what=f"the design{' and plan' if c.kind == 'code' else ''} of {c.id}", report=rep, show=show_design(c, part, accepted),
        parts={"design": part, "start": c.state["point"] or point_of(first_start(repo))},
        files=sorted({*files, *design_evidence(c)}), wrong=("design", "plan") if c.kind == "code" else ("design",),
        carry_out=lambda s, name: approve_design(c, s, name), rejected=lambda s, _name: reject_design(c, s))


def put_in_force(c: Change, design: dict, status: str, by: str, at: str, source: str) -> None:
    c.state["approval"] = {"status": status, "by": by, "at": at, "source": source, "appetite": c.state["appetite"],
                           **{k: design[k] for k in ("lock", "base", "requirements", "plan", "early")}}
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
    after = "retro" if c.kind == "docs" else "sprint"
    return [f"{len(part['lock'])} design file(s) are locked; a later edit needs `amend`", *again,
            *([] if c.phase in (after, "retro") else [f"next: `phase {c.id} {after}`"])]


def reject_design(c: Change, s: Statement) -> list[str]:
    if c.state["approval"]:
        return ["what was approved before stays in force: put the change back, or change it and ask again"]
    c.state["phase"] = "scrum" if s.wrong == "plan" else "propose"
    return [f"the {'plan' if s.wrong == 'plan' else 'design'} goes back to {c.phase}"]

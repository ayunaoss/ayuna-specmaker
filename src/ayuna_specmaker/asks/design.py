"""`ask <id> design`: the design, the plan and the appetite in one decision (design 5, 6.1)."""

from __future__ import annotations

from ..approvals.statement import Statement, point_of, signed_code, start_of
from ..checks.accreditation import check_challenger, write_accreditation
from ..checks.backlog import check_backlog
from ..checks.impact import confirmed
from ..checks.lite import check_lite
from ..checks.reviews import check_reviews, dropped_weaker
from ..evidence.code import kept, not_others
from ..evidence.gates import gate_lines
from ..files import TEXTS
from ..git.compare import Code, Start, early_code, first_start
from ..git.states import Repo
from ..markdown import strip_comments
from ..model.backlog import Backlog
from ..model.building import base_hashes, load_record
from ..model.design_files import BUILDS, design_digests, lock_drift, plan_digest
from ..model.ledger import conditions
from ..model.shown import as_text
from ..model.state import CODE, NO_PLAN
from ..model.state import Code as KeptCode
from ..model.versions import settled_version, versions
from ..model.workspace import Change, append_ledger
from ..needs import check_needs, check_row, row_changed
from ..phases import design_report
from ..ready import built_components, built_places, designs_built, out_of_order
from ..reopening import all_items, check_answers, last_design
from ..requests import check_signed_plan, delta_req_hashes, reopen_sprints
from ..rework import answers, signed_rows, signed_works
from ..rows import check_own_edits, own_row, roadmap_part
from ..spikes import check_needed_results
from ..system.delta import effective_system
from ..system.revisions import new_designs
from ..targets import check_targets, check_unbuilt, implemented
from ..util import Report, read, text_digest
from .common import Ask, Prepared, early_message, one_at_a_time
from .showing import changes_design, replaces, write_signed
from .summary import show_design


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
    was, again = last_design(c), c.state["approval"] and "design" not in changed     # then the design is the signed one, and only the plan is new
    builds, places = built_components(c, b), built_places(c, b)
    replaced = None if again or b is None and c.kind in BUILDS else replaces(c)
    return {"replaced": text_digest(as_text(replaced)) if replaced else was.design.replaced if again and was and was.design else None,
            "implements": implemented(c), "revisions": was.design.model_dump()["revisions"] if again and was and was.design else new_designs(c),
            "rework": signed_rows(c, builds, places), "builds": builds, "places": places, "items": all_items(c, b),
            "amendments": len(c.state["amendments"]), "reviewed": since, "lock": design_digests(c), "base": base_hashes(c),
            "requirements": delta_req_hashes(c), "plan": plan_digest(c),
            "sprints": {str(n): ids for n, ids in sorted(b.plan.items())} if b else {},
            "sizes": {k: s.size for k, s in b.stories.items()} if b else {},
            "gates": gate_lines(c), "impact": confirmed(c, load_record(c)), "row": row.model_dump() if row else None, "early": early, "changed": changed, "wording_only": wording_only}


def design_evidence(c: Change) -> list[str]:
    """The reviews: every report, and the instructions, versions and lists that the reviewers were given."""
    found = c.p("reviews")
    return sorted(c.rel(f) for pattern in ("accredit-r*.md", "ideate-r*.md", "design-r*", "instructions/design-r*", "instructions/ideate-r*") for f in found.glob(pattern) if f.is_file())


def check_built_here(c: Change) -> Report:
    """A change that designs and builds can't build in another repository (design 4.10)."""
    rep, m = Report(), effective_system(c)[0]
    for name in new_designs(c):
        if m and name in m.comps and (there := sorted({p.project for p in m.places(name)} - {c.ws.name})):
            rep.err("record", f"'{name}' is also built in {', '.join(there)}, and a `code` change builds only here: `set {c.id} kind design`, "
                    "and after the signature each project builds its part")
    return rep


def check_all_built(c: Change) -> Report:
    """A component whose design this change builds has a story that changes a file of it, unless its rows in section 2 show that nothing changes."""
    rep, built = Report(), built_components(c)
    rows = answers(c, load_record(c), signed_works(c.ws))[0]
    for name in sorted(designs_built(c) - {*built}):
        mine = [r for r in rows if r.component == name]
        if not mine or any(r.outcome == "rework" for r in mine):
            rep.err("backlog.md", f"no story changes a file of '{name}', and this change would mark its design as built")
    return rep


def check_design(c: Change, accepted: dict[str, str], wording_only: bool) -> Report:
    """Everything that must hold before a design is approved or agreed."""
    rep = design_report(c)
    rep.extend(check_challenger(c, tuple(accepted)) if c.kind == "roadmap" else check_reviews(c, wording_only, tuple(accepted)))
    rep.extend(check_own_edits(c))
    rep.extend(check_needed_results(c))
    if c.kind == "code":
        rep.extend(check_built_here(c))
        rep.extend(check_unbuilt(sorted({*new_designs(c), *built_components(c)}), signed_works(c.ws)))
    if c.kind == "build":
        rep.extend(check_targets(c, signed_works(c.ws)))
        places = built_places(c)
        for name, x in implemented(c).items():
            for where in (w for w in x["at"] if name in places and not places[name].get(w)):
                rep.err("backlog.md", f"no story about '{name}' changes a file in '{where}', and the build file says that it is built there")
    if c.kind in CODE:
        rep.extend(check_all_built(c))
        for why in out_of_order(c):
            rep.err("backlog.md", why)
    carried = conditions(c)
    text = strip_comments(read(c.p("backlog.md"))) if c.kind in BUILDS and c.p("backlog.md").is_file() else ""
    if missing := [lid for lid in carried if lid not in text]:
        rep.err("backlog.md", f"no story names {', '.join(missing)}: a Blocker that is carried into the plan needs a story "
                f"with that ledger entry" if c.kind in BUILDS else
                f"{', '.join(missing)} carries a Blocker into a plan, and a {c.kind} change has none: fix it")
    return rep


def blockers_decided(c: Change) -> Report:
    """Whoever asked for a change called it a blocker: what is designed now would be known to be wrong."""
    rep = Report()
    for k in (k for k, r in sorted(c.state["requests"].items()) if r["status"] == "parked" and r["blocker"]):
        rep.err("requests", f"{k} is a blocker and isn't decided: `ask {c.id} request {k} --outcome ...` first")
    return rep


def prepare_design(c: Change, ask: Ask, repo: Repo) -> Prepared:
    a, rep = c.state["approval"], Report()
    accepted, changed = ask.names("weaker"), what_changed(c)
    where = ("ideate",) if c.kind == "roadmap" else ("accredit",) if c.kind in NO_PLAN else ("scrum", "sprint") if c.track == "full" or not a else ("sprint",)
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
    rep.extend(blockers_decided(c))
    if "roadmap" in changed and "design" not in changed:
        rep.extend(check_row(c))
        rep.extend(check_own_edits(c))
    if "design" in changed or (a and (a["row"] or {}).get("needs", []) != (row.needs if (row := own_row(c)) else [])):
        rep.extend(check_needs(c, repo, signed_ok=True))
    if "design" in changed:
        rep.extend(check_design(c, accepted, ask.wording_only))
        if ask.wording_only and (ids := [f"{x} ({how})" for x, how in versions(c)[-1].changed.items() if how != "changed"] if versions(c) else []):
            rep.err("wording-only", f"these are no wording fixes: {', '.join(ids)}; `amend`")
    rep.extend(check_lite(c))
    if c.kind in BUILDS:
        rep.extend(check_backlog(c)[0])
        rep.extend(check_signed_plan(c))
        rep.extend(check_answers(c, check_backlog(c)[1] or Backlog()))
    renew = "design" in changed and not ask.wording_only
    early = kept(repo, code_before_design(c, repo)) if renew else a["early"] if a else {}
    _check_early(c, ask, sorted(f for f in early if f not in (a["early"] if a else {})), rep)
    part = design_part(c, early, changed, ask.wording_only)
    files = design_evidence(c)
    if rep.ok and "design" in changed and c.kind != "roadmap":
        files.append(write_accreditation(c))
    dropped = dropped_weaker(c) if "design" in changed else {}
    return Prepared(
        what="the " + {"code": "design and plan", "spike": "design and plan", "design": "design", "build": "build file and plan", "docs": "design", "roadmap": "roadmap"}[c.kind] + f" of {c.id}", report=rep,
        show=show_design(c, part, {**dropped, **accepted}), accepted=dropped,
        parts={"design": part, "roadmap": roadmap_part(c), "start": c.state["point"] or point_of(first_start(repo))},
        files=sorted({*files, *design_evidence(c)}), wrong=("design", "plan") if c.kind in BUILDS else ("design",),
        carry_out=lambda s, name: approve_design(c, s, name), rejected=lambda s, _name: reject_design(c, s))


def _check_early(c: Change, ask: Ask, files: list[str], rep: Report) -> None:
    """Code comes after the signature of its design. What is there before is reverted, or the user accepts it in words.
    Documentation is only shown to the signer."""
    files = [f for f in files if not f.lower().endswith(TEXTS)]
    given = ask.names("early-code")
    if files and c.kind in ("design", "roadmap", "spike"):
        rep.err("early code", f"a {c.kind} change builds nothing before it is signed: revert {', '.join(files[:20])}, or move them to a branch of their own")
    elif files and not given:
        rep.err("early code", early_message(files, f"ask {c.id} design"))
    elif given and not files:
        rep.err("--accept", "early-code:all: there is none")


def put_in_force(c: Change, design: dict, status: str, by: str, at: str, source: str) -> None:
    c.state["approval"] = {"status": status, "by": by, "at": at, "source": source, "appetite": c.state["appetite"],
                           **{k: design[k] for k in ("lock", "base", "requirements", "plan", "row", "early", "rework", "items", "places")}}
    for r in c.state["requests"].values():
        if r["status"] == "applying":
            r["status"] = "applied"


def approve_design(c: Change, s: Statement, name: str, with_sprint: bool = False) -> list[str]:
    """`with_sprint`: on lite, one signature covers both, and nothing comes next for the design."""
    assert s.design and s.start
    c.written = write_signed(c)
    part, was = s.design.model_dump(), c.state["approval"]
    put_in_force(c, part, "approved", s.name, s.at, name)
    c.state["point"] = s.start.model_dump()
    c.state["first_commit"] = c.state["first_commit"] or s.start.commit
    again = [] if s.design.wording_only or (c.track == "lite" and was and "design" not in s.design.changed) else \
        reopen_sprints(c, s.design.requirements, c.track == "lite", name)
    if again and c.phase == "retro":
        c.state["phase"] = "sprint"
    if c.kind == "roadmap":
        return ["the rows are signed; next: `archive " + c.id + "`, and then `new <feature>` starts each one"]
    after = "retro" if c.kind in NO_PLAN else "sprint"
    said = [f"{len(part['lock'])} design file(s) are locked; a later edit needs `amend`",
            *([f"docs/design/ shows this design now, with what isn't built yet: {len(c.written)} file(s)"] if changes_design(c) else [])]
    return said if with_sprint else [*said, *again, *([] if c.phase in (after, "retro") else [f"next: `phase {c.id} {after}`"])]


def reject_design(c: Change, s: Statement) -> list[str]:
    if c.state["approval"]:
        return ["what was approved before stays in force: put the change back, or change it and ask again"]
    if s.wrong != "plan":               # its next review starts a new count
        append_ledger(c, "restart", f"the design was rejected: {s.reason}", c.phase if c.kind == "roadmap" else "propose")
    if c.kind == "roadmap":
        return ["the change stays in ideate: correct it, have it reviewed, and ask again"]
    c.state["phase"] = "scrum" if s.wrong == "plan" else "propose"
    return [f"the {'plan' if s.wrong == 'plan' else 'design'} goes back to {c.phase}"]

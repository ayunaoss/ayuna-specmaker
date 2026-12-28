"""The smaller questions: change requests, one amendment too many, the mode, and a lost starting point
(design 6.1, 6.4, 8.3)."""

from __future__ import annotations

from ..approvals.mode import mode_of, project_mode
from ..approvals.statement import Statement, point_of
from ..approvals.verify import check_approvals
from ..git.compare import first_start
from ..git.states import Repo
from ..requests import DEFAULT_CLASS, OUTCOME_STATUS
from ..sizing import max_amendments
from ..util import Report
from ..workspace import Change, active_sprint, append_ledger, freeze_on
from .common import Ask, Prepared


def needs_reason(ask: Ask, rep: Report) -> None:
    if not ask.reason:
        rep.err("--reason", "is required: record why, so that the decision survives the conversation")


def prepare_request(c: Change, ask: Ask, _repo: Repo) -> Prepared:
    rep, reqs, outcome = Report(), c.state["requests"], ask.outcome or ""
    needs_reason(ask, rep)
    if not ask.requests or not outcome:
        rep.err("request", "name the request(s) and --outcome reject|defer|backlog|amend")
    for cid in ask.requests:
        if cid not in reqs:
            rep.err("request", f"unknown request {cid}")
        elif reqs[cid]["status"] != "parked":
            rep.err("request", f"{cid} is already '{reqs[cid]['status']}'")
    act = active_sprint(c)
    waiting = [cid for cid in ask.requests if cid in reqs and not reqs[cid]["blocker"]]
    if act and freeze_on(c.ws) and outcome in ("backlog", "amend") and waiting:
        rep.err("request", f"sprint {act} is active: {', '.join(waiting)} can only be rejected or deferred now. Taking it in waits "
                f"until the sprint is signed, when all parked requests are decided together")
    before = not c.state["approval"] and c.phase in ("ideate", "propose", "accredit", "scrum")
    cls = ask.cls if ask.cls is not None else DEFAULT_CLASS.get(outcome)
    return Prepared(
        what=f"{', '.join(ask.requests)} of {c.id}: {outcome.upper()}", report=rep,
        show=[f"{cid}: {reqs[cid]['title']} (asked by {reqs[cid]['requested_by']})" for cid in ask.requests if cid in reqs],
        parts={"request": {"ids": ask.requests, "outcome": outcome, "cls": cls, "pre_lock": before}},
        files=[f"requests/{cid}.md" for cid in ask.requests if c.p(f"requests/{cid}.md").is_file()],
        carry_out=lambda s, name: decide(c, s, name),
        rejected=lambda _s, _name: ["the request stays parked"])


def decide(c: Change, s: Statement, name: str) -> list[str]:
    r = s.request
    assert r
    status = "applied" if r.outcome == "amend" and r.pre_lock else OUTCOME_STATUS[r.outcome]
    for cid in r.ids:
        c.state["requests"][cid].update(status=status, decision={
            "outcome": r.outcome, "reason": s.reason, "cls": r.cls, "pre_lock": r.pre_lock, "by": s.name, "at": s.at, "statement": name})
        append_ledger(c, "decision", f"{cid} {r.outcome.upper()}: {s.reason}", ref=f"requests/{cid}.md")
    ids = ",".join(r.ids)
    return {"defer": ["next: start a change of its own for it when the time comes: `new <change-id>`"],
            "backlog": [f"next: add or adjust stories in backlog.md, then `ask {c.id} design`"],
            "amend": ["next: the design isn't approved yet, so edit the record directly" if r.pre_lock else
                      f"next: `impact {c.id}`, if needed `ask {c.id} rewind`, then `amend {c.id} --cr {ids} --reason \"...\"`"],
            }.get(r.outcome, [])


def prepare_amend(c: Change, ask: Ask, _repo: Repo) -> Prepared:
    rep, done, most = Report(), len(c.state["amendments"]), max_amendments(c.ws)
    needs_reason(ask, rep)
    if done < most:
        rep.err("amend", f"{done} of {most} amendments are used: no permit is needed, run `amend` itself")
    return Prepared(
        what=f"amendment {done + 1} of {c.id}, over the limit of {most}", report=rep, parts={"amendment": done},
        show=["so many amendments mean that the design no longer fits: a new change may be the better answer"],
        carry_out=lambda _s, _name: [f"next: `amend {c.id} --reason \"...\"`"])


def prepare_mode(c: Change, ask: Ask, _repo: Repo) -> Prepared:
    rep, now = Report(), mode_of(c)
    needs_reason(ask, rep)
    if ask.to != "unsigned":
        rep.err("mode", "only loosening is asked: `ask <id> mode unsigned`. `set <id> mode signed` needs no decision")
    elif c.state["mode"] == "unsigned":
        rep.err("mode", "this change is unsigned already")
    elif project_mode(c.ws) != "unsigned":
        rep.err("mode", "project.md says 'Human gates: signed', and the stricter one applies: change that first")

    def loosen(s: Statement, _name: str) -> list[str]:
        assert s.mode
        c.state["mode"] = s.mode.to
        return ["decisions on this change are no longer signed; `status` shows it"]
    return Prepared(what=f"loosening {c.id} from {now} to unsigned", report=rep, parts={"mode": {"origin": now, "to": "unsigned"}},
                    show=["from then on nothing proves who decided"], carry_out=loosen)


def prepare_baseline(c: Change, ask: Ask, repo: Repo) -> Prepared:
    rep, point = Report(), c.state["point"]
    needs_reason(ask, rep)
    rep.extend(check_approvals(c))      # change.json could name a starting point that no statement holds
    if not point:
        rep.err("baseline", "there is no starting point yet: the approval of the design records it")
    elif repo.ask("rev-parse", "--verify", "--quiet", f"{point['commit']}^{{commit}}"):
        rep.err("baseline", f"the starting point {point['commit'][:10]} is there, so nothing is lost")
    new = point_of(first_start(repo))

    def renew(s: Statement, _name: str) -> list[str]:
        assert s.start
        fresh = s.start.model_dump()
        c.state["point"] = fresh
        c.state["first_commit"] = fresh["commit"]
        for sprint in c.state["sprints"].values():
            if sprint["status"] in ("active", "interrupted", "reopened"):
                sprint.update(began={**fresh, "sprint_on_main": repo.on_main()}, base_sha=fresh["commit"])
        return [f"the starting point is {fresh['commit'][:10]} now"]
    return Prepared(what=f"a new starting point for {c.id}", report=rep, parts={"start": new}, carry_out=renew,
                    show=["the old starting point is gone from Git", "earlier code isn't covered, because the work is on main itself"
                          if new["on_main"] else "all that differs from main counts as this change's from now on"])

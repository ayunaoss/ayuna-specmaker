"""`ask <id> rewind`: back to the last commit, to before a sprint, or to before sprint 1 (design 8.4)."""

from __future__ import annotations

import re
from datetime import datetime
from typing import NamedTuple

from ..approvals.statement import Statement, content, point_of, signed_work, start_of
from ..evidence.code import all_code, kept, signed_by_others, sprint_code, uncommitted
from ..git.compare import Code, Signed, Start, differ, expected, last_signed, latest, next_start, not_on, others_since
from ..git.restore import back_up, commit_files, write_files
from ..git.states import Files, NoComparison, Repo
from ..requests import set_aside, untick
from ..util import Report, now
from ..workspace import Change
from .common import Ask, Prepared

RUNNING = ("active", "signed-off", "interrupted", "reopened")


class Plan(NamedTuple):
    want: Code                  # every file to write; None: delete it
    own: list[str]              # those that belong to the sprints: the statement covers them
    was: Files                  # how they are on disk now
    start: Start | None         # where the first of these sprints began


def first_run(sprint: dict) -> dict:
    """The first run since the last rewind: that is where a rewind goes back to."""
    runs = [*sprint["history"], sprint]
    for run in reversed(runs[:-1]):
        if run["status"] == "rewound":
            return runs[runs.index(run) + 1]
    return runs[0]


def make_plan(c: Change, repo: Repo, n: int | None) -> Plan:
    disk, head = repo.files_on_disk(), repo.files("HEAD")
    dirty = uncommitted(repo)
    if n is None:
        return Plan({f: head.get(f) for f in dirty}, [], disk, None)
    later = {k: s for k, s in c.state["sprints"].items() if int(k) >= n and s["status"] in RUNNING}
    first = first_run(c.state["sprints"][str(n)])
    start, signed = start_of(first["began"]), signed_work(c)
    mine = {s["statement"] for s in later.values()} | {h["statement"] for s in later.values() for h in s["history"]}
    ours = [s for s in signed if any(x and s.statement.endswith("/" + x) for x in mine)]
    before = [s for s in signed if s not in ours]
    if ours and _merged(repo, ours):
        raise NoComparison(f"sprint {n} or a later one is merged already: undo it with a new sprint, or drop the change")
    then = expected(repo, start._replace(sprint_on_main=None), before)
    then = {**then, **{f: x for f, k in first["early"].items() if (x := content(k))}}
    for f, k in first["early"].items():
        if k is None:
            then.pop(f, None)
    main, base = repo.files(repo.meets_main()), repo.files(start.commit)
    since = signed_since(repo, start, before, {f for s in later.values() for run in (s, *s["history"]) for f in run["carried"]})
    then = {f: x for f, x in {**then, **since}.items() if x}
    own = {f for s in ours for f in s.code} | {f for s in later.values() for f in s["carried"]}
    for s in later.values():
        if s["status"] == "active":
            own |= set(sprint_code(c, repo, s, disk))
    then = with_others(c, repo, start, first["started"], before, own, then, set(first["early"]))
    changed = {f for f in own if disk.get(f) != then.get(f)}
    kept_ours = {**start.ahead, **since}
    if theirs := sorted(f for f in changed if f in kept_ours and main.get(f) not in (base.get(f), start.ahead.get(f), kept_ours[f])):
        raise NoComparison(f"a teammate changed {', '.join(theirs)} on main, and going back would replace that: settle it with them first")
    want = {f: then.get(f) for f in changed} | {f: head.get(f) for f in dirty if f not in own}
    return Plan(want, sorted(f for f in own if f in all_code(repo, {**disk, **head, **then})), disk, start)


def signed_since(repo: Repo, start: Start, before: list[Signed], carried: set[str]) -> Code:
    """What earlier sprints signed after this one first began, because they ran again: going back keeps it. A file that
    only this sprint had built until then was taken into that signature as a deviation, and goes back with it."""
    waiting = latest(not_on(repo, repo.files(repo.meets_main()), before))
    return {f: x for f, x in waiting.items() if start.ahead.get(f) != x and (f in start.ahead or f not in carried)}


def with_others(c: Change, repo: Repo, start: Start, began: str, before: list[Signed], own: set[str], then: Files,
                early: set[str]) -> Files:
    """What another change on the same branch signed for these files stays as it was signed. If it signed one after
    this work began, its content may build on this work, and nobody can take that apart but a person. A file whose
    `early` code was accepted goes back to that: it replaced what was signed."""
    mine, out, when = last_signed(before), dict(then), datetime.fromisoformat
    others = last_signed(not_on(repo, repo.files(others_since(repo, start)), signed_by_others(c, work=True)))
    if since := sorted(f for f in own & others.keys() if when(others[f].at) > when(began)):
        raise NoComparison(f"another change has signed {', '.join(since)} since this work began ({others[since[0]].statement}): "
                           f"going back would replace that. Undo your part with a new sprint")
    for f in (own & others.keys()) - early:
        if f not in mine or when(others[f].at) > when(mine[f].at):
            out[f] = others[f].code[f]
    return {f: x for f, x in out.items() if x}


def _merged(repo: Repo, signed: list) -> bool:
    """On main directly, work is merged once origin has it."""
    main = repo.main()
    if repo.on_main() and main.startswith("refs/heads/"):
        return False
    there = repo.files(main if repo.on_main() else repo.meets_main())
    return len(not_on(repo, there, signed)) < len(signed)


def read_target(c: Change, to: str) -> int | None:
    started = sorted(int(k) for k, s in c.state["sprints"].items() if s["status"] in RUNNING)
    if to == "head":
        return None
    n = started[0] if to == "change" and started else int(m[1]) if (m := re.fullmatch(r"sprint:(\d+)", to)) else 0
    if n not in started:
        raise NoComparison("--to takes head, sprint:<N> or change" if to not in ("change",) and not m else
                           f"no sprint {'' if to == 'change' else n} has work to take back".replace("  ", " "))
    return n


def prepare_rewind(c: Change, ask: Ask, repo: Repo) -> Prepared:
    rep, to = Report(), ask.to or ""
    p = Prepared(what=f"taking back work of {c.id}", report=rep, needs_commit=False)
    try:
        n = read_target(c, to)
        plan = make_plan(c, repo, n)
    except NoComparison as e:
        rep.err("rewind", str(e))
        return p
    cr = ask.requests[0] if ask.requests else None
    if cr and cr not in c.state["requests"]:
        rep.err("--cr", f"unknown request {cr}")
    if not plan.want and n is None:
        rep.err("rewind", "nothing to take back: no code differs from the last commit")
    if repo.ask("var", "GIT_COMMITTER_IDENT") is None:
        rep.err("rewind", "Git has no name and e-mail to commit with: set user.name and user.email first")
    p.what = "uncommitted code" if n is None else f"all code since before sprint {n}"
    p.what = f"TAKING BACK {p.what} of {c.id}"
    p.show = [f"{'deletes' if x is None else 'restores'} {f}" for f, x in sorted(plan.want.items())]
    p.show.append("everything as it is now stays in a backup branch")
    name = f"specmaker-backup/{c.id}/{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    old_head = repo.commit("HEAD")

    def act() -> dict:
        back_up(repo, name)
        write_files(repo, plan.want)
        commit_files(repo, differ(repo, repo.files("HEAD"), repo.files_on_disk()), f"specmaker: rewind {c.id} to {to} (backup: {name})")
        after = Repo(c.ws)
        code = kept(after, {f: after.files("HEAD").get(f) for f in plan.own})
        start = point_of(next_start(after, plan.start._replace(sprint_on_main=None))) if plan.start else None
        return {"code": code, "start": start,
                "rewind": {"to": to, "sprint": n, "request": cr, "backup": name, "began": point_of(plan.start) if plan.start else None}}

    def undo() -> None:
        repo.run("reset", "--quiet", "--soft", old_head)
        write_files(repo, {f: plan.was.get(f) for f in plan.want})

    p.act, p.undo = act, undo
    p.carry_out = lambda s, name: after_rewind(c, s, name)
    p.commit = lambda: commit_files(Repo(c.ws), [f"{c.dir.relative_to(c.ws.project).as_posix()}/{x}" for x in
                                                 ("approvals", "change.json", "backlog.md", "ledger.md")],
                                    f"specmaker: signed rewind of {c.id} to {to}")
    return p


def after_rewind(c: Change, s: Statement, name: str) -> list[str]:
    r = s.rewind
    assert r
    gone = []
    for k, sprint in c.state["sprints"].items() if r.sprint else ():
        if int(k) >= (r.sprint or 0) and sprint["status"] in RUNNING:
            untick(c, sprint["stories"])
            set_aside(sprint, "rewound", rewound_at=now(), backup=r.backup, carried=[])
            gone.append(k)
    if s.start:
        c.state["point"] = s.start.model_dump()
    c.state["rewinds"].append({"to": r.to, "sprint": r.sprint, "by": s.name, "at": s.at, "backup": r.backup, "statement": name})
    return [f"backup branch: {r.backup} (`git checkout {r.backup} -- <file>` brings a file back)",
            *([f"sprint {', '.join(gone)} is taken back; the tasks are open again"] if gone else [])]

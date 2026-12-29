"""`ask <id> rewind`: back to the last commit, to before a sprint, or to before sprint 1 (design 8.4)."""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import NamedTuple

from ..approvals.statement import Statement, content, point_of, signed_work, start_of
from ..evidence.code import all_code, kept, signed_by_others, sprint_code, uncommitted
from ..git.compare import Code, Signed, Start, differ, expected, last_signed, latest, next_start, not_on, others_since
from ..git.restore import back_up, commit_files, go_back, unstage, write_files
from ..git.states import Content, Files, NoComparison, Repo
from ..model.workspace import Change
from ..requests import set_aside, untick
from ..util import Report, now, read, write_text
from .common import Ask, Prepared

NOTE = "rewinding.json"                 # there while a rewind is carried out and not signed yet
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


def with_staged(repo: Repo, plan: Plan) -> Plan:
    """Also what is staged of files that are on disk as they shall be, or the next commit would bring it back. And how the
    files are now, even if Git ignores them."""
    now, staged, head = repo.files_on_disk(plan.want), repo.staged(), repo.files("HEAD")
    more = [f for f in differ(repo, head, staged) if f not in plan.want and all(x.get(f, ("",))[0] != "160000" for x in (now, staged, head))]
    return plan._replace(want={**plan.want, **{f: now.get(f) for f in more}}, was=now)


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
    plan = with_staged(repo, plan)
    cr = ask.requests[0] if ask.requests else None
    if cr and cr not in c.state["requests"]:
        rep.err("--cr", f"unknown request {cr}")
    if not plan.want and n is None:
        rep.err("rewind", "nothing to take back: no code differs from the last commit")
    if repo.ask("var", "GIT_COMMITTER_IDENT") is None:
        rep.err("rewind", "Git has no name and e-mail to commit with: set user.name and user.email first")
    p.what = "uncommitted code" if n is None else f"all code since before sprint {n}"
    p.what = f"TAKING BACK {p.what} of {c.id}"
    p.show = [f"{'unstages' if x == plan.was.get(f) else 'deletes' if x is None else 'restores'} {f}" for f, x in sorted(plan.want.items())]
    p.show.append("everything as it is now stays in a backup branch")
    name = f"specmaker-backup/{c.id}/{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    while repo.ask("rev-parse", "--verify", "--quiet", f"refs/heads/{name}"):        # one of the same second
        name += "-2"
    if links := sorted(f for f, x in plan.want.items() if any(y and y.mode == "160000" for y in (x, plan.was.get(f)))):
        rep.err("rewind", f"{', '.join(links)} is a submodule or a clone inside this project, which can't be taken back: check out its earlier "
                "commit, move it away or name it in .gitignore, then ask again")
    old_head, index = repo.commit("HEAD"), repo.ask("write-tree") or "HEAD"

    def act() -> dict:
        write_text(c.p(NOTE), json.dumps({
            "head": old_head, "branch": repo.ask("symbolic-ref", "--quiet", "HEAD") or "", "index": index, "backup": name,
            "wrote": {f: list(x) if x else None for f, x in sorted(plan.want.items())}}) + "\n")
        back_up(repo, name, plan.want)
        write_files(repo, plan.want)
        commit_files(repo, differ(repo, repo.files("HEAD"), repo.files_on_disk(plan.want)), f"specmaker: rewind {c.id} to {to} (backup: {name})")
        unstage(repo, "HEAD", plan.want)            # what was staged of these files is taken back too
        after = Repo(c.ws)
        code = kept(after, {f: after.files("HEAD").get(f) for f in plan.own})
        start = point_of(next_start(after, plan.start._replace(sprint_on_main=None))) if plan.start else None
        return {"code": code, "start": start,
                "rewind": {"to": to, "sprint": n, "request": cr, "backup": name, "began": point_of(plan.start) if plan.start else None}}

    def undo() -> None:
        try:
            go_back(repo, old_head, {f: plan.was.get(f) for f in plan.want}, index, plan.want)
        except NoComparison as e:
            raise NoComparison(f"{e}. Everything as it was is in the branch {name}") from e
        c.p(NOTE).unlink(missing_ok=True)

    p.act, p.undo = act, undo
    p.carry_out = lambda s, name: after_rewind(c, s, name)
    p.commit = lambda: commit_files(Repo(c.ws), [f"{c.dir.relative_to(c.ws.project).as_posix()}/{x}" for x in
                                                 ("approvals", "change.json", "backlog.md", "ledger.md")],
                                    f"specmaker: signed rewind of {c.id} to {to}")
    return p


def undo_half(c: Change) -> tuple[bool, str]:
    """A rewind takes the code back before it is signed. If `sign` was cut off then, put the code back as it was, from the
    backup. What someone changed since stays. Returns (whether the rewind was recorded after all, what to tell)."""
    if not c.p(NOTE).is_file():
        return False, ""
    note = json.loads(read(c.p(NOTE)))
    if any(r["backup"] == note["backup"] for r in c.state["rewinds"]):
        c.p(NOTE).unlink()
        return True, ""
    repo, name, theirs = Repo(c.ws), note["backup"], []
    if repo.ask("rev-parse", "--verify", "--quiet", f"refs/heads/{name}"):
        if (repo.ask("symbolic-ref", "--quiet", "HEAD") or "") != note["branch"]:
            raise NoComparison(f"it began on {note['branch'].removeprefix('refs/heads/') or 'no branch'}: check that out first. "
                               f"Everything as it was before is in the branch {name}")
        was, now, head = repo.files(f"refs/heads/{name}"), repo.files_on_disk(note["wrote"]), repo.commit("HEAD")
        wrote = {f: Content(*x) if x else None for f, x in note["wrote"].items()}
        theirs = [f for f, x in wrote.items() if now.get(f) not in (None, x, was.get(f))]
        ours = (repo.ask("log", "-1", "--format=%P %s") or "").startswith(f"{note['head']} specmaker: rewind ")
        go_back(repo, note["head"] if ours else head, {f: was.get(f) for f in wrote}, note["index"], wrote, theirs)
    c.p(NOTE).unlink()
    if theirs:
        raise NoComparison(f"{', '.join(theirs)} changed since then and stays as it is now; how it was before is in the branch {name}. "
                           f"All else is back. Look at it, then sign again: the rewind would take it back too, after a new backup")
    return False, "the code is back as it was before the rewind that wasn't signed"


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

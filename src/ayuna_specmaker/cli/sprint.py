"""Command: sprint-start."""

from __future__ import annotations

import argparse

from ..approvals.statement import not_committed, point_of, signed_code, start_of
from ..approvals.verify import check_approvals
from ..asks.common import early_message, read_accepts
from ..asks.design import carried_files
from ..checks.backlog import check_backlog
from ..checks.closing import unsigned_files
from ..evidence.code import kept, not_others, open_repo, sprint_code
from ..forms import write_sprint_file
from ..git.compare import Code, begin_sprint, early_code
from ..git.states import NoComparison, Repo
from ..linked.current import seen
from ..model.backlog import Backlog
from ..model.workspace import Change, Workspace, active_sprint, append_ledger
from ..needs import check_drift, unapproved
from ..phases import OPEN, next_sprint
from ..plan_order import current_story, story_order
from ..ready import check_start
from ..requests import untick
from ..sizing import (
    larger_size,
)
from ..steps import plan
from ..util import die, now
from ..work import start_clock


def cmd_sprint_start(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    n, sprints = a.n, c.state["sprints"]
    b = _may_start(c, n)
    repo = open_repo(ws)
    old = sprints.get(str(n))
    try:
        if not (rep := check_start(c, repo)).ok:
            print(rep.render("what this sprint needs"))
            return 1
        now_there = repo.files("HEAD")
        reopened = _mismatch(c, n, repo)
        if old and old["status"] == "signed-off" and not reopened:
            die(f"sprint {n} is signed, and its code is still what was signed: nothing to run again")
        carried = sorted({*(old["carried"] if old else []), *(sprint_code(c, repo, old) if old and old["status"] == "active" else [])})
        point = start_of(c.state["point"])
        rerun = bool(old and old["status"] in ("signed-off", "reopened"))
        early = _early(c, repo, n, a.accept, rerun, carried)
        began = point_of(begin_sprint(repo, point._replace(sprint_on_main=None)))
    except NoComparison as e:
        die(f"the sprint can't start: {e}")
    if c.phase == "retro":
        c.log("phase", f"retro -> sprint (sprint {n} runs again)")
        c.state["phase"] = "sprint"
    if old and old["status"] == "signed-off":
        untick(c, old["stories"])
        print(f"sprint {n} is reopened: nobody signed what is in {', '.join(reopened[:10])} now")
    # sizes when the sprint started; starting an active sprint again must not make one smaller
    sizes, again = {k: st.size for k, st in b.stories.items()}, old and old["status"] == "active"
    if again:
        sizes = {k: larger_size(v, old["sizes"].get(k, "")) for k, v in sizes.items()}
    run = {k: v for k, v in old.items() if k != "history"} if old else {}
    history = [*old["history"], {**run, "status": "interrupted" if again else old["status"]}] if old else []
    sprints[str(n)] = {
        "status": "active", "run": old["run"] + 1 if old else 1, "started": now(), "stories": b.plan[n], "sizes": sizes,
        "base_sha": _base(repo, old), "began": began, "carried": carried,
        "early": {**{f: x for f, x in c.state["approval"]["early"].items() if _same(x, now_there.get(f))}, **early},
        "work": old["work"] if again else {},        # starting an active sprint again does not clear its failure counts
        "history": history}
    if first := current_story(plan(c), n):
        start_clock(sprints[str(n)], first.id)
    c.log("sprint-start", str(n))
    c.save()
    print(f"{c.id}: sprint {n} active with {', '.join(b.plan[n])}" + (f" (run {sprints[str(n)]['run']})" if old else ""))
    if ws.linked:
        print(seen(ws))
    print(f"in this order: {', '.join(story_order(b, n))}")
    print(write_sprint_file(c, n, b))
    print((f"the clock of {first.id} runs. " if first else "") + f"`next {c.id}` prints what it takes")
    return 0


def _base(repo: Repo, old: dict | None) -> str:
    """The commit to compare with to see all that the sprint changed: where its first run began, also when it runs
    again, because that code is part of what gets signed. After a rewind it begins anew."""
    kept = old and old["status"] != "rewound" and repo.ask("rev-parse", "--verify", "--quiet", f"{old['base_sha']}^{{commit}}")
    return old["base_sha"] if old and kept else repo.commit("HEAD")


def _same(x: dict | None, there: object) -> bool:
    from ..approvals.statement import content
    return content(x) == there


def _may_start(c: Change, n: int) -> Backlog:
    """Everything except Git's part that must hold before a sprint starts."""
    sprints = c.state["sprints"]
    if c.phase not in ("sprint", "retro"):
        die(f"change is in phase '{c.phase}'; run `phase {c.id} sprint` first")
    if waiting := not_committed(c):
        die(f"commit the last decision first: {', '.join(waiting)}")
    rep, b = check_backlog(c)
    rep.extend(unapproved(c))
    rep.extend(check_approvals(c))
    rep.extend(check_drift(c))
    if not rep.ok or not b:
        print(rep.render("plan and approvals"))
        raise SystemExit(1)
    if n not in b.plan:
        die(f"sprint {n} is not in the Sprint Plan (planned: {sorted(b.plan)})")
    for k, s in sprints.items():
        if s["status"] == "active" and int(k) != n:
            die(f"sprint {k} is still active; it is signed first")
    for cid in c.ws.change_ids() if c.kind != "spike" else ():
        if cid != c.id and c.ws.change(cid).kind != "spike" and sprints.get(str(n), {}).get("status") != "active" and (k := active_sprint(c.ws.change(cid))):
            die(f"sprint {k} of '{cid}' is active in this checkout, and one checkout runs one sprint at a time: finish it, or use another worktree")
    open_reqs = {cid: r["status"] for cid, r in c.state["requests"].items() if r["status"] in OPEN}
    if parked := sorted(cid for cid, st in open_reqs.items() if st == "parked"):
        die(f"decide the parked request(s) {', '.join(parked)} first, all together: `cr list {c.id}`, then `ask {c.id} request ...`")
    if open_reqs:
        die(f"{', '.join(sorted(open_reqs))} must be applied first: `amend {c.id} --cr ...`, and the design approved again")
    st = sprints.get(str(n), {}).get("status")
    if st == "signed-off":
        if later := [k for k, s in sprints.items() if int(k) > n and s["status"] not in ("rewound", "reopened")]:
            die(f"only the latest sprint is run again when its code changed, and sprint {max(map(int, later))} came later")
        return b
    first = next_sprint(c)
    if first is not None and first != n and st != "active":
        die(f"sprint {first} goes first" + (" (it was reopened)" if sprints.get(str(first), {}).get("status") == "reopened" else ""))
    return b


def _mismatch(c: Change, n: int, repo: Repo) -> list[str]:
    """Files that no longer have the content this sprint signed, and any other code that nobody signed: the latest
    sprint takes it in (design 8.2). When the work moved between a branch and main, the user accepts that instead."""
    s = c.state["sprints"].get(str(n))
    if not s or s["status"] != "signed-off":
        return []
    head = repo.files("HEAD")
    code = next((x.code for x in signed_code(c) if x.statement.endswith("/" + s["statement"])), {})
    moved = repo.on_main() != start_of(c.state["point"]).on_main
    return sorted({*(f for f, x in code.items() if head.get(f) != x), *([] if moved else unsigned_files(c, repo))})


def _early(c: Change, repo: Repo, n: int, accept: list | None, rerun: bool, carried: list[str]) -> dict:
    """Code that is there without a signature. It stops the sprint unless a design lists it, or the user accepts it."""
    given = read_accepts(accept, "early")
    start, head = start_of(c.state["point"]), repo.files("HEAD")
    moved = repo.on_main() != start.on_main
    known = {f for f, x in c.state["approval"]["early"].items() if _same(x, head.get(f))}
    mine = {*carried, *carried_files(c)}
    found: Code = {} if rerun and not moved else {f: head.get(f) for f in not_others(c, repo, start, early_code(repo, start, signed_code(c)), head) if f not in known | mine}
    # on lite the same question was answered with the go-ahead, a moment ago
    if not found:
        if given:
            die("--accept early-code:all: there is none")
        return {}
    if not given:
        done = [int(k) for k, s in c.state["sprints"].items() if s["status"] == "signed-off"]
        again = f"\n  Or sprint {max(done)} takes it in: `sprint-start {c.id} {max(done)}`" if done and not moved else ""
        die(early_message(sorted(found), f"sprint-start {c.id} {n}") + again)
    code = kept(repo, found)
    append_ledger(c, "accepted", f"early code before sprint {n}, not signed yet: {given[0]['reason']} ["
                  + ", ".join(f"{f} {x['id'][:12] if x else 'deleted'}" for f, x in code.items()) + "]", f"sprint {n}")
    return code

"""Commands: approve-plan, sprint-start, gates, signoff."""

from __future__ import annotations

import argparse
import json
import os

from ..approvals import check_approvals, confirm_human, covered_req_digest, gate_cmdline
from ..backlog import check_backlog, footprint, parse_backlog, plan_approval_problem, plan_digest, sprint_load, stories_to_read
from ..files import code_since_checkpoint, guarded, set_checkpoint
from ..gates import gate_key, gate_plan, gates_file, run_gate
from ..git.compare import differ
from ..git.states import NoComparison, Repo
from ..model.design_files import lock_drift
from ..phases import check_sprint, deviated_files, sprint_deviations, verifier_findings
from ..sizing import (
    end_wait,
    larger_size,
    max_attempts,
    note_failure,
    note_time,
    pause_finished,
    sized,
    sizes_at_start,
    sprint_capacity,
    start_wait,
    stop_message,
    stopped_work,
)
from ..specs import check_removals
from ..trace import trace_matrix
from ..util import die, now, read, sha256, write_text
from ..workspace import Change, Workspace, active_sprint, append_ledger, git


def record_own_files(c: Change, n: int, sprint: dict) -> None:
    """For a run of a sprint on a branch: where the branch met main, and the run's own files with their content.
    Dropping the change needs them once the branch is merged, and perhaps gone. A later run has a file of its own."""
    f = c.p(f"reviews/sprint-{n:02d}-run-{sprint.get('run') or 1}-files.json")
    was = json.loads(read(f)) if f.is_file() else {}
    try:
        repo = Repo(c.ws)
        if not sprint.get("base_sha") or repo.on_main():
            return
        met = repo.meets_main()
        now_there, main, began = repo.files("HEAD"), repo.files(met), repo.files(sprint["base_sha"])
        own = {*differ(repo, now_there, began)} & {*differ(repo, now_there, main)}
    except NoComparison:
        return
    # what this run merged earlier equals main by now, but stays its own, unless the run put it back itself
    earlier = {x: content for x, content in was.get("own", {}).items() if now_there.get(x) != began.get(x)}
    if own or was:
        rec = {"at": now(), "began": sprint["base_sha"], "met_main": met,
               "own": {**earlier, **{x: now_there.get(x) for x in sorted(own)}}}
        write_text(f, json.dumps(rec, indent=2) + "\n")


def cmd_gates(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    plan, notes, _ = gate_plan(c, a.n)
    for note in notes:
        print(f"note: {note}")
    if not plan:
        die("no gates apply: add '## Quality Gates' entries to project.md like: - test: `npm test`, "
            "or '- Gates:' to the components in docs/design/components.md")
    s = c.state.get("sprints", {}).get(str(a.n), {})
    watch = sized(c) and s.get("status") == "active"   # the stop rule covers the sprint being built
    if watch:
        refuse_if_stopped(c, s, "gates")
        pause_finished(s, finished_stories(c))
    results = []
    for g in plan:
        where = "" if g["cwd"] == "." else f" (in {g['cwd']})"
        print(f"--> {gate_key(g)}: {g['cmd']}{where}", flush=True)
        code, out = run_gate(g["cmd"], ws.project / g["cwd"], a.timeout)
        tail = "\n".join(out.strip().splitlines()[-40:])
        print(("    PASS" if code == 0 else f"    FAIL (exit {code})") + ("\n" + tail if code else ""), flush=True)
        results.append({"component": g["component"], "name": g["name"], "cmd": g["cmd"], "cwd": g["cwd"],
                        "exit": code, "tail": tail})
    rec = {"at": now(), "sprint": a.n, "run": c.state.get("sprints", {}).get(str(a.n), {}).get("run"),
           "sha": git(ws, "rev-parse", "HEAD"),
           "dirty": bool(git(ws, "status", "--porcelain")), "passed": all(r["exit"] == 0 for r in results),
           "notes": notes, "results": results}
    gf = gates_file(c, a.n)
    gf.parent.mkdir(parents=True, exist_ok=True)
    tmp = gf.with_name(gf.name + ".tmp")
    tmp.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, gf)   # a reader never sees half a record
    record_own_files(c, a.n, s)
    c.log("gates", f"sprint {a.n}: {'PASS' if rec['passed'] else 'FAIL'}")
    stop = note_gate_streaks(ws, s, results) if watch else None
    c.save()
    print(f"{'PASS' if rec['passed'] else 'FAIL'} - recorded in {c.rel(gf)}")
    if stop:
        print(stop_message(c.id, "gates", stop))
    return 0 if rec["passed"] else 1


def note_gate_streaks(ws: Workspace, sprint: dict, results: list[dict]) -> str | None:
    """Count how often each gate failed in a row. The same gate failing again and again is a repeated failure."""
    work = sprint.setdefault("work", {}).setdefault("gates", {})
    streaks = work.setdefault("in_a_row", {})
    for r in results:
        key = gate_key(r)
        streaks[key] = 0 if r["exit"] == 0 else streaks.get(key, 0) + 1
    worst = max(streaks, key=lambda k: streaks[k], default=None)
    if worst and streaks[worst] >= max_attempts(ws):
        work["stopped"] = f"gate '{worst}' failed {streaks[worst]} times in a row"
    return work.get("stopped")


def refuse_if_stopped(c: Change, sprint: dict, target: str) -> None:
    for k, why in stopped_work(sprint):
        if k == target:
            die(stop_message(c.id, k, why), code=1)


def finished_stories(c: Change) -> list[str]:
    f = c.p("backlog.md")
    return [k for k, st in parse_backlog(read(f))[0].stories.items() if st.done] if f.is_file() else []


def cmd_attempt(a: argparse.Namespace) -> int:
    """The stop rule: after 3 failed attempts, or 6 hours of work, on one story the agent asks instead of trying again."""
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    if not sized(c):
        print(f"{c.id} was created before the stop rule existed: attempts are not counted, and nothing was recorded")
        return 0
    n = active_sprint(c)
    if not n:
        die("no sprint is active; attempts are counted while a sprint is being built")
    s = c.state["sprints"][n]
    story = a.target not in ("gates", "verifier")
    # a stopped story may have left the sprint since (split or moved): it can still be resumed
    if story and a.target not in s.get("stories", []) and a.target not in s.get("work", {}):
        die(f"'{a.target}' is not a story of sprint {n} ({', '.join(s.get('stories', []))}), 'gates' or 'verifier'")
    all_work = s.setdefault("work", {})
    w = all_work.setdefault(a.target, {})
    note = " ".join((a.failed or a.resume or a.wait or "").split())
    if a.wait is not None:
        if not story:
            die("only a story has a clock to stop; `gates` and `verifier` count failures")
        if not note:
            die("--wait needs what you are waiting for, and from whom")
    if a.resume is not None:
        if not note:
            die("--resume needs what the user decided")
        all_work[a.target] = {"started": now(), "resumed": w.get("resumed", 0) + 1}
        lid = append_ledger(c, "decision", f"{a.target} resumed after {w.get('stopped') or 'a pause'}: {note}", a.target)
        c.save()
        print(f"{a.target}: counts start again ({lid})")
        return 0
    if not w.get("stopped"):
        finished = finished_stories(c)
        pause_finished(s, [k for k in finished if k != a.target])
        if a.target in finished:   # finished, and worked on again: the failures still count, the hours start anew
            w["started"] = now()
            w.pop("waited", None)
            w.pop("waiting", None)
        w.setdefault("started", now())
        if a.failed is not None:
            if not note:
                die("--failed needs what was tried and what still fails")
            note_failure(ws, w, note, timed=story)
        elif story:
            note_time(ws, w)
        if a.wait is None:
            end_wait(w)
        elif not w.get("stopped"):
            start_wait(w, note)
    c.save()
    if w.get("stopped"):
        print(stop_message(c.id, a.target, w["stopped"]))
        return 1
    if a.wait is not None:
        print(f"{a.target}: the clock is stopped, waiting for: {note}. Run `attempt {c.id} {a.target}` "
              f"when work goes on")
        return 0
    print(f"{a.target}: {len(w.get('failed', []))} of {max_attempts(ws)} failed attempts, started {w['started']}")
    return 0


def cmd_approve_plan(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    if c.phase not in ("scrum", "sprint"):
        die(f"change is in phase '{c.phase}'; the plan is approved in scrum (or re-approved during sprints)")
    if lock_drift(c):
        die("design changed after accreditation; `amend` and re-accredit first")
    rep, b = check_backlog(c)
    print(rep.render("backlog"))
    if not rep.ok or not b:
        return 1
    d = plan_digest(c)
    if (c.state.get("plan_approvals") or [{}])[-1].get("backlog_digest") == d:
        print("the current plan is already approved")
        return 0
    sprints = {str(n): ids for n, ids in sorted(b.plan.items())}
    points = sum(st.points for st in b.stories.values())
    if sized(c):
        for st in b.stories.values():
            files, contracts = footprint(c, st)
            print(f"  {st.id}: {st.size}, {files} file(s)" + (f", {contracts} contract(s)" if contracts else "") + f" - {st.title}")
    payload = {"action": "plan", "backlog_digest": d, "sprints": sprints, "stories": len(b.stories),
               "epics": len(b.epics), "features": len(b.features)}
    by, via, ctx = confirm_human(ws, f"approve the plan of change '{c.id}': "
                                 + (f"{len(b.epics)} epic(s), {len(b.features)} feature(s), " if b.epics or not sized(c) else "")
                                 + f"{len(b.stories)} stories, {points} points, "
                                 f"{len(b.plan)} sprint(s)", a.by, gate_cmdline(ws, "approve-plan", c.id), c, payload)
    c.state.setdefault("plan_approvals", []).append({"backlog_digest": d, "sprints": sprints, "by": by, "via": via,
                                                    "at": now(), "context": ctx})
    append_ledger(c, "decision", f"plan approved by {by} (via {via}): {len(b.stories)} stories in {len(b.plan)} sprint(s)")
    c.log("approve-plan", f"by {by} (via {via})")
    c.save()
    print(f"{c.id}: plan approved by {by} (via {via})")
    return 0


def cmd_sprint_start(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    if c.phase != "sprint":
        die(f"change is in phase '{c.phase}'; run `phase {c.id} sprint` first")
    drift = lock_drift(c)
    if drift:
        die("design changed after accreditation (" + ", ".join(drift) + "). Run `amend` and re-accredit.")
    brep, b = check_backlog(c)
    brep.extend(check_approvals(c))
    if not brep.ok or not b:
        print(brep.render("backlog and approvals"))
        return 1
    n = a.n
    if n not in b.plan:
        die(f"sprint {n} is not in the Sprint Plan (planned: {sorted(b.plan)})")
    sprints = c.state.setdefault("sprints", {})
    for k, s in sprints.items():
        if s.get("status") == "active" and int(k) != n:
            die(f"sprint {k} is still active; sign it off first")
    for k in range(1, n):
        if sprints.get(str(k), {}).get("status") != "signed-off":
            die(f"sprint {k} is not signed off")
    if sprints.get(str(n), {}).get("status") == "signed-off":
        die(f"sprint {n} is already signed off")
    reqs = c.state.get("requests", {})
    parked = sorted(cid for cid, r in reqs.items() if r.get("status") == "parked")
    if parked:
        die(f"parked request(s) {', '.join(parked)} must be triaged first: at a sprint boundary all parked requests "
            f"are decided together (`cr list`, then `cr decide ... --outcome reject|defer|backlog|amend`)")
    blocking = [cid for cid, r in reqs.items() if r.get("status") in ("amend", "applying")]
    if blocking:
        die(f"{', '.join(blocking)} must be applied first (`amend --cr ...` and re-accreditation) before a sprint starts")
    problem = plan_approval_problem(c)
    if problem:
        die(problem.replace("<id>", c.id))
    early = code_since_checkpoint(c)
    if early:
        cp = c.state["checkpoint"]
        if not a.accept_prior:
            die(f"code outside specmaker/ changed since the last checkpoint ({cp['event']}, {cp['sha'][:10]}), "
                f"before implementation was allowed to start:\n  " + "\n  ".join(early[:20])
                + ("\n  ..." if len(early) > 20 else "")
                + "\nRevert it (or commit/stash unrelated work elsewhere), or a person accepts it: "
                f"`sprint-start {c.id} {n} --accept-prior \"<reason>\"` (a human gate).")
        by, via, ctx = confirm_human(ws, f"ACCEPT {len(early)} file(s) changed outside the plan before sprint {n} of "
                                     f"'{c.id}': {a.accept_prior}", a.by,
                                     gate_cmdline(ws, "sprint-start", c.id, str(n), "--accept-prior", a.accept_prior), c,
                                     {"action": "accept-prior", "sprint": n, "files": early, "reason": a.accept_prior,
                                      "checkpoint": cp["sha"]})
        c.state.setdefault("accepted_prior", []).append({"sprint": n, "files": early, "reason": a.accept_prior,
                                                         "checkpoint": cp["sha"], "by": by, "via": via, "at": now(),
                                                         "context": ctx})
        append_ledger(c, "decision", f"accepted {len(early)} file(s) changed before sprint {n}: {a.accept_prior} "
                      f"(by {by}, via {via})")
    old = sprints.get(str(n), {})
    # sizes when the sprint started; starting an active sprint again must not make one smaller
    sizes = {k: st.size for k, st in b.stories.items()}
    if old.get("status") == "active":
        sizes = {k: larger_size(v, sizes_at_start(old).get(k, "")) for k, v in sizes.items()}
    history = list(old.get("history", []))
    snapshot = {k: v for k, v in old.items() if k != "history"}
    if snapshot and (not history or history[-1] != snapshot):
        history.append(snapshot)
    prior = sorted(f.name for f in c.p("reviews").glob(f"sprint-{n:02d}-verification*.md")) if c.p("reviews").is_dir() else []
    sprints[str(n)] = {"status": "active", "started": now(), "stories": b.plan[n], "run": (old.get("run") or 0) + 1,
                       "base_sha": git(ws, "rev-parse", "HEAD"), **({"history": history} if history else {}),
                       **({"sizes": sizes} if sized(c) else {}),
                       **({"prior_verifications": prior} if prior else {}),
                       # starting an active sprint again does not clear its failure counts
                       **({"work": old["work"]} if old.get("status") == "active" and old.get("work") else {})}
    c.log("sprint-start", str(n))
    c.save()
    f = c.sprint_file(n)
    print(f"{c.id}: sprint {n} active with {', '.join(b.plan[n])}")
    print(f"sprint file: {c.rel(f)}{' (exists)' if f.is_file() else ' (create it from the sprint template)'}")
    return 0


def cmd_signoff(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    n = a.n
    s = c.state.get("sprints", {}).get(str(n))
    if not s or s.get("status") != "active":
        die(f"sprint {n} is not active")
    rep = check_sprint(c, n, for_signoff=True)
    _, b = check_backlog(c)
    gaps: list[str] = []
    if b:
        covers = sorted({sc for sid in b.plan.get(n, []) if sid in b.stories for sc in b.stories[sid].covers})
        _, gaps = trace_matrix(c, only=covers)
        if gaps and not a.accept_gaps:
            rep.err("trace", "scenarios with no test referencing their ID: " + ", ".join(gaps)
                    + " (add tests, or re-run with --accept-gaps \"<reason>\" after the human agrees)")
        mine = {rid for sid in b.plan.get(n, []) if sid in b.stories
                for rid in b.stories[sid].removes + [sc.rsplit(".", 1)[0] for sc in b.stories[sid].covers]}
        rrep = check_removals(c, only_reqs=mine)
        rep.extend(rrep)  # never accepted as a gap: leftover tests of removed behaviour are wrong, not missing
    if b and sized(c):
        cap = sprint_capacity(c, read(c.p("backlog.md")))[0]
        if sprint_load(b, n) > cap:
            rep.err("backlog.md", f"sprint {n} holds {sprint_load(b, n)} points, and its capacity is {cap}: "
                    f"move the stories added since it started to a later sprint")
    for target, why in stopped_work(s) if sized(c) else []:
        rep.err(target, f"stopped ({why}) and not resumed: the user decides first (`attempt {c.id} {target} --resume \"...\"`)")
    gf, vf = gates_file(c, n), c.verification_file(n)
    majors = verifier_findings(read(vf), "major") if guarded(c) and vf.is_file() else []
    if majors and not a.accept_findings:
        rep.err(c.rel(vf), "open Major finding(s): " + "; ".join(majors) + " (fix them and run a new verifier round, "
                "or a person accepts them with --accept-findings \"<reason>\")")
    deviations = sprint_deviations(c, n) if guarded(c) else []
    print(rep.render(f"sign-off sprint {n}"))
    if not rep.ok:
        return 1
    parts = ["signoff", c.id, str(n)] + (["--accept-gaps", a.accept_gaps] if a.accept_gaps else []) + \
        (["--accept-findings", a.accept_findings] if a.accept_findings else [])
    accepted = {"findings": majors, "reason": a.accept_findings} if majors else None
    for kind, items in (("deviation from the plan", deviations), ("verifier finding", majors)):
        for x in items:
            print(f"signing off accepts this {kind}: {x}")
    to_read = stories_to_read(c, b, n, deviated_files(c, n)) if b else []
    code_read = [label for label, _ in to_read]
    for label, cmd in to_read:
        print(f"signing off confirms that a person has read the code of {label}: {cmd}")
    covered_reqs = sorted({sc.rsplit(".", 1)[0] for sid in (b.plan.get(n, []) if b else []) if sid in b.stories
                           for sc in b.stories[sid].covers})
    payload = {"action": "signoff", "sprint": n, "run": s.get("run"), "base_sha": s.get("base_sha"),
               "accepted_gaps": gaps,
               **({"plan_guard": True} if guarded(c) else {}),
               **({"deviations": deviations} if deviations else {}),
               **({"accepted_findings": accepted} if accepted else {}),
               **({"code_read": code_read} if code_read else {}),
               "gates_digest": sha256(gf) if gf.is_file() else None,
               "verification": vf.name if vf.is_file() else None,
               "verification_digest": sha256(vf) if vf.is_file() else None,
               "covered_reqs": covered_reqs, "req_digest": covered_req_digest(c, covered_reqs)}
    by, via, ctx = confirm_human(ws, f"sign off sprint {n} of change '{c.id}'"
                            + (f" ACCEPTING untested scenarios {', '.join(gaps)}" if gaps else "")
                            + (f" ACCEPTING {len(deviations)} deviation(s): {'; '.join(deviations)}" if deviations else "")
                            + (f" ACCEPTING verifier finding(s): {'; '.join(majors)}" if majors else "")
                            + (f" CONFIRMING that a person has read the code of {', '.join(code_read)}" if code_read else ""), a.by,
                                 gate_cmdline(ws, *parts), c, payload)
    s.update({"status": "signed-off", "by": by, "via": via, "at": now(), "context": ctx})
    set_checkpoint(c, f"sprint {n} sign-off")
    if gaps:
        s["accepted_gaps"] = {"scenarios": gaps, "reason": a.accept_gaps}
    if deviations:
        s["deviations"] = deviations
    if accepted:
        s["accepted_findings"] = accepted
    if code_read:
        s["code_read"] = code_read
    c.log("signoff", f"sprint {n} by {by} (via {via})")
    c.save()
    print(f"{c.id}: sprint {n} signed off by {by} (via {via})")
    return 0

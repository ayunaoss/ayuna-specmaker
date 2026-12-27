"""Commands: approve-plan, sprint-start, gates, signoff."""

from __future__ import annotations

import argparse
import json
import os
from typing import List

from ..approvals import check_approvals, confirm_human, covered_req_digest, gate_cmdline
from ..backlog import check_backlog, plan_approval_problem, plan_digest
from ..files import code_since_checkpoint, guarded, set_checkpoint
from ..gates import gate_key, gate_plan, gates_file, run_gate
from ..phases import check_sprint, sprint_deviations, verifier_findings
from ..specs import check_removals
from ..trace import trace_matrix
from ..util import die, now, read, sha256
from ..workspace import append_ledger, git, Workspace


def cmd_gates(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    plan, notes, _ = gate_plan(c, a.n)
    for note in notes:
        print(f"note: {note}")
    if not plan:
        die("no gates apply: add '## Quality Gates' entries to project.md like: - test: `npm test`, "
            "or '- Gates:' to the components in specmaker/system.md")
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
    c.log("gates", f"sprint {a.n}: {'PASS' if rec['passed'] else 'FAIL'}")
    c.save()
    print(f"{'PASS' if rec['passed'] else 'FAIL'} - recorded in {c.rel(gf)}")
    return 0 if rec["passed"] else 1


def cmd_approve_plan(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    if c.phase not in ("scrum", "sprint"):
        die(f"change is in phase '{c.phase}'; the plan is approved in scrum (or re-approved during sprints)")
    if c.lock_drift():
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
    points = sum(int(st.fields.get("points", "0") or 0) for st in b.stories.values() if st.fields.get("points", "").isdigit())
    payload = {"action": "plan", "backlog_digest": d, "sprints": sprints, "stories": len(b.stories),
               "epics": len(b.epics), "features": len(b.features)}
    by, via, ctx = confirm_human(ws, f"approve the plan of change '{c.id}': {len(b.epics)} epic(s), "
                                 f"{len(b.features)} feature(s), {len(b.stories)} stories, {points} points, "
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
    drift = c.lock_drift()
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
    history = list(old.get("history", []))
    snapshot = {k: v for k, v in old.items() if k != "history"}
    if snapshot and (not history or history[-1] != snapshot):
        history.append(snapshot)
    prior = sorted(f.name for f in c.p("reviews").glob(f"sprint-{n:02d}-verification*.md")) if c.p("reviews").is_dir() else []
    sprints[str(n)] = {"status": "active", "started": now(), "stories": b.plan[n], "run": (old.get("run") or 0) + 1,
                       "base_sha": git(ws, "rev-parse", "HEAD"), **({"history": history} if history else {}),
                       **({"prior_verifications": prior} if prior else {})}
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
    gaps: List[str] = []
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
    covered_reqs = sorted({sc.rsplit(".", 1)[0] for sid in (b.plan.get(n, []) if b else []) if sid in b.stories
                           for sc in b.stories[sid].covers})
    payload = {"action": "signoff", "sprint": n, "run": s.get("run"), "base_sha": s.get("base_sha"),
               "accepted_gaps": gaps,
               **({"plan_guard": True} if guarded(c) else {}),
               **({"deviations": deviations} if deviations else {}),
               **({"accepted_findings": accepted} if accepted else {}),
               "gates_digest": sha256(gf) if gf.is_file() else None,
               "verification": vf.name if vf.is_file() else None,
               "verification_digest": sha256(vf) if vf.is_file() else None,
               "covered_reqs": covered_reqs, "req_digest": covered_req_digest(c, covered_reqs)}
    by, via, ctx = confirm_human(ws, f"sign off sprint {n} of change '{c.id}'"
                            + (f" ACCEPTING untested scenarios {', '.join(gaps)}" if gaps else "")
                            + (f" ACCEPTING {len(deviations)} deviation(s): {'; '.join(deviations)}" if deviations else "")
                            + (f" ACCEPTING verifier finding(s): {'; '.join(majors)}" if majors else ""), a.by,
                                 gate_cmdline(ws, *parts), c, payload)
    s.update({"status": "signed-off", "by": by, "via": via, "at": now(), "context": ctx})
    set_checkpoint(c, f"sprint {n} sign-off")
    if gaps:
        s["accepted_gaps"] = {"scenarios": gaps, "reason": a.accept_gaps}
    if deviations:
        s["deviations"] = deviations
    if accepted:
        s["accepted_findings"] = accepted
    c.log("signoff", f"sprint {n} by {by} (via {via})")
    c.save()
    print(f"{c.id}: sprint {n} signed off by {by} (via {via})")
    return 0

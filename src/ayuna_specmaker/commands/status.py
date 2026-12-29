"""Commands: status, check."""

from __future__ import annotations

import argparse
import json
import os

from ..approvals.mode import mode_of
from ..approvals.signers import signers_file, writable_by_me
from ..approvals.statement import chain
from ..approvals.verify import check_approvals
from ..backlog import check_backlog, parse_backlog, stories_to_read
from ..checks.record import check_record
from ..checks.reviews import BLIND, lenses_of, needed_lenses, report_name
from ..checks.sprint import check_sprint, deviated_files
from ..documents import check_boundary_paths
from ..model.blocks import COMPONENTS
from ..model.design_files import lock_drift
from ..model.master import load_master
from ..model.record import decisions, load_record, record_path
from ..model.versions import changes_file, keep_version, of_this_count, stage_of, versions
from ..phases import design_report, next_step, review_report
from ..roadmap import living_roadmap, milestone_of, roadmap_progress
from ..sizing import overdue, sprint_capacity, stopped_work, waiting_work
from ..specs import delta_req_ids
from ..spikes import story_hours
from ..system.check import check_system
from ..unknowns import check_unknowns, unknowns_summary
from ..util import PHASES, Report, die, read
from ..workspace import Change, Workspace, active_sprint, freeze_on


def cmd_status(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    ids = [a.id] if a.id else ws.change_ids()
    if not ids:
        print("no active changes. Start one with `specmaker new <id>`.")
        return 0
    payload = []
    progress = roadmap_progress(ws, living_roadmap(ws)[0])
    for cid in ids:
        c = ws.change(cid)
        files = {n: c.p(n).is_file() for n in (("backlog.md", "retro.md") if c.kind != "roadmap" else ())}
        files = {"record": record_path(ws, c.id).is_file(), **files}
        info = {
            "id": c.id, "title": c.state["title"], "kind": c.kind, "track": c.track, "phase": c.phase,
            "artifacts": {**files, "requirements": len(delta_req_ids(c)),
                          "decisions": len(decisions(load_record(c))),
                          "reviews": sorted(p.name for p in c.p("reviews").glob("*.md")) if c.p("reviews").is_dir() else []},
            "approval": {k: c.state["approval"][k] for k in ("status", "by", "at", "source")} if c.state["approval"] else None,
            "lock_drift": lock_drift(c),
            "sprints": c.state["sprints"],
            "next": next_step(c).replace("<id>", c.id),
            "mode": mode_of(c),
            "waiting_for_a_person": c.p("pending.json").is_file(),
            "flagged_decisions": flagged_decisions(c),
            "approval_problems": check_approvals(c).errors,
            "requests": {k: {k2: r[k2] for k2 in ("status", "blocker", "title")} for k, r in sorted(c.state["requests"].items())},
            "amendments": len(c.state["amendments"]),
            "last_event": (c.state["history"] or [{}])[-1],
        }
        unk = unknowns_summary(c)
        if unk:
            info["unknowns"] = unk
        info["appetite"] = c.state["appetite"] if c.kind != "roadmap" else None
        act = active_sprint(c)
        info["stopped"] = [{"target": k, "reason": why} for k, why in
                           (stopped_work(c.state["sprints"][act]) if act else [])]
        info["waiting"] = []
        ms = milestone_of(progress, c.feature)
        info["milestone"] = ({k: ms[k] for k in ("name", "archived", "total", "current")} if ms else None)
        if c.p("backlog.md").is_file():
            b, _ = parse_backlog(read(c.p("backlog.md")))
            tasks = [t for s in b.stories.values() for t in s.tasks]
            info["backlog"] = {"stories": len(b.stories), "stories_done": sum(s.done for s in b.stories.values()),
                               "tasks": len(tasks), "tasks_done": sum(t[1] for t in tasks), "sprints_planned": len(b.plan),
                               "points": sum(s.points for s in b.stories.values()),
                               "points_done": sum(s.points for s in b.stories.values() if s.done)}
            if act:
                info["waiting"] = [{"target": k, "for": what} for k, what in waiting_work(c.state["sprints"][act])
                                   if k in b.stories and not b.stories[k].done]
                info["stopped"] += [{"target": k, "reason": why} for k, why in overdue(
                    c.state["sprints"][act], [s.id for s in b.stories.values() if not s.done and s.id in b.plan.get(int(act), [])], story_hours(c))]
            info["backlog"]["capacity"] = sprint_capacity(c, read(c.p("backlog.md")))[0]
        payload.append(info)
    if a.json:
        print(json.dumps(payload if not a.id else payload[0], indent=2))
        return 0
    for info in payload:
        print(f"# {info['id']} - {info['title']}")
        print(f"  {'' if info['kind'] == 'code' else 'kind ' + info['kind'] + ', '}track {info['track']}, phase {info['phase'].upper()}, decisions: {info['mode']}")
        art = info["artifacts"]
        print("  artifacts: " + ", ".join(
            [f"{k}{'' if v else ' (missing)'}" for k, v in art.items() if isinstance(v, bool)]
            + [f"{art['requirements']} requirement(s)", f"{art['decisions']} decision(s)", f"{len(art['reviews'])} review(s)"]))
        if info["approval"]:
            ap = info["approval"]
            print(f"  design: {ap['status']}" + (f" by {ap['by']}" if ap["by"] else " in chat, not signed yet") + f" at {ap['at']} ({ap['source']})")
        if info["milestone"]:
            ms = info["milestone"]
            print(f"  milestone: {ms['name']} ({ms['archived']}/{ms['total']} archived"
                  + (", current)" if ms["current"] else ")"))
        if info["lock_drift"]:
            print("  THE DESIGN CHANGED after it was approved: " + ", ".join(info["lock_drift"]))
        if "unknowns" in info:
            u = info["unknowns"]
            classes = ", ".join(f"{v} {k}" for k, v in u["by_class"].items() if v)
            print(f"  unknowns: {u['registered']} registered" + (f" ({classes})" if classes else "")
                  + (f", {u['probes_answered']}/{u['probes']} probes answered" if u["probes"] else "")
                  + f"; escaped after the design: {u['escaped']}")
        if "backlog" in info:
            bk = info["backlog"]
            print(f"  backlog: {bk['stories_done']}/{bk['stories']} stories, {bk['tasks_done']}/{bk['tasks']} tasks, {bk['sprints_planned']} sprint(s) planned")
        if info["appetite"]:
            print(f"  appetite: at most {info['appetite']} sprint(s)"
                  + (f", {info['backlog']['capacity']} points each" if "backlog" in info else ""))
        for x in info["stopped"]:
            print(f"  STOPPED: {x['target']} ({x['reason']}); the user decides how to go on")
        for x in info["waiting"]:
            print(f"  waiting: {x['target']} ({x['for']}); its clock is stopped until `attempt {info['id']} {x['target']}`")
        for n, s in sorted(info["sprints"].items(), key=lambda kv: int(kv[0])):
            print(f"  sprint {n}: {s['status']}" + (f" by {s['by']}" if s["by"] else "") + (f" (run {s['run']})" if s["run"] > 1 else ""))
        if info["requests"]:
            counts: dict[str, int] = {}
            for r in info["requests"].values():
                counts[r["status"]] = counts.get(r["status"], 0) + 1
            blk = sum(1 for r in info["requests"].values() if r["blocker"] and r["status"] == "parked")
            print("  requests: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items()))
                  + (f" ({blk} blocker)" if blk else "") + f"; amendments: {info['amendments']}")
        for line in info["flagged_decisions"]:
            print(f"  WARNING: {line}")
        for line in info["approval_problems"]:
            print(f"  APPROVAL PROBLEM: {line}")
        if info["mode"] == "unsigned":
            print("  WARNING: decisions on this change are unsigned, so nothing proves who took them")
        if info["mode"] == "signed":
            sf = signers_file()
            if sf is None:
                print("  WARNING: decisions are signed, but no approver is registered (`approvers add`)")
            elif writable_by_me(sf) and not os.environ.get("SPECMAKER_ALLOWED_SIGNERS"):
                print(f"  note: {sf} is writable by this user, so a local agent could add a key; "
                      f"protect it (`approvers check`) and verify in CI")
        act = active_sprint(c)
        if act and freeze_on(ws):
            print(f"  freeze: sprint {act} active; new requests are parked until the boundary")
        print(f"  next: {info['next']}\n")
    return 0


def flagged_decisions(c: Change) -> list[str]:
    """Signed decisions that were taken with an AI agent around: a person may have been there, or not."""
    return [f"{x.name} was {x.said.verdict} from inside an agent process ({', '.join(x.said.agents)}); confirm it was {x.said.name}"
            for x in chain(c) if x.said and x.signed and x.said.agents]


def prepare_review(c: Change, wording_only: bool) -> int:
    """Keep the design as it is for this round, and list what changed for the reviewers (design 5.1)."""
    if wording_only and not (c.state["approval"] and lock_drift(c)):
        die("--wording-only is for an approved design whose text was edited")
    if c.state["approval"] and not wording_only and stage_of(c) != "answer":
        die("the design is approved: `amend` before it is changed, or --wording-only for a pure wording fix")
    rep = review_report(c)
    print(rep.render("design"))
    if not rep.ok:
        print("correct this first, so that the reviewers don't spend their time on it")
        return 1
    v, new = keep_version(c, wording_only)
    count = of_this_count(c, versions(c))
    print(f"round {v.round}{'' if new else ' (the design is unchanged)'}, version {v.fingerprint}: {len(v.changed)} item(s) to mark")
    print(f"list: {changes_file(c, v.round).relative_to(c.ws.project)}")
    for lens in needed_lenses(c, count):
        print(f"  reviewer {lens} -> reviews/{report_name(v.round, lens)}" + (" (gets only the design, not the list)" if lens == BLIND else ""))
    if len(count) > 3:
        print("two re-review rounds are over: the reviewers report only the marks and defects that the last edit caused; "
              "the user decides on anything else")
    if stage_of(c) == "ideate":
        print("the challenger argues against what sections 1 to 5 ask for; a finding is a Major at most, and the user decides")
    if not wording_only and "security" in lenses_of(c):
        print("security takes part, because of the preset, or of what section 6 says")
    return 0


def cmd_check(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    if a.prepare_review:
        if a.what != ["design"]:
            die(f"--prepare-review goes with `check {c.id} design`")
        return prepare_review(c, a.wording_only)
    if a.wording_only:
        die("--wording-only goes with --prepare-review")
    what = a.what or ["auto"]
    total = Report()
    runs: list[tuple[str, Report]] = []
    if "auto" in what or "all" in what:
        what = ["record"]
        if c.phase != "ideate" and COMPONENTS in load_master(ws).pages:
            what.append("system")
        if c.p("backlog.md").is_file() or PHASES.index(c.phase) >= PHASES.index("sprint"):
            what.append("backlog")
        for n in sorted(c.state["sprints"], key=int):
            what.append(f"sprint:{n}")
    for w in what:
        if w == "record":
            r = check_record(c)
            r.extend(check_unknowns(c, strict=False))
            r.extend(check_boundary_paths(c))
        elif w == "system":
            r = check_system(c)
        elif w == "design":
            r = design_report(c)
        elif w == "backlog":
            r, _ = check_backlog(c)
        elif w.startswith("sprint:"):
            if not w.split(":", 1)[1].isdigit():
                die(f"'{w}': use sprint:<number>, e.g. sprint:2")
            r = check_sprint(c, int(w.split(":", 1)[1]))
        else:
            die(f"unknown check '{w}' (record, system, design, backlog, sprint:N, all)")
        runs.append((w, r))
        total.extend(r)
    if a.json:
        print(json.dumps({w: {"ok": r.ok, "errors": r.errors, "warnings": r.warnings} for w, r in runs}, indent=2))
    else:
        for w, r in runs:
            print(r.render(w))
            if w.startswith("sprint:") and c.p("backlog.md").is_file():
                for label, cmd in stories_to_read(c, parse_backlog(read(c.p("backlog.md")))[0], int(w.split(":", 1)[1]),
                                                  deviated_files(c, int(w.split(":", 1)[1]))):
                    print(f"a person reads this code before signing, {label}: {cmd}")
    return 0 if total.ok else 1



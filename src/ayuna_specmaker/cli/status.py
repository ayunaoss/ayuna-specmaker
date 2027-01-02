"""Command: status."""

from __future__ import annotations

import argparse
import json
import os

from ..approvals.mode import mode_of
from ..approvals.signers import signers_file, writable_by_me
from ..approvals.statement import chain
from ..approvals.verify import check_approvals
from ..checks.lite import LITE_POINTS
from ..model.backlog import parse_backlog
from ..model.building import load_record
from ..model.design_files import lock_drift
from ..model.record import decisions, record_file
from ..model.roadmap import living_roadmap, milestone_of, roadmap_progress
from ..model.workspace import Change, Workspace, active_sprint
from ..sizing import overdue, sprint_capacity, stopped_work, waiting_work
from ..specs import delta_req_ids
from ..spikes import story_hours
from ..steps import next_step
from ..system.repositories import not_shared
from ..unknowns import unknowns_summary
from ..util import read


def cmd_status(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    ids = [a.id] if a.id else ws.change_ids()
    if not ids and a.json:
        print("[]")
        return 0
    if not ids:
        print("no active changes. Start one with `specmaker new <id>`.")
    progress = roadmap_progress(ws, living_roadmap(ws)[0])
    changes = [ws.change(cid) for cid in ids]
    payload = [change_info(c, progress) for c in changes]
    if a.json:
        print(json.dumps(payload if not a.id else payload[0], indent=2))
        return 0
    for c, info in zip(changes, payload, strict=True):
        print("\n".join([f"# {info['id']} - {info['title']}", *_about(info), *work_lines(info), *warnings(info)]))
        act = active_sprint(c)
        if act:
            print(f"  freeze: sprint {act} active; new requests are parked until the boundary")
        print(f"  next: {info['next']}\n")
    if why := not_shared(ws):
        print(why)
    if not a.id and (arch := sorted(p.name for p in ws.archive.iterdir() if p.is_dir()) if ws.archive.is_dir() else []):
        print(f"{len(arch)} archived: " + ", ".join(arch[-5:]) + (" ..." if len(arch) > 5 else ""))
    return 0


def change_info(c: Change, progress: list[dict]) -> dict:
    """Everything that `status` says about a change, as `--json` prints it."""
    files = {n: c.p(n).is_file() for n in (("backlog.md", "retro.md") if c.kind != "roadmap" else ())}
    files = {"record": record_file(c).is_file(), **files}
    info = {
        "id": c.id, "title": c.state["title"], "kind": c.kind, "track": c.track, "phase": c.phase,
        "artifacts": {**files, "requirements": len(delta_req_ids(c)),
                      "decisions": len(decisions(load_record(c))),
                      "reviews": sorted(p.name for p in c.p("reviews").glob("*.md")) if c.p("reviews").is_dir() else []},
        "approval": {k: c.state["approval"][k] for k in ("status", "by", "at", "source")} if c.state["approval"] else None,
        "lock_drift": lock_drift(c),
        "sprints": c.state["sprints"],
        "next": next_step(c),
        "mode": mode_of(c),
        "waiting_for_a_person": c.p("pending.json").is_file(),
        "flagged_decisions": flagged_decisions(c),
        "approval_problems": check_approvals(c).errors,
        "requests": {k: {k2: r[k2] for k2 in ("status", "blocker", "title")} for k, r in sorted(c.state["requests"].items())},
        "amendments": len(c.state["amendments"]),
        "last_event": (c.state["history"] or [{}])[-1],
    }
    if unk := unknowns_summary(c):
        info["unknowns"] = unk
    info["appetite"] = c.state["appetite"] if c.kind != "roadmap" else None
    ms = milestone_of(progress, c.feature)
    info["milestone"] = ({k: ms[k] for k in ("name", "archived", "total", "current")} if ms else None)
    return info | _backlog_info(c)


def _backlog_info(c: Change) -> dict:
    """The plan in figures, and the stories of the active sprint that are stopped or wait for someone."""
    act = active_sprint(c)
    sprint = c.state["sprints"][act] if act else None
    out: dict = {"stopped": [{"target": k, "reason": why} for k, why in (stopped_work(sprint) if sprint else [])], "waiting": []}
    if not c.p("backlog.md").is_file():
        return out
    text = read(c.p("backlog.md"))
    b, _ = parse_backlog(text)
    tasks = [t for s in b.stories.values() for t in s.tasks]
    out["backlog"] = {"stories": len(b.stories), "stories_done": sum(s.done for s in b.stories.values()),
                      "tasks": len(tasks), "tasks_done": sum(t[1] for t in tasks), "sprints_planned": len(b.plan),
                      "points": sum(s.points for s in b.stories.values()),
                      "points_done": sum(s.points for s in b.stories.values() if s.done),
                      "capacity": min(sprint_capacity(c, text)[0], LITE_POINTS if c.track == "lite" else 99)}
    if act and sprint:
        out["waiting"] = [{"target": k, "for": what} for k, what in waiting_work(sprint) if k in b.stories and not b.stories[k].done]
        still = [s.id for s in b.stories.values() if not s.done and s.id in b.plan.get(int(act), [])]
        out["stopped"] += [{"target": k, "reason": why} for k, why in overdue(sprint, still, story_hours(c))]
    return out


def _about(info: dict) -> list[str]:
    """The lines about the design."""
    kind, art = "" if info["kind"] == "code" else f"kind {info['kind']}, ", info["artifacts"]
    out = [f"  {kind}track {info['track']}, phase {info['phase'].upper()}, decisions: {info['mode']}",
           "  artifacts: " + ", ".join(
               [f"{k}{'' if v else ' (missing)'}" for k, v in art.items() if isinstance(v, bool)]
               + [f"{art['requirements']} requirement(s)", f"{art['decisions']} decision(s)", f"{len(art['reviews'])} review(s)"])]
    if ap := info["approval"]:
        out.append(f"  design: {ap['status']}" + (f" by {ap['by']}" if ap["by"] else " in chat, not signed yet") + f" at {ap['at']} ({ap['source']})")
    if ms := info["milestone"]:
        out.append(f"  milestone: {ms['name']} ({ms['archived']}/{ms['total']} archived" + (", current)" if ms["current"] else ")"))
    if info["lock_drift"]:
        out.append("  THE DESIGN CHANGED after it was approved: " + ", ".join(info["lock_drift"]))
    if u := info.get("unknowns"):
        classes = ", ".join(f"{v} {k}" for k, v in u["by_class"].items() if v)
        out.append(f"  unknowns: {u['registered']} registered" + (f" ({classes})" if classes else "")
                   + (f", {u['probes_answered']}/{u['probes']} probes answered" if u["probes"] else "")
                   + f"; escaped after the design: {u['escaped']}")
    return out


def work_lines(info: dict) -> list[str]:
    """The lines about the plan, the sprints and the requests."""
    out, bk = [], info.get("backlog")
    if bk:
        out.append(f"  backlog: {bk['stories_done']}/{bk['stories']} stories, {bk['tasks_done']}/{bk['tasks']} tasks, {bk['sprints_planned']} sprint(s) planned")
    if info["appetite"]:
        out.append(f"  appetite: at most {info['appetite']} sprint(s)" + (f", {bk['capacity']} points each" if bk else ""))
    out += [f"  STOPPED: {x['target']} ({x['reason']}); the user decides how to go on" for x in info["stopped"]]
    out += [f"  waiting: {x['target']} ({x['for']}); its clock is stopped until `attempt {info['id']} {x['target']}`" for x in info["waiting"]]
    out += [f"  sprint {n}: {s['status']}" + (f" by {s['by']}" if s["by"] else "") + (f" (run {s['run']})" if s["run"] > 1 else "")
            for n, s in sorted(info["sprints"].items(), key=lambda kv: int(kv[0]))]
    if info["requests"]:
        counts: dict[str, int] = {}
        for r in info["requests"].values():
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        blk = sum(1 for r in info["requests"].values() if r["blocker"] and r["status"] == "parked")
        out.append("  requests: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items()))
                   + (f" ({blk} blocker)" if blk else "") + f"; amendments: {info['amendments']}")
    return out


def warnings(info: dict) -> list[str]:
    """What is wrong with the decisions, or weakens them."""
    out = [f"  WARNING: {line}" for line in info["flagged_decisions"]]
    out += [f"  APPROVAL PROBLEM: {line}" for line in info["approval_problems"]]
    if info["mode"] == "unsigned":
        out.append("  WARNING: decisions on this change are unsigned, so nothing proves who took them")
    if info["mode"] == "signed":
        sf = signers_file()
        if sf is None:
            out.append("  WARNING: decisions are signed, but no approver is registered (`approvers add`)")
        elif writable_by_me(sf) and not os.environ.get("SPECMAKER_ALLOWED_SIGNERS"):
            out.append(f"  note: {sf} is writable by this user, so a local agent could add a key; "
                       f"protect it (`approvers check`) and verify in CI")
    return out


def flagged_decisions(c: Change) -> list[str]:
    """Signed decisions that were taken with an AI agent around: a person may have been there, or not."""
    return [f"{x.name} was {x.said.verdict} from inside an agent process ({', '.join(x.said.agents)}); confirm it was {x.said.name}"
            for x in chain(c) if x.said and x.signed and x.said.agents]

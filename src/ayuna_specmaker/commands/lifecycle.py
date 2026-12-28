"""Commands: new, list, status, check, set, phase, accredit."""

from __future__ import annotations

import argparse
import json
import os
import uuid

from ..approvals import (
    GATE_MODES,
    check_approvals,
    confirm_human,
    flagged_decisions,
    gate_cmdline,
    human_gate_mode,
    project_gate_mode,
    signers_file,
    writable_by_me,
)
from ..backlog import check_backlog, parse_backlog, plan_digest, plan_required, plan_with_verdict, stories_to_read
from ..checks.record import check_record
from ..documents import check_boundary_paths
from ..files import PLAN_GUARD, guarded, set_checkpoint
from ..git.compare import first_start
from ..git.states import NoComparison, Repo
from ..model.attempts import Attempt, attempts
from ..model.blocks import COMPONENTS, README
from ..model.design_files import design_digests, lock_drift
from ..model.header import refresh_head
from ..model.master import base_hashes, load_master
from ..model.oldrecords import drop_old
from ..model.record import decisions, load_record, record_path, split_record
from ..phases import (
    REQUIRED_LENSES,
    REVIEW_NAME_RE,
    check_review_reports,
    check_sprint,
    design_report,
    deviated_files,
    gate,
    next_step,
    review_lenses,
)
from ..requests import delta_req_hashes, reopen_affected_sprints
from ..roadmap import living_roadmap, milestone_of, roadmap_progress
from ..sizing import DEFAULT_APPETITE, overdue, sized, sprint_capacity, stopped_work, waiting_work, whole_number
from ..sizing import FLAG as SIZING
from ..specs import delta_req_ids, delta_scenarios
from ..system.check import check_system
from ..unknowns import FLAG as UNKNOWNS_FLAG
from ..unknowns import check_unknowns, unknowns_summary
from ..util import CHANGE_ID_RE, PHASES, STATE_FILE, TEMPLATES, TRACKS, VERSION, Report, die, digest, now, read
from ..workspace import Change, Workspace, active_sprint, append_ledger, freeze_on, git


def cmd_new(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    cid = a.id
    if not CHANGE_ID_RE.fullmatch(cid) or len(cid) > 64:
        die("change id must be kebab-case, at most 64 chars (e.g. add-sso-login)")
    appetite = DEFAULT_APPETITE[a.track] if a.appetite is None else a.appetite
    if appetite < 1:
        die("--appetite must be at least 1 sprint")
    last = None
    if a.again:
        of, last, cid = next_attempt(ws, cid)
    d = ws.changes / cid
    if d.exists():
        die(f"change '{cid}' already exists")
    used = next((a for found in attempts(ws).values() for a in found if a.id == cid), None)
    if used or record_path(ws, cid).exists():
        die(f"'{cid}' was used before, and an ID is used once: pick another one"
            + (f", or start the dropped feature again: `new {cid} --again`" if used and used.state in ("dropped", "old") else ""))
    if not (ws.design / README).is_file():
        die("docs/design/README.md is missing: run `specmaker init`")
    for sub in ("reviews", "sprints"):
        (d / sub).mkdir(parents=True)
    state = {
        "id": cid, "title": a.title or (of if last else cid).replace("-", " ").capitalize(), "track": a.track,
        "phase": "ideate" if a.track == "full" else "propose", "created": now(),
        "skip_specs": False, "accreditation": None, "sprints": {}, "history": [],
        "human_gates": project_gate_mode(ws),
        "change_uid": uuid.uuid4().hex,
        "specmaker": VERSION,
        UNKNOWNS_FLAG: True,
        PLAN_GUARD: True,
        SIZING: True, "appetite": appetite,
        **({"attempt_of": of} if last else {}),
        "start": starting_point(ws),
        **({"ideate_first": True} if a.track == "full" else {}),     # sections 6 to 8 wait until ideate is finished
    }
    (d / STATE_FILE).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    ch = Change(ws, d)
    ch.log("created", f"track={a.track}")
    f = record_path(ws, cid)
    f.parent.mkdir(parents=True, exist_ok=True)
    body = split_record(read(TEMPLATES / f"record-{a.track}.md"))[1]
    f.write_text(f"# {cid}\n\n{body}", encoding="utf-8")
    save_with_head(ch)
    if last and last.state == "old":
        drop_old(ws, last.id, f"started again as {cid}", cid)
    print(f"created {d.relative_to(ws.project)}/ (track={a.track}, phase={ch.phase})\n"
          f"record: {f.relative_to(ws.project)}")
    print(f"appetite: at most {appetite} sprint(s)" + (" (the default)" if a.appetite is None else "")
          + f"; agree it with the user before the design is approved (`set {cid} appetite <sprints>`)")
    return 0


def next_attempt(ws: Workspace, name: str) -> tuple[str, Attempt, str]:
    """(feature, its last attempt, the new ID) for a dropped feature, or one never built in a former workspace, that is started again."""
    found = attempts(ws)
    feature = next((f for f, tries in found.items() if f == name or any(x.id == name for x in tries)), None)
    if not feature:
        die(f"'{name}' was never started: `new {name}`")
    last = found[feature][-1]
    if last.state not in ("dropped", "old"):
        die(f"'{last.id}' is {last.state}; only a dropped feature is started again")
    n = 1 + max([1, *(x.number for x in found[feature] if x.id != feature)])
    while record_path(ws, f"{feature}-{n}").exists() or (ws.changes / f"{feature}-{n}").exists():
        n += 1
    return feature, last, f"{feature}-{n}"


def save_with_head(c: Change) -> None:
    """Save the state, and show it in the header of the record."""
    ms = milestone_of(roadmap_progress(c.ws, living_roadmap(c.ws)[0]), c.feature)
    c.state["epic"] = ms["name"] if ms else None
    c.save()
    refresh_head(c)


def cmd_list(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    ids = ws.change_ids()
    if a.json:
        print(json.dumps([{"id": i, "phase": ws.change(i).phase, "track": ws.change(i).track} for i in ids], indent=2))
        return 0
    if not ids:
        print("no active changes")
    for i in ids:
        c = ws.change(i)
        print(f"{i:40s} {c.phase:9s} {c.track:5s} {c.state.get('title', '')}")
    arch = sorted(p.name for p in ws.archive.iterdir() if p.is_dir()) if ws.archive.is_dir() else []
    if arch and not a.json:
        print(f"\n{len(arch)} archived: " + ", ".join(arch[-5:]) + (" ..." if len(arch) > 5 else ""))
    return 0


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
        files = {n: c.p(n).is_file() for n in ("accreditation.md", "backlog.md", "retro.md")}
        files = {"record": record_path(ws, c.id).is_file(), **files}
        info = {
            "id": c.id, "title": c.state.get("title"), "track": c.track, "phase": c.phase,
            "artifacts": {**files, "requirements": len(delta_req_ids(c)),
                          "decisions": len(decisions(load_record(c))),
                          "reviews": sorted(p.name for p in c.p("reviews").glob("*.md")) if c.p("reviews").is_dir() else []},
            "accreditation": {k: v for k, v in (c.state.get("accreditation") or {}).items() if k not in ("lock", "base")} or None,
            "lock_drift": lock_drift(c),
            "sprints": c.state.get("sprints", {}),
            "next": next_step(c).replace("<id>", c.id),
            "human_gates": human_gate_mode(ws, c),
            "flagged_decisions": flagged_decisions(c),
            "approval_problems": check_approvals(c).errors,
            "requests": {k: {"status": r.get("status"), "blocker": r.get("blocker"), "title": r.get("title")}
                         for k, r in sorted((c.state.get("requests") or {}).items()) if isinstance(r, dict)},
            "amendments": len(c.state.get("amendments", [])),
            "last_event": (c.state.get("history") or [{}])[-1],
        }
        unk = unknowns_summary(c)
        if unk:
            info["unknowns"] = unk
        if sized(c):
            info["appetite"] = c.state.get("appetite")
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
            if sized(c) and act:
                info["waiting"] = [{"target": k, "for": what} for k, what in waiting_work(c.state["sprints"][act])
                                   if k in b.stories and not b.stories[k].done]
                info["stopped"] += [{"target": k, "reason": why} for k, why in overdue(
                    ws, c.state["sprints"][act], [s.id for s in b.stories.values() if not s.done and s.id in b.plan.get(int(act), [])])]
            if sized(c):
                info["backlog"]["capacity"] = sprint_capacity(c, read(c.p("backlog.md")))[0]
        payload.append(info)
    if a.json:
        print(json.dumps(payload if not a.id else payload[0], indent=2))
        return 0
    for info in payload:
        print(f"# {info['id']} - {info['title']}")
        print(f"  track {info['track']}, phase {info['phase'].upper()}, human gates: {info['human_gates']}")
        art = info["artifacts"]
        print("  artifacts: " + ", ".join(
            [f"{k}{'' if v else ' (missing)'}" for k, v in art.items() if isinstance(v, bool)]
            + [f"{art['requirements']} requirement(s)", f"{art['decisions']} decision(s)", f"{len(art['reviews'])} review(s)"]))
        if info["accreditation"]:
            acc = info["accreditation"]
            print(f"  accreditation: {acc.get('verdict')} by {acc.get('by')} at {acc.get('at')}"
                  + (f" (via {acc['via']})" if acc.get("via") else ""))
        if info["milestone"]:
            ms = info["milestone"]
            print(f"  milestone: {ms['name']} ({ms['archived']}/{ms['total']} archived"
                  + (", current)" if ms["current"] else ")"))
        if info["lock_drift"]:
            print("  LOCK BROKEN - design changed after accreditation: " + ", ".join(info["lock_drift"]))
        if "unknowns" in info:
            u = info["unknowns"]
            classes = ", ".join(f"{v} {k}" for k, v in u["by_class"].items() if v)
            print(f"  unknowns: {u['registered']} registered" + (f" ({classes})" if classes else "")
                  + (f", {u['probes_answered']}/{u['probes']} probes answered" if u["probes"] else "")
                  + f"; escaped after the design: {u['escaped']}")
        if "backlog" in info:
            bk = info["backlog"]
            print(f"  backlog: {bk['stories_done']}/{bk['stories']} stories, {bk['tasks_done']}/{bk['tasks']} tasks, {bk['sprints_planned']} sprint(s) planned")
        if info.get("appetite"):
            print(f"  appetite: at most {info['appetite']} sprint(s)"
                  + (f", {info['backlog']['capacity']} points each" if "backlog" in info else ""))
        for x in info["stopped"]:
            print(f"  STOPPED: {x['target']} ({x['reason']}); the user decides how to go on")
        for x in info["waiting"]:
            print(f"  waiting: {x['target']} ({x['for']}); its clock is stopped until `attempt {info['id']} {x['target']}`")
        for n, s in sorted(info["sprints"].items(), key=lambda kv: int(kv[0])):
            print(f"  sprint {n}: {s.get('status')}" + (f" by {s.get('by')}" if s.get("by") and s.get("status") == "signed-off" else ""))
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
        if info["human_gates"] == "signed":
            sf = signers_file()
            if sf is None:
                print("  WARNING: human gates are 'signed' but no allowed signers file exists (`approvers add`)")
            elif writable_by_me(sf) and not os.environ.get("SPECMAKER_ALLOWED_SIGNERS"):
                print(f"  note: {sf} is writable by this user, so a local agent could add a key; "
                      f"protect it (`approvers check`) and verify in CI")
        act = active_sprint(c)
        if act and freeze_on(ws):
            print(f"  freeze: sprint {act} active; new requests are parked until the boundary")
        print(f"  next: {info['next']}\n")
    return 0


def cmd_check(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    what = a.what or ["auto"]
    total = Report()
    runs: list[tuple[str, Report]] = []
    if "auto" in what or "all" in what:
        what = ["record"]
        if c.phase != "ideate" and COMPONENTS in load_master(ws).pages:
            what.append("system")
        if c.p("backlog.md").is_file() or PHASES.index(c.phase) >= PHASES.index("sprint"):
            what.append("backlog")
        for n in sorted(c.state.get("sprints", {}), key=int):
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
            r = check_sprint(c, int(w.split(":", 1)[1]), for_signoff=False)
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
                    print(f"a person reads this code before sign-off, {label}: {cmd}")
    return 0 if total.ok else 1


def cmd_set(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    if a.key in ("skip_specs", "docs_only"):
        if a.key == "docs_only" and c.state.get("accreditation"):
            die("set docs_only before accreditation, so reviewers know nothing will be built")
        c.state[a.key] = a.value.lower() in ("1", "true", "yes")
    elif a.key == "human_gates":
        if a.value not in GATE_MODES:
            die("human_gates must be signed, terminal or chat")
        cur = human_gate_mode(ws, c)
        if GATE_MODES.index(a.value) < GATE_MODES.index(cur):
            by, via, ctx = confirm_human(ws, f"LOOSEN human gates of change '{c.id}' from {cur} to {a.value}", a.by,
                                         gate_cmdline(ws, "set", c.id, "human_gates", a.value), c,
                                         {"action": "set-human-gates", "from": cur, "value": a.value})
            append_ledger(c, "decision", f"human gates loosened from {cur} to {a.value} by {by} (via {via})")
            c.state.setdefault("gate_changes", []).append({"from": cur, "value": a.value, "by": by, "via": via,
                                                           "at": now(), "context": ctx})
        c.state["human_gates"] = a.value
    elif a.key == "appetite":
        new, cur = whole_number(a.value), c.state.get("appetite")
        if new is None or a.value.strip() != str(new):
            die("appetite is a whole number of sprints, at least 1")
        if not sized(c):
            die("this change was created before appetites existed; it keeps the checks it started with")
        acc = c.state.get("accreditation") or {}
        if new == cur:
            print(f"{a.id}: appetite is already {new}")
            return 0
        if acc.get("lock"):   # it was approved with the design
            by, via, ctx = confirm_human(ws, f"change the appetite of '{c.id}' from {cur} to {new} sprint(s)", a.by,
                                         gate_cmdline(ws, "set", c.id, "appetite", str(new)), c,
                                         {"action": "set-appetite", "from": cur, "value": new, "round": acc.get("round")})
            append_ledger(c, "decision", f"appetite changed from {cur} to {new} sprint(s) by {by} (via {via})")
            c.state.setdefault("appetite_changes", []).append({"from": cur, "value": new, "round": acc.get("round"),
                                                               "by": by, "via": via, "at": now(), "context": ctx})
        c.state["appetite"] = new
    elif a.key == "depends_on":
        deps = [x.strip() for x in a.value.split(",") if x.strip()]
        for d in deps:
            if d == c.id:
                die("a change cannot depend on itself")
        c.state["depends_on"] = deps
    elif a.key == "title":
        c.state["title"] = a.value
    elif a.key == "track":
        if a.value not in TRACKS:
            die("track must be full or lite")
        if c.state.get("accreditation"):
            die("cannot change track after accreditation")
        if sized(c) and c.state.get("appetite") == DEFAULT_APPETITE[c.track]:   # still the old track's default
            c.state["appetite"] = DEFAULT_APPETITE[a.value]
            print(f"appetite: now {c.state['appetite']} sprint(s), the {a.value} track's default; "
                  f"`set {c.id} appetite <sprints>` changes it")
        c.state["track"] = a.value
        # the phase follows the track: the full track opens with ideate, the lite track has none. What is
        # written stays, and is reviewed again
        to = ("ideate" if a.value == "full" and c.phase in ("propose", "accredit") and not c.state.get("ideate_done")
              else "propose" if a.value == "lite" and c.phase == "ideate" else None)
        if to:
            c.log("phase", f"{c.phase} -> {to} (track {a.value})")
            print(f"{a.id}: phase {c.phase} -> {to}, because the {a.value} track "
                  + ("opens with sections 1 to 5 (skill: specmaker-ideate)" if to == "ideate" else "has no ideate phase"))
            c.state["phase"] = to
        c.state.pop("ideate_first", None)
    else:
        die("settable keys: skip_specs, docs_only, title, track, depends_on, human_gates, appetite")
    c.log("set", f"{a.key}={a.value}")
    save_with_head(c)
    print(f"{a.id}: {a.key} = {a.value}")
    return 0


def cmd_phase(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    rep = gate(c, a.target)
    print(rep.render(f"gate {c.phase} -> {a.target}"))
    if not rep.ok:
        return 1
    prev = c.phase
    c.state["phase"] = a.target
    if prev == "ideate":
        c.state["ideate_done"] = True
        c.state.pop("ideate_first", None)
    c.log("phase", f"{prev} -> {a.target}")
    c.save()
    print(f"{c.id}: phase {prev} -> {a.target}\nnext: {next_step(c).replace('<id>', c.id)}")
    return 0


def cmd_accredit(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    if c.phase != "accredit":
        die(f"change is in phase '{c.phase}'; accreditation happens in phase 'accredit'")
    rep = design_report(c)
    lenses = review_lenses(c)
    for lens in REQUIRED_LENSES[c.track]:
        if lens not in lenses:
            rep.err("reviews/", f"no review report for lens '{lens}' (reviews/accredit-r<N>-{lens}.md)")
    rep.extend(check_review_reports(c, a.verdict))
    amends = c.state.get("amendments", [])
    last = amends[-1] if amends else None
    if last and c.state.get("accreditation") is None:
        if last.get("wording_only"):
            before_ids = set(last.get("scenario_ids_before", []))
            now_ids = set(delta_scenarios(c)) | set(delta_req_ids(c))
            if before_ids and before_ids != now_ids:
                rep.err("wording-only", "requirement or scenario IDs changed, so this is not a wording-only "
                        "amendment: `amend` again without --wording-only")
        else:
            prior = set(last.get("prior_reviews", []))
            fresh = {f.name for f in c.p("reviews").glob("accredit-r*-*.md")} - prior if c.p("reviews").is_dir() else set()
            for lens in REQUIRED_LENSES[c.track]:
                if not any(REVIEW_NAME_RE.match(f) and REVIEW_NAME_RE.match(f).group(2) == lens for f in fresh):
                    rep.err("reviews/", f"the design was amended: lens '{lens}' needs a new report written after "
                            f"the amendment (next round: reviews/accredit-r<N+1>-{lens}.md)")
    if not c.p("accreditation.md").is_file():
        rep.err("accreditation.md", "missing; write the accreditation record before recording a verdict")
    if a.with_plan and a.verdict == "rejected":
        die("a rejected design has no plan to approve; drop --with-plan")
    if a.with_plan and a.verdict == "conditional":
        die("a conditional verdict's conditions must become stories first: record the verdict without --with-plan, "
            "add the condition stories in scrum, then `approve-plan`")
    if a.with_plan and c.state.get("docs_only"):
        die("a docs-only change has no backlog to approve; drop --with-plan")
    # the setting applies where a plan approval is due anyway, and not to a conditional verdict (see above)
    with_plan = a.with_plan or (a.verdict == "approved" and plan_with_verdict(c) and plan_required(c)
                                and not c.state.get("docs_only"))
    plan = None
    if with_plan:
        brep, b = check_backlog(c)
        for e in brep.errors:
            rep.err("plan", e + " (the plan is approved with this verdict: fix backlog.md first)")
        rep.warnings += brep.warnings
        if b is not None and brep.ok:
            plan = {"backlog_digest": plan_digest(c), "sprints": {str(n): ids for n, ids in sorted(b.plan.items())},
                    "stories": len(b.stories), "epics": len(b.epics), "features": len(b.features)}
    if a.verdict != "rejected":
        print(rep.render("accreditation preconditions"))
        if not rep.ok:
            return 1
    if a.verdict == "conditional" and not a.condition:
        die("a conditional verdict needs at least one --condition")
    parts = ["accredit", c.id, "--verdict", a.verdict] + [x for cond in (a.condition or []) for x in ("--condition", cond)]
    lock = design_digests(c) if a.verdict in ("approved", "conditional") else None
    rnd = len(c.state.get("amendments", []))
    head = git(ws, "rev-parse", "HEAD")
    base, req_hashes = (base_hashes(c), delta_req_hashes(c)) if lock is not None else (None, None)
    payload = {"action": "accredit", "verdict": a.verdict, "conditions": a.condition or [],
               "lock_digest": digest(lock) if lock is not None else None, "round": rnd, "head": head}
    if guarded(c):
        payload["plan_guard"] = True
    if sized(c):
        payload["appetite"] = c.state.get("appetite")
    if lock is not None:
        payload.update(base_digest=digest(base), req_digest=digest(req_hashes))
    if plan is not None:
        payload.update(plan)
        parts.append("--with-plan")
    what = f"record verdict '{a.verdict.upper()}' for design of change '{c.id}'" + (
        f", and approve its plan: {plan['stories']} stories in {len(plan['sprints'])} sprint(s)" if plan else "")
    if sized(c) and lock is not None and not c.state.get("docs_only"):
        what += f", with an appetite of at most {c.state.get('appetite')} sprint(s)"
    by, via, ctx = confirm_human(ws, what, a.by,
                                 gate_cmdline(ws, *parts), c, payload)
    rec = {"verdict": a.verdict, "by": by, "via": via, "at": now(), "conditions": a.condition or [], "round": rnd,
           "head": head, "context": ctx, **({"appetite": c.state.get("appetite")} if sized(c) else {})}
    if lock is not None:
        rec["start"] = starting_point(ws)
        rec["lock"] = lock
        rec["base"] = base
        rec["req_hashes"] = req_hashes
    c.state["accreditation"] = rec
    if lock is not None:
        set_checkpoint(c, "design approval")
    if plan is not None:
        c.state.setdefault("plan_approvals", []).append(
            {"backlog_digest": plan["backlog_digest"], "sprints": plan["sprints"], "by": by, "via": via, "at": rec["at"],
             "context": ctx, "with_accreditation": True})
        append_ledger(c, "decision", f"plan approved with the design verdict by {by} (via {via}): {plan['stories']} "
                                     f"stories in {len(plan['sprints'])} sprint(s)")
    reopened: list[str] = []
    if "lock" in rec:
        reopened = reopen_affected_sprints(c, rec)
        for cr in c.state.get("requests", {}).values():
            if cr.get("status") == "applying":
                cr["status"] = "applied"
                cr["applied_at"] = rec["at"]
    c.log("accredit", f"{a.verdict} by {by} (via {via})")
    save_with_head(c)
    print(f"{c.id}: verdict {a.verdict.upper()} recorded for {by} (via {via})")
    if "lock" in rec:
        print(f"locked {len(rec['lock'])} design file(s). Any later edit breaks the lock and requires `amend`.")
    if plan is not None:
        print(f"plan approved in the same decision: {plan['stories']} stories in {len(plan['sprints'])} sprint(s). "
              f"A later change to backlog.md needs `approve-plan`.")
    for line in reopened:
        print(line)
    return 0


def starting_point(ws: Workspace) -> dict | None:
    """Where the code stood when the design was approved: what dropping the change goes back to."""
    try:
        start = first_start(Repo(ws))
    except NoComparison:
        return None
    return {"commit": start.commit, "on_main": start.on_main}

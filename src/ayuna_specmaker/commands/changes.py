"""Commands: amend, cr, impact, rewind."""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path

from ..approvals import CR_DEFAULT_CLASS, CR_OUTCOME_STATUS, confirm_human, gate_cmdline
from ..backlog import TASK_RE, parse_backlog
from ..files import set_checkpoint, ws_rel
from ..model.header import refresh_head
from ..requests import delta_req_hashes, impact_report
from ..specs import delta_req_ids, delta_scenarios
from ..util import TEMPLATES, die, digest, now, read, today
from ..workspace import MASTER_PATHS, Workspace, active_sprint, append_ledger, freeze_on, git, git_z, project_setting


def cmd_amend(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    if c.phase in ("ideate", "propose", "archived"):
        die(f"nothing to amend in phase '{c.phase}'")
    if a.to == "ideate" and c.track != "full":
        die("a lite change has no ideate phase; amend to 'propose'")
    crs = [x.strip().upper() for x in (a.cr or "").split(",") if x.strip()]
    reqs = c.state.get("requests", {})
    for cid in crs:
        r = reqs.get(cid)
        if not r:
            die(f"unknown request {cid} (record it with `cr add`)")
        if r.get("status") != "amend":
            die(f"{cid} is '{r.get('status')}'; only requests decided as 'amend' can drive an amendment (`cr decide`)")
    act = active_sprint(c)
    if a.wording_only and crs:
        die("--wording-only amendments do not apply change requests; amend for the requests separately")
    if c.phase in ("scrum", "sprint", "retro") and not crs and not a.wording_only:
        die("after the plan exists, an amendment must name the change request(s) it applies: --cr CR-001[,CR-002] "
            "(or --wording-only for a meaning-neutral wording fix)")
    if act and freeze_on(ws):
        non_blockers = [cid for cid in crs if not reqs[cid].get("blocker")]
        if non_blockers:
            die(f"sprint {act} is active and the sprint freeze is on: only blocker requests may amend mid-sprint "
                f"({', '.join(non_blockers)} must wait for the sprint boundary). Sign off or rewind the sprint first.")
    raw_budget = project_setting(ws, "Max amendments per change")
    bm = re.match(r"\D*(\d+)", raw_budget or "")
    if raw_budget and not bm:
        print(f"warning: cannot read 'Max amendments per change: {raw_budget}' in project.md; no budget applied",
              file=sys.stderr)
    budget = int(bm.group(1)) if bm else None
    done = len([x for x in c.state.get("amendments", []) if not x.get("wording_only")])
    over = budget is not None and done >= budget and not a.wording_only
    if over and not a.over_budget:
        die(f"amendment budget reached ({done}/{budget}, project.md). Repeated amendments mean the design no longer "
            f"fits; consider closing this change and starting a new one from ideate. To proceed anyway, a person "
            f"approves it: --over-budget \"<reason>\".")
    gate_parts = ["amend", c.id, "--reason", a.reason, "--to", a.to] + (["--cr", a.cr] if a.cr else []) + \
        (["--over-budget", a.over_budget] if a.over_budget else []) + (["--wording-only"] if a.wording_only else [])
    approved = None
    if over or a.wording_only:
        what = ("exceed the amendment budget" if over else "amend WITHOUT reopening sprints (wording only)")
        by, via, ctx = confirm_human(ws, f"{what} for change '{c.id}': {a.reason}", a.by, gate_cmdline(ws, *gate_parts), c,
                                     {"action": "amend", "reason": a.reason, "crs": crs,
                                      "wording_only": bool(a.wording_only), "over_budget": a.over_budget,
                                      "index": len(c.state.get("amendments", [])),
                                      "req_digest": digest(delta_req_hashes(c))})
        approved = {"by": by, "via": via, "context": ctx}
    prev = c.phase
    old = c.state.get("accreditation")
    if old:
        c.state.setdefault("superseded_accreditations", []).append(old)
    c.state["accreditation"] = None
    for s in c.state.get("sprints", {}).values():
        if s.get("status") == "active":
            s["status"] = "interrupted"
    for cid in crs:
        reqs[cid]["status"] = "applying"
    c.state.setdefault("amendments", []).append(
        {"at": now(), "from": prev, "to": a.to, "reason": a.reason, "crs": crs,
         "req_hashes_before": delta_req_hashes(c),
         "scenario_ids_before": sorted(set(delta_scenarios(c)) | set(delta_req_ids(c))),
         "prior_reviews": sorted(f.name for f in c.p("reviews").glob("accredit-r*-*.md")) if c.p("reviews").is_dir() else [],
         **({"wording_only": True} if a.wording_only else {}),
         **({"approved": approved} if approved else {}),
         **({"over_budget": a.over_budget} if a.over_budget else {})})
    c.state["phase"] = a.to
    refresh_head(c)
    c.log("amend", f"from {prev} to {a.to}: {a.reason}" + (f" [{', '.join(crs)}]" if crs else ""))
    c.save()
    print(f"{c.id}: reopened design ({prev} -> {a.to})" + (f" for {', '.join(crs)}" if crs else "")
          + ". Re-accreditation is required; signed-off sprints affected by the change reopen when it is re-approved.")
    return 0


def cmd_cr(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    reqs = c.state.setdefault("requests", {})
    if a.cr_action == "add":
        n = len(reqs) + 1
        cid = f"CR-{n:03d}"
        act = active_sprint(c)
        reqs[cid] = {"title": a.title, "requested_by": a.by, "reason": a.reason or "", "blocker": bool(a.blocker),
                     "received": now(), "phase": c.phase, "sprint": act, "status": "parked"}
        f = c.p(f"requests/{cid}.md")
        f.parent.mkdir(parents=True, exist_ok=True)
        tpl = TEMPLATES / "change-request.md"
        text = read(tpl) if tpl.is_file() else "# {cr}: {title}\n"
        f.write_text(text.replace("{cr}", cid).replace("{title}", a.title).replace("{by}", a.by)
                     .replace("{received}", today()).replace("{phase}", c.phase + (f", sprint {act} active" if act else ""))
                     .replace("{blocker}", "yes" if a.blocker else "no").replace("{reason}", a.reason or ""),
                     encoding="utf-8")
        c.log("cr-add", f"{cid} {'BLOCKER ' if a.blocker else ''}{a.title}")
        c.save()
        print(f"{cid} recorded as PARKED{' (blocker)' if a.blocker else ''}: {c.rel(f)}")
        if act and freeze_on(ws) and not a.blocker:
            print(f"sprint {act} is active and frozen: this request waits for the sprint boundary. Keep building.")
        elif a.blocker:
            print("blocker: triage it now (impact analysis, then `cr decide`).")
        return 0
    if a.cr_action == "list":
        rows = sorted(reqs.items())
        if a.json:
            print(json.dumps(dict(rows), indent=2))
            return 0
        if not rows:
            print("no change requests")
        for cid, r in rows:
            print(f"{cid}  {r['status']:9s} {'BLOCKER ' if r.get('blocker') else ''}{r['title']}  "
                  f"(by {r.get('requested_by')}, {r.get('received', '')[:10]})")
        return 0
    # decide
    ids = [x.upper() for x in a.crs]
    if not ids:
        die("name the request(s) to decide, e.g. `cr decide <id> CR-001 CR-002 --outcome reject --reason ...`")
    for cid in ids:
        r = reqs.get(cid)
        if not r:
            die(f"unknown request {cid}")
        if r["status"] != "parked":
            die(f"{cid} is already '{r['status']}'")
    act = active_sprint(c)
    if act and freeze_on(ws) and a.outcome in ("backlog", "amend"):
        frozen = [cid for cid in ids if not reqs[cid].get("blocker")]
        if frozen:
            die(f"sprint {act} is active and the sprint freeze is on: {', '.join(frozen)} can only be rejected or "
                f"deferred now. Accepting it into the backlog or design waits for the sprint boundary, when all "
                f"parked requests are triaged together.")
    if not a.reason:
        die("--reason is required: record why, so the decision survives the conversation")
    parts = ["cr", "decide", c.id, *ids, "--outcome", a.outcome, "--reason", a.reason] + \
            (["--class", str(a.cls)] if a.cls is not None else [])
    pre_lock = c.phase in ("ideate", "propose") or (c.phase == "accredit" and not (c.state.get("accreditation") or {}).get("lock"))
    cls = a.cls if a.cls is not None else CR_DEFAULT_CLASS.get(a.outcome)
    payload = {"action": "cr-decide", "requests": ids, "outcome": a.outcome, "reason": a.reason, "class": cls,
               "pre_lock": pre_lock}
    by, via, ctx = confirm_human(ws, f"decide {', '.join(ids)} as '{a.outcome.upper()}' for change '{c.id}'", a.by,
                                 gate_cmdline(ws, *parts), c, payload)
    status = CR_OUTCOME_STATUS[a.outcome]
    if a.outcome == "amend" and pre_lock:
        status = "applied"  # design is not locked yet: edit it directly, no amendment needed
    for cid in ids:
        reqs[cid].update({"status": status, "class": cls,
                          "decision": {"outcome": a.outcome, "reason": a.reason, "class": cls, "pre_lock": pre_lock,
                                       "by": by, "via": via, "at": now(), "context": ctx}})
        append_ledger(c, "decision", f"{cid} {a.outcome.upper()}: {a.reason}", ref=f"requests/{cid}.md")
    c.log("cr-decide", f"{', '.join(ids)} -> {a.outcome} by {by} (via {via})")
    c.save()
    print(f"{', '.join(ids)}: {status} (decided by {by}, via {via})")
    hints = {"defer": "start a separate change for it when the time comes: `new <change-id>`",
             "backlog": "add or adjust stories in backlog.md, then `check <id> backlog`",
             "amend": ("design not locked yet: edit the record directly" if pre_lock else
                       "run `impact`, optionally `rewind`, then `amend <id> --cr " + ",".join(ids) + " --to ideate|propose`")}
    if a.outcome in hints:
        print("next: " + hints[a.outcome].replace("<id>", c.id))
    return 0


def cmd_impact(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    reqs_arg = [x.strip().upper() for x in (a.reqs or "").split(",") if x.strip()] or None
    md = impact_report(c, reqs_arg)
    if a.out:
        out = Path(a.out)
        out = out if out.is_absolute() else c.dir / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        print(f"wrote {out}")
    else:
        print(md)
    return 0


def cmd_rewind(a: argparse.Namespace) -> int:
    """Discard implementation work (never specmaker/ or the master design) after taking a backup, as a normal new commit."""
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    if git(ws, "rev-parse", "--is-inside-work-tree") != "true":
        die("rewind needs a git repository")
    sprints = c.state.get("sprints", {})
    to = a.to
    n: int | None = None
    if to == "sprint":
        act = active_sprint(c)
        started = [int(k) for k, s in sprints.items() if s.get("base_sha")]
        n = int(act) if act else (max(started) if started else None)
    elif to == "change":
        started = [int(k) for k, s in sprints.items() if s.get("base_sha")]
        n = min(started) if started else None
    elif to.startswith("sprint:") and to[7:].isdigit():
        n = int(to[7:])
    elif to != "head":
        die("--to must be head, sprint, sprint:N or change")
    if to != "head" and (n is None or not sprints.get(str(n), {}).get("base_sha")):
        die(f"no recorded git base for that sprint ({to}); nothing to rewind to")
    wsr = ws_rel(ws)
    keep = [f":(exclude){wsr}", *(f":(exclude,glob){p}" for p in MASTER_PATHS)]
    spec = ["--", ".", *keep]
    prefix = git(ws, "rev-parse", "--show-prefix") or ""
    dirty = []
    fields = git_z(ws, "status", "--porcelain=v1", "-z", "--untracked-files=all", *spec) or []
    i = 0
    while i < len(fields):
        entry = fields[i]
        path = entry[3:]
        if entry[:2].strip().startswith(("R", "C")):
            i += 1  # renames/copies carry the source path as the next field
        dirty.append(path[len(prefix):] if prefix and path.startswith(prefix) else path)
        i += 1
    base = sprints[str(n)]["base_sha"] if n else None
    committed: list[tuple[str, str]] = []
    if base:
        fields = git_z(ws, "diff", "--name-status", "--no-renames", "-z", "--relative", base, "HEAD", *spec)
        if fields is None:
            die("git diff against the sprint base failed; nothing was changed")
        committed = [(fields[k], fields[k + 1]) for k in range(0, len(fields) - 1, 2)]
    if not dirty and not committed:
        print("nothing to discard: the working tree already matches the rewind point (outside specmaker/ and docs/design/)")
        return 0
    label = "uncommitted work" if to == "head" else f"all work since sprint {n} started ({base[:10]})"
    print(f"REWIND {c.id}: discards {label}")
    for f in (dirty + [p for _, p in committed])[:40]:
        print(f"  {f}")
    parts = ["rewind", c.id, "--to", to] + (["--cr", a.cr] if a.cr else [])
    # everything that can stop the rewind is checked before a person approves (and signs) it
    if git(ws, "rev-parse", "--verify", "-q", "HEAD") is None:
        die("rewind needs at least one commit to back up; commit first")
    if committed and git(ws, "var", "GIT_COMMITTER_IDENT") is None:
        die("git has no committer identity (user.name, user.email); set it first, nothing was changed")
    tag = f"specmaker-backup/{c.id}/{_dt.datetime.now().strftime('%Y%m%d-%H%M%S')}"
    if git(ws, "check-ref-format", "--branch", tag) is None or git(ws, "rev-parse", "--verify", "-q", tag) is not None:
        die(f"cannot create backup branch {tag}; try again in a second, nothing was changed")
    rw_base = base or git(ws, "rev-parse", "HEAD")
    payload = {"action": "rewind", "to": to, "sprint": n, "base": rw_base}
    by, via, ctx = confirm_human(ws, f"DISCARD {label} for change '{c.id}' (a backup branch and stash are kept)",
                                 a.by, gate_cmdline(ws, *parts), c, payload)
    if git(ws, "branch", tag, "HEAD") is None:
        die("could not create the backup branch; nothing was changed")
    if dirty and git(ws, "stash", "push", "--include-untracked", "-m", tag, *spec) is None:
        die(f"could not stash uncommitted work; backup branch {tag} exists, nothing else changed")
    paths, failed = [], []
    for st, path in committed:
        if git(ws, "cat-file", "-e", f"{base}:./{path}") is not None:
            ok = git(ws, "checkout", base, "--", path) is not None
        else:
            ok = git(ws, "rm", "-q", "-f", "--", path) is not None
        (paths if ok else failed).append(path)
    committed_ok = True
    if paths and not failed:
        msg = f"specmaker: rewind {c.id} to start of sprint {n} (backup: {tag})"
        committed_ok = git(ws, "commit", "-q", "-m", msg, "--", *paths) is not None
    if failed or not committed_ok:
        # undo our partial restore so the tree is exactly as it was after the backup
        for path in paths:
            git(ws, "reset", "-q", "HEAD", "--", path)
            git(ws, "checkout", "HEAD", "--", path)
        problem = (f"could not restore: {', '.join(failed)}" if failed else "the rewind commit failed (check git user.name/email)")
        die(f"{problem}. Committed code is unchanged. Backup branch {tag}"
            + ("; uncommitted work was stashed: run `git stash pop` to get it back" if dirty else ""))
    rewound = []
    if n is not None:
        b = parse_backlog(read(c.p("backlog.md")))[0] if c.p("backlog.md").is_file() else None
        untick = set()
        for k, s in sprints.items():
            if int(k) >= n and s.get("status") in ("active", "signed-off", "interrupted", "reopened"):
                s.setdefault("history", []).append({kk: vv for kk, vv in s.items() if kk != "history"})
                for kk in ("by", "via", "at", "context", "accepted_gaps", "deviations", "accepted_findings", "code_read"):
                    s.pop(kk, None)  # the signed sign-off lives on in history only
                s.update({"status": "rewound", "rewound_at": now(), "backup": tag})
                rewound.append(k)
                if b:
                    for sid in s.get("stories", b.plan.get(int(k), [])):
                        if sid in b.stories:
                            untick |= {t[0] for t in b.stories[sid].tasks}
        if untick and c.p("backlog.md").is_file():
            lines = read(c.p("backlog.md")).splitlines(keepends=True)
            for i, ln in enumerate(lines):
                m = TASK_RE.match(ln)
                if m and m.group(2) in untick:
                    lines[i] = re.sub(r"\[[xX~]\]", "[ ]", ln, count=1)
            c.p("backlog.md").write_text("".join(lines), encoding="utf-8")
    set_checkpoint(c, f"rewind to {to}")
    c.state.setdefault("rewinds", []).append({"to": to, "sprint": n, "base": rw_base, "by": by, "via": via,
                                              "at": now(), "backup": tag, "stashed": bool(dirty), "cr": a.cr,
                                              "context": ctx})
    if a.cr and a.cr.upper() in c.state.get("requests", {}):
        c.state["requests"][a.cr.upper()]["rewind"] = {"to": to, "backup": tag, "at": now()}
    lid = append_ledger(c, "note", f"REWIND to {to} ({label}) by {by} via {via}; backup branch {tag}"
                        + (", uncommitted work stashed" if dirty else "")
                        + (f"; sprints {', '.join(rewound)} rewound, their tasks unticked" if rewound else ""), ref=a.cr)
    c.log("rewind", f"to {to} by {by} (via {via}); backup {tag}")
    c.save()
    print(f"rewound. Backup branch: {tag}" + (" (uncommitted work is in `git stash list`)" if dirty else ""))
    if rewound:
        print(f"sprints {', '.join(rewound)} marked rewound; their tasks were unticked in backlog.md ({lid})")
    undo = []
    if paths:
        undo.append(f"git checkout {tag} -- . " + " ".join(f"'{x}'" for x in keep))
    if dirty:
        undo.append("git stash pop")
    print("undo the code (specmaker/ state is kept): " + " && ".join(f"`{u}`" for u in undo))
    return 0

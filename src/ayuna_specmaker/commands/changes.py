"""Commands: amend, cr, impact."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..approvals.statement import approved, chain, not_committed
from ..approvals.verify import check_approvals
from ..checks.impact import confirm
from ..evidence.code import open_repo, sprint_code
from ..git.states import NoComparison
from ..model.header import refresh_head
from ..requests import impact_report
from ..sizing import max_amendments
from ..util import TEMPLATES, die, now, read, today
from ..workspace import Change, Workspace, active_sprint, freeze_on


def cmd_amend(a: argparse.Namespace) -> int:
    """Reopen an approved design. It follows from a decision: an accepted request, or a rejection that calls the design wrong."""
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    reqs, crs = c.state["requests"], [x.strip().upper() for x in (a.cr or "").split(",") if x.strip()]
    if not c.state["approval"]:
        die("the design isn't approved yet: edit it, and have the edit reviewed "
            f"(`check {c.id} design --prepare-review`)")
    if c.kind == "roadmap":             # it has no other phase to go back to
        a.to = "ideate"
    if a.to == "ideate" and c.track != "full":
        die("a lite change has no ideate phase; amend to 'propose'")
    if waiting := not_committed(c):
        die(f"commit the last decision first: {', '.join(waiting)}")
    if not (rep := check_approvals(c)).ok:
        print(rep.render("approvals"))
        return 1
    for cid in crs:
        if cid not in reqs or reqs[cid]["status"] != "amend":
            die(f"{cid} is {'unknown' if cid not in reqs else reqs[cid]['status']}; an amendment applies requests decided as 'amend' "
                f"(`cr add`, then `ask {c.id} request {cid} --outcome amend`)")
    act, permits = active_sprint(c), unused_rejections(c)
    if not crs and not permits:
        die("the design is approved, so an amendment names the accepted request(s) it applies: --cr CR-001[,CR-002]. "
            f"A wording fix needs no amendment: `ask {c.id} design --wording-only`")
    if act and freeze_on(ws) and (wait := [cid for cid in crs if not reqs[cid]["blocker"]]):
        die(f"sprint {act} is active: only a blocker changes the design now, so {', '.join(wait)} waits until the sprint is signed")
    done, used = len(c.state["amendments"]), {p for am in c.state["amendments"] for p in am["permits"]}
    if done >= max_amendments(ws):
        extra = [name for name, s in approved(c, "amend") if s.amendment == done and name not in used]
        if not extra:
            die(f"{done} amendments are the limit. So many mean that the design no longer fits: consider dropping this change and "
                f"starting a new one. To go on anyway, a person signs it: `ask {c.id} amend --over-budget --reason \"...\"`")
        permits = [*permits, *extra]
    if act:
        sprint = c.state["sprints"][act]
        try:
            sprint["carried"] = sorted(sprint_code(c, repo := open_repo(ws), sprint, repo.files_on_disk()))
        except NoComparison as e:
            die(f"Git can't tell what sprint {act} has built: {e}")
        sprint["status"] = "interrupted"
    for cid in crs:
        reqs[cid]["status"] = "applying"
    prev = c.phase
    was = c.state["approval"]["requirements"]
    c.state["amendments"].append({"at": now(), "origin": prev, "to": a.to, "reason": a.reason, "requests": crs, "requirements": was,
                                  "permits": permits})
    c.state.update(approval=None, phase=a.to)
    refresh_head(c)
    c.log("amend", f"from {prev} to {a.to}: {a.reason}" + (f" [{', '.join(crs)}]" if crs else ""))
    c.save()
    print(f"{c.id}: the design is open again ({prev} -> {a.to})" + (f" for {', '.join(crs)}" if crs else "")
          + ". It needs new reviews and a new approval; signed sprints that it affects run again after that.")
    return 0


def unused_rejections(c: Change) -> list[str]:
    """Rejections that call the design wrong. Each allows one amendment without a request, and only until something
    is approved after it."""
    used = {p for am in c.state["amendments"] for p in am["permits"]}
    out: list[str] = []
    for x in chain(c):
        if x.said and x.said.verdict == "rejected" and x.said.wrong == "design":
            out.append(x.name)
        elif x.said and x.said.verdict == "approved" and x.said.action in ("design", "sprint"):
            out = []
    return [x for x in out if x not in used]


def cmd_cr(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    reqs = c.state["requests"]
    if a.cr_action == "add":
        n = len(reqs) + 1
        cid = f"CR-{n:03d}"
        act = active_sprint(c)
        reqs[cid] = {"title": a.title, "requested_by": a.by, "reason": a.reason or "", "blocker": bool(a.blocker),
                     "received": now(), "phase": c.phase, "sprint": act, "status": "parked", "decision": None}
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
            print(f"blocker: triage it now (impact analysis, then `ask {c.id} request {cid} --outcome ...`).")
        return 0
    rows = sorted(reqs.items())
    if a.json:
        print(json.dumps(dict(rows), indent=2))
        return 0
    if not rows:
        print("no change requests")
    for cid, r in rows:
        print(f"{cid}  {r['status']:9s} {'BLOCKER ' if r['blocker'] else ''}{r['title']}  (by {r['requested_by']}, {r['received'][:10]})")
    return 0


def cmd_impact(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    if a.confirm is not None:
        rep, lid = confirm(c, " ".join(a.confirm.split()))
        print(rep.render("impact") if not rep.ok else f"{lid}: the user confirmed section 2; if it changes, it is confirmed again")
        return 0 if rep.ok else 1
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

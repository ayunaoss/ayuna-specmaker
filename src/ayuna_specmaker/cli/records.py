"""Commands: ledger, export, trace, roadmap."""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys

from ..checks.findings import contest_problem
from ..evidence.trace import trace_matrix
from ..files import scan_refs
from ..model.backlog import parse_backlog
from ..model.roadmap import ROADMAP_FILE, check_roadmap, living_roadmap, milestone_of, roadmap_progress
from ..model.workspace import Workspace, append_ledger
from ..specs import load_living
from ..util import die, now, read, write_text


def cmd_ledger(a: argparse.Namespace) -> int:
    """Append-only decision ledger. Reviewers read it so settled points are not re-raised."""
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    f = c.p("ledger.md")
    if not a.text:
        print(read(f) if f.is_file() else "ledger is empty")
        return 0
    text = " ".join(a.text).strip()
    if a.kind == "decision" and re.match(r"\W*assum", text, re.IGNORECASE):
        die("an assumption isn't decided in the ledger: put it into section 4 of the record as an unknown of class `assume` with its tripwire, or ask the user")
    if a.kind == "contested" and (why := contest_problem(c, a.ref, text)):
        die(why)
    print(append_ledger(c, a.kind, text, a.ref) + " recorded")
    return 0


def cmd_export(a: argparse.Namespace) -> int:
    """Export the backlog for issue trackers (Jira/GitHub/Linear CSV import) or tooling."""
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    if not c.p("backlog.md").is_file():
        die("backlog.md is missing")
    b, _ = parse_backlog(read(c.p("backlog.md")))
    sprint_of = {sid: n for n, ids in b.plan.items() for sid in ids}
    rows = []
    top = ""   # the parent of a story that has none in the backlog
    if not b.epics and not b.features:   # the epic is the roadmap milestone, the feature is the change
        blank = {k: "" for k in ("points", "priority", "sprint", "covers", "depends", "status")}
        ms = milestone_of(roadmap_progress(ws, living_roadmap(ws)[0]), c.feature)
        if ms:
            rows.append({"id": ms["name"], "type": "Epic", "title": ms["goal"] or ms["name"], "parent": "", **blank})
        rows.append({"id": c.id, "type": "Feature", "title": c.state.get("title") or c.id,
                     "parent": ms["name"] if ms else "", **blank})
        top = c.id
    for eid, title in b.epics.items():
        rows.append({"id": eid, "type": "Epic", "title": title, "parent": "", "points": "", "priority": "",
                     "sprint": "", "covers": "", "depends": "", "status": ""})
    for fid, (title, eid) in b.features.items():
        rows.append({"id": fid, "type": "Feature", "title": title, "parent": eid or "", "points": "", "priority": "",
                     "sprint": "", "covers": "", "depends": "", "status": ""})
    for s in b.stories.values():
        rows.append({"id": s.id, "type": s.fields.get("type", "Story").capitalize(), "title": s.title,
                     "parent": s.feature or s.epic or top, "points": s.fields.get("points") or str(s.points or ""),
                     "priority": s.fields.get("priority", ""), "sprint": sprint_of.get(s.id, ""),
                     "covers": " ".join(s.covers), "depends": " ".join(s.depends),
                     "status": "Done" if s.done else "To Do"})
        for tid, done, text, _ in s.tasks:
            rows.append({"id": tid, "type": "Task", "title": text, "parent": s.id, "points": "", "priority": "",
                         "sprint": sprint_of.get(s.id, ""), "covers": "", "depends": "",
                         "status": "Done" if done else "To Do"})
    for r in rows:
        r["change"] = c.id
        r["size"] = b.stories[r["id"]].size if r["id"] in b.stories else ""
    if a.format == "json":
        print(json.dumps(rows, indent=2))
    else:
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()) if rows else ["id"])
        w.writeheader()
        w.writerows(rows)
        print(buf.getvalue(), end="")
    return 0


def cmd_trace(a: argparse.Namespace) -> int:
    """Scenario -> story -> test of a change, or without one scenario -> test of the whole master."""
    ws = Workspace.locate(a.root)
    if a.id and a.capability:
        die("--capability is for the whole master design, without an ID")
    c = ws.change(a.id) if a.id else None
    text, missing = trace_matrix(c) if c else _master_trace(ws, a.capability)
    if a.out:
        out = ws.output(a.out, c.dir if c else None)
        write_text(out, text)
        print(f"wrote {out}")
    else:
        print(text)
    if missing:
        print(f"{len(missing)} gap(s) (scenarios without tests" + (", or retired scenarios still referenced" if c else "") + "): "
              + ", ".join(missing[:20]) + (" ..." if len(missing) > 20 else ""), file=sys.stderr)
    return 1 if missing and a.strict else 0


def _master_trace(ws: Workspace, capability: str | None) -> tuple[str, list[str]]:
    """Which tests name the scenarios of the master: a sign of drift."""
    scen = {sid: (cap, title) for cap, r in load_living(ws).values() if r.built for sid, title, _ in r.scenarios
            if not capability or cap == capability or cap.startswith(capability + "/")}
    refs = scan_refs(ws, sorted(scen))
    missing = [s for s in sorted(scen) if not refs[s]["tests"]]
    rows = [f"| {cap} | {sid} {title} | {'<br>'.join(refs[sid]['tests']) or '**none**'} |" for sid, (cap, title) in sorted(scen.items())]
    return (f"# Tests of the master design\n\nGenerated {now()}. {len(scen)} scenario(s), {len(scen) - len(missing)} with tests, "
            f"{len(missing)} without.\n\n| Capability | Scenario | Tests |\n|---|---|---|\n" + "\n".join(rows) + "\n"), missing


def cmd_roadmap(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    if not (ws.design / ROADMAP_FILE).is_file():
        print(f"no roadmap ({ROADMAP_FILE}); `guide roadmap` shows how to add one")
        return 0
    rep = check_roadmap(ws)
    if a.lint:
        print(rep.render("roadmap"))
        return 0 if rep.ok else 1
    progress = roadmap_progress(ws, living_roadmap(ws)[0])
    if a.json:
        print(json.dumps({"milestones": progress, "errors": rep.errors, "warnings": rep.warnings}, indent=2))
        return 0
    for p in progress:
        flag = "done" if p["done"] else "CURRENT" if p["current"] else "open"
        print(f"{p['name']}  {flag}  {p['archived']}/{p['total']} archived  - {p['goal']}")
        for r in p["features"]:
            said = r["phase"] if r["state"] == "active" else r["state"] + (f" ({r['folder']})" if r.get("folder") else "")
            print(f"  {r['id']:40s} {said}" + (f", as {r['attempt']}" if r.get("attempt") else "")
                  + f"  {r['priority']}, {r['sprints']} sprint(s)" + (f", needs {', '.join(r['needs'])}" if r["needs"] else ""))
    for line in rep.errors:
        print(f"ERROR {line}")
    for line in rep.warnings:
        print(f"WARN  {line}")
    return 0

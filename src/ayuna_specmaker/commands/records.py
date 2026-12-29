"""Commands: ledger, export, trace, coverage, spec, system, roadmap."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..backlog import parse_backlog
from ..checks.master import check_master, unknown_records
from ..files import scan_refs
from ..model.blocks import COMPONENTS
from ..model.master import load_master
from ..model.oldrecords import check_old
from ..roadmap import ROADMAP_FILE, check_roadmap, living_roadmap, milestone_of, roadmap_progress
from ..specs import Requirement, load_living
from ..system.check import check_living_system, check_system
from ..system.contracts import contract_users
from ..system.delta import effective_system
from ..system.map import living_system, norm_path, owner_of
from ..trace import trace_matrix
from ..util import die, now, read
from ..workspace import Workspace, append_ledger


def cmd_ledger(a: argparse.Namespace) -> int:
    """Append-only decision ledger. Reviewers read it so settled points are not re-raised."""
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    f = c.p("ledger.md")
    if not a.text:
        print(read(f) if f.is_file() else "ledger is empty")
        return 0
    print(append_ledger(c, a.kind, " ".join(a.text).strip(), a.ref) + " recorded")
    return 0


def cmd_export(a: argparse.Namespace) -> int:
    """Export the backlog for issue trackers (Jira/GitHub/Linear CSV import) or tooling."""
    import csv
    import io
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
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    md, gaps = trace_matrix(c)
    if a.out:
        out = Path(a.out)
        if not out.is_absolute():
            out = c.dir / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        print(f"wrote {out}")
    else:
        print(md)
    if gaps:
        print(f"{len(gaps)} gap(s) (scenarios without tests, or retired scenarios still referenced): "
              f"{', '.join(gaps)}", file=sys.stderr)
    return 0 if not gaps or not a.strict else 1


def cmd_coverage(a: argparse.Namespace) -> int:
    """Scenario -> test coverage across the whole master (drift signal)."""
    ws = Workspace.locate(a.root)
    living = load_living(ws)
    scen = {sid: (cap, r.id, title) for cap, r in living.values() for sid, title, _ in r.scenarios}
    if a.capability:
        scen = {k: v for k, v in scen.items() if v[0] == a.capability or v[0].startswith(a.capability + "/")}
    refs = scan_refs(ws, sorted(scen))
    missing = [s for s in sorted(scen) if not refs[s]["tests"]]
    rows = ["| Capability | Scenario | Tests |", "|---|---|---|"]
    for sid in sorted(scen):
        cap, _rid, title = scen[sid]
        rows.append(f"| {cap} | {sid} {title} | {'<br>'.join(refs[sid]['tests']) or '**none**'} |")
    out = (f"# Coverage of the master design\n\nGenerated {now()}. {len(scen)} scenario(s), "
           f"{len(scen) - len(missing)} with tests, {len(missing)} without.\n\n" + "\n".join(rows) + "\n")
    if a.out:
        Path(a.out).write_text(out, encoding="utf-8")
        print(f"wrote {a.out}")
    else:
        print(out)
    if missing:
        print(f"{len(missing)} scenario(s) without tests: {', '.join(missing[:20])}"
              + (" ..." if len(missing) > 20 else ""), file=sys.stderr)
    return 1 if (missing and a.strict) else 0


def cmd_spec(a: argparse.Namespace) -> int:
    """Requirements of the master, or one of them (cheap context loading)."""
    ws = Workspace.locate(a.root)
    if a.lint:
        rep = check_master(ws)
        rep.extend(check_old(ws))
        rep.extend(unknown_records(ws))
        print(rep.render("master design"))
        if COMPONENTS in load_master(ws).pages:
            srep = check_living_system(ws)
            print(srep.render("system map"))
            rep.extend(srep)
        return 0 if rep.ok else 1
    living = load_living(ws)
    if a.req:
        hit = living.get(a.req)
        if not hit:
            die(f"[{a.req}] is not in the master design")
        print(f"# capability: {hit[0]}\n\n{hit[1].text}")
        return 0
    caps: dict[str, list[Requirement]] = {}
    for cap, r in living.values():
        caps.setdefault(cap, []).append(r)
    if a.json:
        print(json.dumps({k: [{"id": r.id, "title": r.title, "scenarios": len(r.scenarios)} for r in v]
                          for k, v in sorted(caps.items())}, indent=2))
        return 0
    if not caps:
        print("no requirements in the master design yet")
    for cap, reqs in sorted(caps.items()):
        print(f"{cap}  ({len(reqs)} requirement(s))")
        for r in reqs:
            print(f"  [{r.id}] {r.title}  - {len(r.scenarios)} scenario(s)")
    return 0


def cmd_system(a: argparse.Namespace) -> int:
    """Show the system map (as it is, or as a change will leave it), lint it, or resolve path owners."""
    ws = Workspace.locate(a.root)
    if a.lint:
        if a.change:
            rep = check_system(ws.change(a.change))
        elif COMPONENTS in load_master(ws).pages:
            rep = check_living_system(ws)
        else:
            print("no system map: the project is one component")
            return 0
        print(rep.render("system map"))
        return 0 if rep.ok else 1
    if a.change:
        m, rep = effective_system(ws.change(a.change))
    else:
        m, rep = living_system(ws)
    if m is None:
        print("no system map: the project is one component")
        return 0
    if a.owner:
        owners = {norm_path(x): owner_of(norm_path(x), m) for x in a.owner}
        if a.json:
            print(json.dumps(owners, indent=2))
        else:
            for path, who in owners.items():
                print(f"{path}: {who or 'UNOWNED'}")
        return 0 if all(owners.values()) else 1
    if a.json:
        print(json.dumps({"shared": m.shared, "components": {
            c.name: {"kind": c.kind, "path": c.path, "capabilities": c.capabilities, "depends_on": c.depends,
                     "supports": c.supports, "uses": c.uses,
                     "contracts": [{"name": n, "path": cp, "users": contract_users(m, f"{c.name}/{n}")}
                                   for n, cp in c.contracts],
                     "gates": [{"name": g, "command": cmd, "results": r} for g, cmd, r in c.gates]} for c in m.comps.values()}}, indent=2))
        return 0
    for c in m.comps.values():
        print(f"{c.name}  ({c.kind or '?'}, {c.path or '?'})")
        for label, vals in (("capabilities", c.capabilities), ("depends on", c.depends), ("supports", c.supports),
                            ("uses", c.uses)):
            if vals:
                print(f"  {label}: {', '.join(vals)}")
        for n, cp in c.contracts:
            users = contract_users(m, f"{c.name}/{n}")
            print(f"  contract {n}: {cp} (used by {', '.join(users) or 'nobody'})")
    if m.shared:
        print("shared: " + ", ".join(m.shared))
    if not rep.ok:
        print(f"({len(rep.errors)} error(s): run `system --lint`)")
    return 0


def cmd_roadmap(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    if not (ws.root / ROADMAP_FILE).is_file():
        print(f"no roadmap ({ROADMAP_FILE}); references/roadmap.md shows how to add one")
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

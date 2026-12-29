"""Command: design, which shows the master design, or one block, checks it, and names the owner of a path (design 12.1)."""

from __future__ import annotations

import argparse
import json

from ..checks.master import check_master, unknown_records
from ..model.blocks import COMPONENTS
from ..model.master import load_master
from ..model.oldrecords import check_old
from ..model.workspace import Workspace
from ..specs import Requirement, load_living
from ..system.check import check_living_system
from ..system.contracts import contract_users
from ..system.delta import effective_system
from ..system.map import SystemMap, norm_path, owner_of
from ..system.page import living_system
from ..util import Report, die


def cmd_design(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    if sum(map(bool, (a.block, a.lint, a.map, a.owner))) > 1:
        die("ask for one thing: a block, --lint, --map or --owner")
    if a.change and not (a.map or a.owner):
        die("--change goes with --map or --owner")
    if a.lint:
        return _lint(ws)
    if a.map or a.owner:
        return _map(ws, a)
    return _block(ws, a.block) if a.block else _list(ws, a.json)


def _lint(ws: Workspace) -> int:
    rep = check_master(ws)
    rep.extend(check_old(ws))
    rep.extend(unknown_records(ws))
    print(rep.render("master design"))
    if COMPONENTS in load_master(ws).pages:
        srep = check_living_system(ws)
        print(srep.render("system map"))
        rep.extend(srep)
    return 0 if rep.ok else 1


def _block(ws: Workspace, name: str) -> int:
    """Print the blocks with this key: a requirement's ID, a component's name or a heading, also as <page>#<key>."""
    page, _, key = name.rpartition("#")
    hits = [(path, b) for path, p in load_master(ws).pages.items() for b in p.blocks
            if b.key.lower() == key.strip().lower() and page in ("", path)]
    if not hits:
        die(f"'{name}' is not in the master design; `design` lists its requirements")
    for path, b in hits:
        print(f"# {path}\n\n{b.text.rstrip()}\n" + "".join(f"\nKnown difference: {x}\n" for x in b.known))
    return 0


def _list(ws: Workspace, as_json: bool) -> int:
    caps: dict[str, list[Requirement]] = {}
    for cap, r in load_living(ws).values():
        caps.setdefault(cap, []).append(r)
    if as_json:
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


def _map(ws: Workspace, a: argparse.Namespace) -> int:
    """The components as they are, or as a change will leave them, or the owners of paths."""
    m, rep = effective_system(ws.change(a.change)) if a.change else living_system(ws)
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
    return _show_map(m, rep, a.json)


def _show_map(m: SystemMap, rep: Report, as_json: bool) -> int:
    if as_json:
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
        print(f"({len(rep.errors)} error(s): run `design --lint`)")
    return 0

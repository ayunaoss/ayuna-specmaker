"""Command: design, which shows the master design, or one block, checks it, and names the owner of a path (design 12.1)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..checks.master import check_master, unknown_records
from ..git.states import NoComparison, Repo
from ..linked.copy import FILE, read_copy
from ..linked.current import seen
from ..linked.projects import project_lines
from ..linked.take import take_in
from ..linked.trust import check_copy
from ..model.master import load_master
from ..model.oldrecords import check_old
from ..model.workspace import Workspace, project_rules, without_comments
from ..ready import Standing, standings
from ..setup.site import site_problem
from ..specs import Requirement, load_living
from ..system.check import check_living_system
from ..system.contracts import contract_users
from ..system.delta import effective_system
from ..system.map import SystemMap, norm_path, owner_of
from ..system.page import has_components, living_system
from ..system.places import covered
from ..system.repositories import design_repository, url_problem
from ..util import Report, die


def cmd_design(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    if sum(map(bool, (a.block, a.lint, a.map, a.owner, a.source, a.projects, a.repository))) > 1:
        die("ask for one thing: a block, --lint, --map, --owner, --projects, --repository or --from")
    if a.change and not (a.map or a.owner):
        die("--change goes with --map or --owner")
    if a.repository:
        return _repository(ws, a.repository)
    if a.source:
        return _take_in(ws, a.source)
    if ws.linked and not (ws.copy / FILE).is_file():
        die(read_copy(ws)[1])
    if a.projects:
        print("\n".join(project_lines(ws)) or ("every component is built in this project" if not ws.linked else f"this is '{ws.name}'; {seen(ws)}"))
        return 0
    if a.lint:
        return _lint(ws)
    if a.map or a.owner:
        return _map(ws, a)
    return _block(ws, a.block) if a.block else _list(ws, a.json)


def _repository(ws: Workspace, rev: str) -> int:
    """For CI, which fetches the design. `rev` is the target branch: a pull request that names another repository isn't followed."""
    try:
        repo = Repo(ws)
        there = repo.ask("show", f"{repo.commit(rev)}:{ws.folder}/project.md") or ""
    except NoComparison as e:
        die(str(e), code=1)
    url = design_repository(without_comments(there)) or (design_repository(project_rules(ws)) if ws.linked else "")
    if url and (why := url_problem(url)):
        die(f"project.md, Design repository: {why}", code=1)
    if url:
        print(url)
    return 0


def _take_in(ws: Workspace, source: str) -> int:
    """Only in a linked project: the signed design of the other one, as its main branch has it."""
    if not ws.linked:
        die("--from is for a project that takes its design from another repository, and project.md here names none (`specmaker init --design-project ...`)")
    try:
        rep, done = take_in(ws, Path(source).expanduser().resolve())
    except NoComparison as e:
        die(f"the design can't be taken in: {e}")
    if not rep.ok:
        print(rep.render(f"the design of '{ws.design_project}'") + "\nnothing was taken in")
        return 1
    print("\n".join([*done, *(f"  WARN    {x}" for x in rep.warnings)]))
    print(f"commit it: `git add {ws.copy.relative_to(ws.project).as_posix()}`")
    return 0


def _lint(ws: Workspace) -> int:
    if ws.linked:
        rep = check_copy(ws)
        print(rep.render(f"the copy of the design of '{ws.design_project}'"))
        if not rep.ok:
            return 1
        rep = check_master(ws)
    else:
        rep = check_master(ws)
        rep.extend(check_old(ws))
        rep.extend(unknown_records(ws))
    print(rep.render("master design"))
    if has_components(pages := load_master(ws).pages):
        srep = check_living_system(ws)
        print(srep.render("system map"))
        rep.extend(srep)
    for x in site_problem(ws, pages) if not ws.linked else ():
        print(f"  WARN    website: {x}")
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
        print("no component is described yet")
        return 0
    if a.owner:
        owners = {norm_path(x): owner_of(norm_path(x), m) for x in a.owner}
        if a.json:
            print(json.dumps(owners, indent=2))
        else:
            for path, who in owners.items():
                print(f"{path}: {who or 'UNOWNED'}")
        return 0 if all(owners.values()) else 1
    return _show_map(m, rep, standings(ws), a.json)


def _as_json(m: SystemMap, now: dict[str, Standing]) -> str:
    def gates(of: list[tuple[str, str, str]]) -> list[dict]:
        return [{"name": g, "command": cmd, "results": r} for g, cmd, r in of]
    return json.dumps({"shared": m.shared, "implementations": {
        p.name: {"project": p.project, "folders": p.folders, "covers": {x: list(ids) for x, ids in p.covers.items()}, "gates": gates(p.gates)} for p in m.named.values()},
        "components": {
            c.name: {"kind": c.kind, "path": c.path, "implementations": [p.name for p in m.places(c.name) if p.named], "unfinished": list(now[c.name].state.places) if c.name in now else [], "capabilities": c.owns, "depends_on": c.depends,
                     "supports": c.supports, "uses": c.uses,
                     "revision": now[c.name].state.signed if c.name in now else None, "built": now[c.name].state.built if c.name in now else None, "complete": c.name in now and not now[c.name].open,
                     "open": now[c.name].open if c.name in now else ["it isn't in the master design yet"],
                     "contracts": [{"name": n, "path": cp, "users": contract_users(m, f"{c.name}/{n}")}
                                   for n, cp in c.contracts],
                     "gates": gates(c.gates)} for c in m.comps.values()}}, indent=2)


def _show_map(m: SystemMap, rep: Report, now: dict[str, Standing], as_json: bool) -> int:
    if as_json:
        print(_as_json(m, now))
        return 0
    for c in m.comps.values():
        places = [p.name for p in m.places(c.name) if p.named]
        print(f"{c.name}  ({c.kind or '?'}, {'built in ' + ', '.join(places) if places else c.path or '?'})")
        if x := now.get(c.name):
            print(f"  signed r{x.state.signed}, built {f'r{x.state.built}' if x.state.built else 'not yet'}, " + (f"not complete: {'; '.join(x.open)}" if x.open else "complete"))
        for label, vals in (("capabilities", [x.split("/", 1)[1] for x in c.owns]), ("depends on", c.depends), ("supports", c.supports),
                            ("uses", c.uses)):
            if vals:
                print(f"  {label}: {', '.join(vals)}")
        for n, cp in c.contracts:
            users = contract_users(m, f"{c.name}/{n}")
            print(f"  contract {n}: {cp} (used by {', '.join(users) or 'nobody'})")
    for p in m.named.values():
        print(f"implementation {p.name}: {', '.join(p.folders)}" + (f" in the project {p.project}" if p.project != m.here else "") + f" (covers {covered(p)})")
    if m.shared:
        print("shared: " + ", ".join(m.shared))
    if not rep.ok:
        print(f"({len(rep.errors)} error(s): run `design --lint`)")
    return 0

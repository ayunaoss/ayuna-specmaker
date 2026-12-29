"""Reading components.md: its blocks, and the rules for one component."""

from __future__ import annotations

import re

from ..evidence.results import gate_command
from ..markdown import scan, strip_comments
from ..model.blocks import COMPONENTS, Block, Page, capability
from ..model.master import Master, load_master
from ..model.workspace import Workspace
from ..util import Report
from .map import COMP_NAME_RE, KIND_PATH, NONE_VALUES, Component, SystemMap, norm_path, path_problem

OWNS_CAPABILITY = ("library", "application")
SUPPORT_KINDS = ("tool", "script")
CAP_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*(/[a-z0-9]+(-[a-z0-9]+)*)*")
COMP_RE = re.compile(r"^###\s+Component:\s*`?([^`]*?)`?\s*$")
COMP_FIELD_RE = re.compile(r"^[-*]\s+\**(Kind|Path|Capabilities|Depends on|Supports|Uses|Contracts|Gates)\**\s*:\s*(.*?)\s*$", re.IGNORECASE)
NESTED_FIELDS = {"gates": "<name>: `<command>` -> `<results.xml>`", "contracts": "<name>: `<path>`"}
CONTRACT_KEY_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*/[a-z0-9]+(?:-[a-z0-9]+)*")
NESTED_RE = re.compile(r"^\s*[-*]\s+\**([A-Za-z][\w .-]*?)\**\s*:\s*(`.*`)\s*$")


def read_shared(b: Block) -> tuple[list[str], Report]:
    """Paths that belong to no component: one list entry each."""
    rep, out = Report(), []
    for x in scan(b.text)[1:]:
        m = None if x.kind else re.match(r"^[-*]\s+`([^`]+)`(?:\s+-\s.*)?\s*$", x.seen)
        if m:
            out.append(norm_path(m.group(1)))
        elif x.seen.strip():
            rep.err(f"line {b.line + x.no - 1}", f"'{x.seen.strip()[:50]}' in the shared paths must read '- `<path>`'")
    return out, rep


def read_component(b: Block) -> tuple[Component | None, Report]:
    """The component in a block of the group "Components". Line numbers are those of the file."""
    rep = Report()
    lines = scan(b.text)
    m = COMP_RE.match(lines[0].seen)
    if not m:
        rep.err(f"line {b.line}", f"'{lines[0].text.strip()}' must read '### Component: <name>'")
        return None, rep
    c, field = Component(m.group(1).strip()), ""
    for x in lines[1:]:
        if x.kind:
            continue
        line, at = x.seen, f"line {b.line + x.no - 1}"
        if re.match(r"^#{3,6}\s", line):
            rep.err(at, f"heading '{line.strip()[:60]}' inside component '{c.name}' would be hidden "
                        f"from checks; use '- Field: value' bullets")
            continue
        m = COMP_FIELD_RE.match(line)
        if m:
            field = m.group(1).lower()
            if field in c.fields:
                rep.err(at, f"component '{c.name}' sets '{m.group(1)}' twice")
            c.fields[field] = m.group(2)
            if field in NESTED_FIELDS and strip_comments(m.group(2)).strip().lower() not in NONE_VALUES:
                rep.err(at, f"list {field} as nested bullets under '- {m.group(1)}:', "
                            f"e.g. '    - {NESTED_FIELDS[field]}'")
        elif re.match(r"^\s+[-*]\s+", line) and field in NESTED_FIELDS:
            g = NESTED_RE.match(line)
            gate = gate_command(g.group(2)) if g and field == "gates" else None
            path = re.fullmatch(r"`([^`]+)`", g.group(2)) if g and field == "contracts" else None
            if not g or not (gate or path):
                rep.err(at, f"{field[:-1]} in '{c.name}' must read '    - {NESTED_FIELDS[field]}'")
            elif gate:
                c.gates.append((g.group(1).strip(), *gate))
            elif path:
                c.contracts.append((g.group(1).strip(), norm_path(path.group(1))))
        elif re.match(r"^[-*]\s+", line):
            field = ""
            rep.warn(at, f"'{line.strip()[:50]}' in component '{c.name}' is not a component field "
                         f"(Kind, Path, Capabilities, Depends on, Supports, Uses, Contracts, Gates); it is kept but not checked")
    return c, rep


def lint_component(c: Component, rep: Report, where: str) -> None:
    if not COMP_NAME_RE.fullmatch(c.name):
        rep.err(where, f"component name '{c.name}' must be kebab-case (lib-a, app-b)")
    kind = c.kind
    if not kind:
        rep.err(where, f"component '{c.name}' needs '- Kind: library | application | tool | script'")
    elif kind not in KIND_PATH:
        rep.err(where, f"component '{c.name}': Kind '{kind}' must be library, application, tool or script")
    if "path" not in c.fields:
        rep.err(where, f"component '{c.name}' needs '- Path: <folder>' (or the file, for a script)")
    else:
        problem = path_problem(c.path)
        if problem:
            rep.err(where, f"component '{c.name}': Path {problem}")
        elif kind == "script" and c.path == ".":
            rep.err(where, f"script '{c.name}': Path must name the script file")
    # a library may instead be a contract library: shared definitions (a .proto set, a schema package)
    # with no behaviour of its own, whose users are the components that depend on it
    if kind in OWNS_CAPABILITY and not c.capabilities and not (kind == "library" and c.contracts):
        rep.err(where, f"{kind} '{c.name}' must own at least one capability (its behaviour lives in an area page)"
                + (", or, as a library of shared definitions, list them under Contracts" if kind == "library" else ""))
    for cap in c.capabilities:
        if not CAP_RE.fullmatch(cap):
            rep.err(where, f"component '{c.name}': capability '{cap}' must be kebab-case segments (area/feature)")
    if c.supports and kind and kind not in SUPPORT_KINDS:
        rep.err(where, f"{kind} '{c.name}' cannot have Supports: only tools and scripts support other components "
                f"(a code dependency goes under Depends on)")
    names = [g[0] for g in c.gates]
    for g in sorted({g for g in names if names.count(g) > 1}):
        rep.err(where, f"component '{c.name}' has more than one gate named '{g}'; give each gate its own name")
    names = [n for n, _ in c.contracts]
    for n in sorted({n for n in names if names.count(n) > 1}):
        rep.err(where, f"component '{c.name}' has more than one contract named '{n}'")
    for n, path in c.contracts:
        if not COMP_NAME_RE.fullmatch(n):
            rep.err(where, f"component '{c.name}': contract name '{n}' must be kebab-case (api, events)")
        problem = path_problem(path)
        if problem:
            rep.err(where, f"component '{c.name}': contract '{n}' path {problem}")
    for u in c.uses:
        if not CONTRACT_KEY_RE.fullmatch(u):
            rep.err(where, f"component '{c.name}': Uses '{u}' must name a contract as <component>/<contract>")


SHARED = "shared paths"                    # stands for that block where names of components are listed
OUTSIDE_CHANGE = " (not part of this change: fix it with a change of its own; `design --lint`)"


def flag(rep: Report, where: str, msg: str, names: list[str], focus: set | None) -> None:
    """Error when the problem involves a component in `focus` (None: every component counts),
    otherwise a warning: a change is not blocked by map problems it did not cause."""
    if focus is None or set(names) & focus:
        rep.err(where, msg)
    else:
        rep.warn(where, msg + OUTSIDE_CHANGE)


def build_map(page: Page, where: str, focus: set | None = None) -> tuple[SystemMap, Report]:
    """The map on a (current or future) components page, and what is wrong with its entries. With `focus`, problems
    that involve no component in it are warnings (see `flag`)."""
    rep = Report()
    shared: list[str] = []
    comps: list[Component] = []
    for b in page.blocks:
        if b.group == "Components":
            c, one = read_component(b)
            name = c.name if c else b.key
            if c:
                comps.append(c)
                lint_component(c, one, where)
        else:
            more, one = read_shared(b)
            name = SHARED
            if shared:
                one.err(where, "the shared paths are in more than one block: keep one")
            shared += more
        for e in one.errors:
            flag(rep, where, e.removeprefix(f"{where}: "), [name], focus)
        rep.warnings += [f"{where}: {w}" for w in one.warnings]
    return SystemMap(shared, comps), rep

def living_capabilities(ws: Workspace) -> set:
    return {cap for p in load_master(ws).pages if (cap := capability(p))}


def living_system(ws: Workspace, master: Master | None = None) -> tuple[SystemMap | None, Report]:
    """The map in the master, or None when the project has none."""
    page = (master or load_master(ws)).pages.get(COMPONENTS)
    return build_map(page, COMPONENTS) if page else (None, Report())

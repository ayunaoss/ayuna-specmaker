"""The system map: components, ownership and map rules.

Optional layer for a repository that grows into many parts (see references/system-map.md): the page
components.md of the master design. A change edits it through section 8 of its record. Without the page the
project is one implicit component and none of this applies.
"""

from __future__ import annotations

import fnmatch
import re

from ..evidence.results import gate_command
from ..markdown import scan, strip_comments
from ..model.blocks import COMPONENTS, Block, Page, capability
from ..model.master import Master, load_master
from ..util import Report, find_cycle
from ..workspace import Workspace

KIND_PATH = {"library": "folder", "application": "folder", "tool": "folder", "script": "file"}
OWNS_CAPABILITY = ("library", "application")
SUPPORT_KINDS = ("tool", "script")
COMP_NAME_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
CAP_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*(/[a-z0-9]+(-[a-z0-9]+)*)*")
COMP_RE = re.compile(r"^###\s+Component:\s*`?([^`]*?)`?\s*$")
COMP_FIELD_RE = re.compile(r"^[-*]\s+\**(Kind|Path|Capabilities|Depends on|Supports|Uses|Contracts|Gates)\**\s*:\s*(.*?)\s*$", re.IGNORECASE)
NONE_VALUES = {"", "-", "—", "–", "none", "n/a"}
GLOB_CHARS = "*?["
NESTED_FIELDS = {"gates": "<name>: `<command>` -> `<results.xml>`", "contracts": "<name>: `<path>`"}
CONTRACT_KEY_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*/[a-z0-9]+(?:-[a-z0-9]+)*")


class Component:
    def __init__(self, name: str) -> None:
        self.name = name
        self.fields: dict[str, str] = {}
        self.gates: list[tuple[str, str, str]] = []  # (name, command, results file or "")
        self.contracts: list[tuple[str, str]] = []   # (name, path)

    def items(self, key: str) -> list[str]:
        v = strip_comments(self.fields.get(key, "")).strip()
        if v.lower() in NONE_VALUES:
            return []
        return [x.strip(" `") for x in v.split(",") if x.strip(" `")]

    @property
    def kind(self) -> str:
        return strip_comments(self.fields.get("kind", "")).strip(" `").lower()

    @property
    def path(self) -> str:
        return norm_path(self.fields.get("path", ""))

    @property
    def capabilities(self) -> list[str]:
        return self.items("capabilities")

    @property
    def depends(self) -> list[str]:
        return self.items("depends on")

    @property
    def supports(self) -> list[str]:
        return self.items("supports")

    @property
    def uses(self) -> list[str]:
        return self.items("uses")


class SystemMap:
    def __init__(self, shared: list[str], comps: list[Component]) -> None:
        self.shared = shared
        self.comps: dict[str, Component] = {}
        for c in comps:
            self.comps.setdefault(c.name, c)


def norm_path(p: str) -> str:
    p = strip_comments(p).strip().strip("`'\"").strip()
    while p.startswith("./"):
        p = p[2:]
    return p.rstrip("/") if p != "/" else p


def path_problem(p: str, globs: bool = False) -> str | None:
    if not p:
        return "is empty"
    if p.startswith("/") or re.match(r"^[A-Za-z]:", p):
        return f"'{p}' must be relative to the project root"
    if ".." in p.split("/"):
        return f"'{p}' must not contain '..'"
    if not globs and any(ch in p for ch in GLOB_CHARS):
        return f"'{p}' must be a plain path, not a pattern"
    return None


def inside(path: str, base: str) -> bool:
    """True if path is base itself or lies under it ('.' is the project root)."""
    return base == "." or path == base or path.startswith(base + "/")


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
OUTSIDE_CHANGE = " (not part of this change: fix it with a change of its own; `system --lint`)"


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


def check_map(m: SystemMap, ws: Workspace, caps: set, where: str, disk: bool,
              focus: set | None = None) -> Report:
    """Rules between components: paths, capability owners, relationships and (with disk) the files.
    With `focus`, problems that involve no component in it are warnings (see `flag`)."""
    rep = Report()
    comps = m.comps

    def bad(msg: str, *names: str) -> None:
        flag(rep, where, msg, list(names), focus)

    def label(name: str, path: str) -> str:
        return f"component '{name}'" if name else f"shared path '{path}'"

    for s in m.shared:
        problem = path_problem(s, globs=True)
        if problem:
            bad(f"shared path {problem}")
    plain_shared = [s for s in m.shared if not any(ch in s for ch in GLOB_CHARS) and not path_problem(s)]
    named = [(c.path, c.name) for c in comps.values() if c.path and not path_problem(c.path)]
    named += [(s, "") for s in plain_shared]
    for k, (pa, na) in enumerate(named):
        for pb, nb in named[k + 1:]:
            if "." in (pa, pb) and not (na and nb):
                continue        # a root component owns what no shared path claims (see owner_of)
            if inside(pa, pb) or inside(pb, pa):
                bad(f"{label(na, pa)} ({pa}) and {label(nb, pb)} ({pb}) overlap: a path belongs to exactly "
                    f"one component", *[x for x in (na, nb) if x])
    owner: dict[str, str] = {}
    for c in comps.values():
        for cap in c.capabilities:
            if cap in owner:
                bad(f"capability '{cap}' is owned by both '{owner[cap]}' and '{c.name}'", owner[cap], c.name)
            owner.setdefault(cap, c.name)
            if CAP_RE.fullmatch(cap) and cap not in caps:
                bad(f"component '{c.name}' owns capability '{cap}', which has no page in the "
                    f"master and none in this change", c.name)
    for c in comps.values():
        for d in c.depends:
            if d == c.name:
                bad(f"component '{c.name}' depends on itself", c.name)
            elif d not in comps:
                bad(f"component '{c.name}' depends on unknown component '{d}'", c.name, d)
            elif comps[d].kind != "library":
                bad(f"component '{c.name}' depends on {comps[d].kind or 'component'} '{d}': "
                    f"only libraries can be code dependencies", c.name, d)
        for t in c.supports:
            if t == c.name:
                bad(f"component '{c.name}' supports itself", c.name)
            elif t not in comps:
                bad(f"component '{c.name}' supports unknown component '{t}'", c.name, t)
    for c in comps.values():
        for n, cp in c.contracts:
            if path_problem(cp):
                continue
            if not (c.path and not path_problem(c.path) and inside(cp, c.path)) and not shared_owns(cp, m.shared):
                bad(f"component '{c.name}': contract '{n}' ({cp}) must lie inside the component or a shared path",
                    c.name)
        for u in c.uses:
            t, _, n = u.partition("/")
            if t == c.name:
                bad(f"component '{c.name}' uses its own contract '{u}'", c.name)
            elif t not in comps:
                bad(f"component '{c.name}' uses '{u}' of unknown component '{t}'", c.name, t)
            elif n not in dict(comps[t].contracts):
                bad(f"component '{c.name}' uses '{u}', but '{t}' has no contract named '{n}'", c.name, t)
    for rel, label in (("depends", "Depends on"), ("supports", "Supports")):
        cyc = find_cycle({c.name: [x for x in getattr(c, rel) if x in comps] for c in comps.values()}, focus)
        if cyc:
            bad(f"{label} cycle: {' -> '.join(cyc)}", *cyc)
    if disk:
        for c in comps.values():
            if not c.path or path_problem(c.path) or c.kind not in KIND_PATH:
                continue
            p = ws.project / c.path
            want = KIND_PATH[c.kind]
            if not p.exists():
                bad(f"component '{c.name}': {c.path} does not exist", c.name)
            elif want == "folder" and not p.is_dir():
                bad(f"{c.kind} '{c.name}': {c.path} must be a folder (a single-file component is a script)", c.name)
            elif want == "file" and not p.is_file():
                bad(f"script '{c.name}': {c.path} must be one file (a folder of supporting code is a tool)", c.name)
            for n, cp in c.contracts:
                if not path_problem(cp) and not (ws.project / cp).exists():
                    bad(f"component '{c.name}': contract '{n}' ({cp}) does not exist", c.name)
        for s in plain_shared:
            if not (ws.project / s).exists():
                rep.warn(where, f"shared path '{s}' does not exist")
    return rep


def living_capabilities(ws: Workspace) -> set:
    return {cap for p in load_master(ws).pages if (cap := capability(p))}


def living_system(ws: Workspace, master: Master | None = None) -> tuple[SystemMap | None, Report]:
    """The map in the master, or None when the project has none."""
    page = (master or load_master(ws)).pages.get(COMPONENTS)
    return build_map(page, COMPONENTS) if page else (None, Report())


def shared_owns(path: str, shared: list[str]) -> bool:
    """A shared entry owns a path when it is the path or one of its folders. Patterns match one
    folder level per segment: '*.md' is Markdown at the root, not in every folder."""
    parts = path.split("/")
    for s in shared:
        if not any(ch in s for ch in GLOB_CHARS):
            if inside(path, s):
                return True
            continue
        pat = s.split("/")
        if len(parts) >= len(pat) and all(fnmatch.fnmatchcase(a, b) for a, b in zip(parts, pat)):
            return True
    return False


def owner_of(path: str, m: SystemMap) -> str | None:
    """The component that owns a project path, 'shared' for shared paths, or None. A root
    component (Path: .) owns only what no shared path claims."""
    root = None
    for c in m.comps.values():
        if c.path == ".":
            root = c.name
        elif c.path and inside(path, c.path):
            return c.name
    if shared_owns(path, m.shared):
        return "shared"
    return root


def unowned(paths: list[str], m: SystemMap) -> list[str]:
    out = []
    for p in paths:
        prefix = re.split(r"[*?\[]", p)[0].rstrip("/")
        if prefix and owner_of(prefix, m) is None and not shared_owns(p, m.shared):
            out.append(p)
    return out


def system_dependents(m: SystemMap, names: set) -> tuple[list[str], list[str]]:
    """(components that depend on `names`, directly or not; tools and scripts supporting any of them)."""
    deps: set = set()
    frontier = set(names)
    while frontier:
        nxt = {c.name for c in m.comps.values() if set(c.depends) & frontier} - deps - names
        deps |= nxt
        frontier = nxt
    reach = names | deps
    sup = {c.name for c in m.comps.values() if set(c.supports) & reach} - reach
    return sorted(deps), sorted(sup)


NESTED_RE = re.compile(r"^\s*[-*]\s+\**([A-Za-z][\w .-]*?)\**\s*:\s*(`.*`)\s*$")

"""The system map: components, ownership, map rules and the system delta merge.

Optional layer for a repository that grows into many parts (see references/system-map.md).
specmaker/system.md lists components; a change edits it through changes/<id>/system.md
(ADDED / MODIFIED / REMOVED Components), merged at archive like spec deltas. Without the
file the project is one implicit component and none of this applies.
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..util import read, Report, Skipper, strip_comments
from ..workspace import Workspace


SYSTEM_FILE = "system.md"
SCHEMA_VERSION = "1"
KIND_PATH = {"library": "folder", "application": "folder", "tool": "folder", "script": "file"}
OWNS_CAPABILITY = ("library", "application")
SUPPORT_KINDS = ("tool", "script")
COMP_NAME_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
CAP_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*(/[a-z0-9]+(-[a-z0-9]+)*)*")
COMP_LOOSE_RE = re.compile(r"^###\s+Component:")
COMP_RE = re.compile(r"^###\s+Component:\s*`?([^`]*?)`?\s*$")
COMP_SECTION_RE = re.compile(r"^##\s+(ADDED|MODIFIED|REMOVED)\s+Components\s*$", re.I)
COMP_FIELD_RE = re.compile(r"^[-*]\s+\**(Kind|Path|Capabilities|Depends on|Supports|Uses|Contracts|Gates|Reason)\**\s*:\s*(.*?)\s*$", re.I)
NONE_VALUES = {"", "-", "—", "–", "none", "n/a"}
FRONT_KEYS = {"schema": "scalar", "shared": "list"}
GLOB_CHARS = "*?["
NESTED_FIELDS = {"gates": "<name>: `<command>`", "contracts": "<name>: `<path>`"}
CONTRACT_KEY_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*/[a-z0-9]+(?:-[a-z0-9]+)*")


class Component:
    def __init__(self, name: str, section: str, line_no: int) -> None:
        self.name = name
        self.section = section    # ADDED | MODIFIED | REMOVED | LIVING
        self.line_no = line_no
        self.lines: List[str] = []
        self.fields: Dict[str, str] = {}
        self.gates: List[Tuple[str, str]] = []
        self.contracts: List[Tuple[str, str]] = []   # (name, path)

    def items(self, key: str) -> List[str]:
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
    def capabilities(self) -> List[str]:
        return self.items("capabilities")

    @property
    def depends(self) -> List[str]:
        return self.items("depends on")

    @property
    def supports(self) -> List[str]:
        return self.items("supports")

    @property
    def uses(self) -> List[str]:
        return self.items("uses")

    @property
    def text(self) -> str:
        return "\n".join(self.lines).rstrip() + "\n"


class SystemMap:
    def __init__(self, settings: Dict[str, object], comps: List[Component]) -> None:
        self.settings = settings
        self.comps: Dict[str, Component] = {}
        for c in comps:
            self.comps.setdefault(c.name, c)

    @property
    def shared(self) -> List[str]:
        return [norm_path(s) for s in self.settings.get("shared", []) or []]  # type: ignore[union-attr]


def norm_path(p: str) -> str:
    p = strip_comments(p).strip().strip("`'\"").strip()
    while p.startswith("./"):
        p = p[2:]
    return p.rstrip("/") if p != "/" else p


def path_problem(p: str, globs: bool = False) -> Optional[str]:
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


def parse_front_matter(text: str) -> Tuple[Dict[str, object], Report, int]:
    """A strict YAML subset: 'key: value' scalars and '  - item' lists of plain strings.
    Returns (settings, report, number of lines the front matter takes, 0 if none)."""
    rep = Report()
    settings: Dict[str, object] = {}
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return settings, rep, 0
    end = next((k for k in range(1, len(lines)) if lines[k].strip() == "---"), None)
    if end is None:
        rep.err("line 1", "front matter is never closed with '---'")
        return settings, rep, len(lines)

    def scalar(v: str, i: int) -> Optional[str]:
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
            return v[1:-1]
        if v and (v[0] in "[]{}&*!|>%@`" or " #" in v):
            rep.err(f"line {i}", f"'{v}' uses YAML syntax specmaker does not read; write a plain or quoted string")
            return None
        return v

    key: Optional[str] = None
    for i in range(1, end):
        ln, no = lines[i], i + 1
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z][\w-]*):(?:\s+(.*?))?\s*$", ln)
        if m:
            key, val = m.group(1), (m.group(2) or "")
            if key not in FRONT_KEYS:
                rep.err(f"line {no}", f"unknown front matter key '{key}' (allowed: {', '.join(FRONT_KEYS)})")
                key = None
            elif key in settings:
                rep.err(f"line {no}", f"'{key}' is set twice")
                key = None
            elif FRONT_KEYS[key] == "list":
                if val in ("", "[]"):
                    settings[key] = []
                else:
                    rep.err(f"line {no}", f"'{key}' is a list: put one '  - item' per line under '{key}:'")
                    key = None
            else:
                s = scalar(val, no) if val else None
                if val and s is not None:
                    settings[key] = s
                elif not val:
                    rep.err(f"line {no}", f"'{key}' needs a value")
            continue
        m = re.match(r"^\s+-\s+(.+?)\s*$", ln)
        if m and key and isinstance(settings.get(key), list):
            s = scalar(m.group(1), no)
            if s is not None:
                settings[key].append(s)  # type: ignore[union-attr]
            continue
        rep.err(f"line {no}", "front matter takes only 'key: value' lines and '  - item' lists "
                "(no nesting, anchors or multi-line strings)")
    return settings, rep, end + 1


def parse_components(text: str, delta: bool) -> Tuple[List[Component], Report, Dict[str, object], int]:
    """Parse component blocks. Returns (components, report, front matter settings, front matter lines)."""
    settings, rep, n_fm = parse_front_matter(text)
    comps: List[Component] = []
    section = "OTHER"
    cur: Optional[Component] = None
    field = ""
    sk = Skipper()
    fence_line = 0
    for i, line in enumerate(text.splitlines(), 1):
        if i <= n_fm:
            continue
        was_fenced = bool(sk.fence)
        if sk.skip(line):
            if sk.fence and not was_fenced:
                fence_line = i
            if cur:
                cur.lines.append(line)
            continue
        if re.match(r"^#{1,2}\s", line):
            cur, field = None, ""
            m = COMP_SECTION_RE.match(line)
            if m and not delta:
                rep.err(f"line {i}", f"'{line.strip()}' belongs in a change's system delta, not the living map")
            section = (m.group(1).upper() if (m and delta) else
                       "LIVING" if (not delta and re.match(r"^##\s+Components\s*$", line, re.I)) else "OTHER")
            continue
        if COMP_LOOSE_RE.match(line):
            m = COMP_RE.match(line)
            name = m.group(1).strip() if m else ""
            if section == "OTHER":
                rep.err(f"line {i}", f"component '{name}' is outside "
                        + ("an ADDED, MODIFIED or REMOVED Components section" if delta else "'## Components'"))
            cur, field = Component(name, section, i), ""
            cur.lines.append(line)
            comps.append(cur)
            continue
        if not cur:
            continue
        cur.lines.append(line)
        if re.match(r"^#{3,6}\s", line):
            rep.err(f"line {i}", f"heading '{line.strip()[:60]}' inside component '{cur.name}' would be hidden "
                    f"from checks; use '- Field: value' bullets")
            continue
        m = COMP_FIELD_RE.match(line)
        if m:
            field = m.group(1).lower()
            if field in cur.fields:
                rep.err(f"line {i}", f"component '{cur.name}' sets '{m.group(1)}' twice")
            cur.fields[field] = m.group(2)
            if field in NESTED_FIELDS and strip_comments(m.group(2)).strip().lower() not in NONE_VALUES:
                rep.err(f"line {i}", f"list {field} as nested bullets under '- {m.group(1)}:', "
                        f"e.g. '  - {NESTED_FIELDS[field]}'")
            continue
        if re.match(r"^\s+[-*]\s+", line) and field in NESTED_FIELDS:
            g = GATE_RE.match(line)
            if not g:
                rep.err(f"line {i}", f"{field[:-1]} in '{cur.name}' must read '  - {NESTED_FIELDS[field]}'")
            elif field == "gates":
                cur.gates.append((g.group(1).strip(), g.group(2).strip()))
            else:
                cur.contracts.append((g.group(1).strip(), norm_path(g.group(2))))
            continue
        if re.match(r"^[-*]\s+", line):
            field = ""
            rep.warn(f"line {i}", f"'{line.strip()[:50]}' in component '{cur.name}' is not a component field "
                     f"(Kind, Path, Capabilities, Depends on, Supports, Uses, Contracts, Gates); it is kept but not checked")
    if sk.fence:
        rep.err(f"line {fence_line}", "code block is never closed; everything after it is ignored")
    return comps, rep, settings, n_fm


def lint_component(c: Component, rep: Report, where: str) -> None:
    if not COMP_NAME_RE.fullmatch(c.name):
        rep.err(where, f"component name '{c.name}' must be kebab-case (lib-a, app-b)")
    if c.section == "REMOVED":
        if strip_comments(c.fields.get("reason", "")).strip().lower() in NONE_VALUES:
            rep.err(where, f"REMOVED component '{c.name}' needs a '- Reason: ...' line")
        return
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
        rep.err(where, f"{kind} '{c.name}' must own at least one capability (its behaviour lives in specs)"
                + (", or, as a library of shared definitions, list them under Contracts" if kind == "library" else ""))
    for cap in c.capabilities:
        if not CAP_RE.fullmatch(cap):
            rep.err(where, f"component '{c.name}': capability '{cap}' must be kebab-case segments (area/feature)")
    if c.supports and kind and kind not in SUPPORT_KINDS:
        rep.err(where, f"{kind} '{c.name}' cannot have Supports: only tools and scripts support other components "
                f"(a code dependency goes under Depends on)")
    names = [g for g, _ in c.gates]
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


OUTSIDE_CHANGE = " (not part of this change: fix it in specmaker/system.md; `system --lint`)"


def flag(rep: Report, where: str, msg: str, names: List[str], focus: Optional[set]) -> None:
    """Error when the problem involves a component in `focus` (None: every component counts),
    otherwise a warning: a change is not blocked by map problems it did not cause."""
    if focus is None or set(names) & focus:
        rep.err(where, msg)
    else:
        rep.warn(where, msg + OUTSIDE_CHANGE)


def build_map(text: str, where: str, focus: Optional[set] = None) -> Tuple[SystemMap, Report]:
    """Parse and lint a whole (living or merged) map text. With `focus`, problems that involve
    no component in it are warnings (see `flag`)."""
    rep = Report()
    comps, prep, settings, n_fm = parse_components(text, delta=False)
    for e in prep.errors:
        flag(rep, where, e, [], focus)
    for w in prep.warnings:
        rep.warn(where, w)
    if not n_fm:
        flag(rep, where, "needs front matter: '---', 'schema: 1', 'shared:' (list), '---' at the top", [], focus)
    elif settings.get("schema") != SCHEMA_VERSION:
        flag(rep, where, f"front matter needs 'schema: {SCHEMA_VERSION}' (got '{settings.get('schema', '')}')",
             [], focus)
    seen = set()
    for c in comps:
        if c.name in seen:
            flag(rep, where, f"component '{c.name}' is defined more than once", [c.name], focus)
        seen.add(c.name)
        one = Report()
        lint_component(c, one, where)
        for e in one.errors:
            flag(rep, where, e.split(": ", 1)[1], [c.name], focus)
    return SystemMap(settings, comps), rep


def find_cycle(graph: Dict[str, List[str]]) -> Optional[List[str]]:
    state: Dict[str, int] = {}

    def visit(n: str, path: List[str]) -> Optional[List[str]]:
        state[n] = 1
        for d in graph.get(n, []):
            if state.get(d) == 1:
                return path[path.index(d):] + [d]   # the cycle itself, without the way in
            if d in graph and not state.get(d):
                hit = visit(d, path + [d])
                if hit:
                    return hit
        state[n] = 2
        return None

    for n in sorted(graph):
        if not state.get(n):
            hit = visit(n, [n])
            if hit:
                return hit
    return None


def check_map(m: SystemMap, ws: Workspace, caps: set, where: str, disk: bool,
              focus: Optional[set] = None) -> Report:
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
    owner: Dict[str, str] = {}
    for c in comps.values():
        for cap in c.capabilities:
            if cap in owner:
                bad(f"capability '{cap}' is owned by both '{owner[cap]}' and '{c.name}'", owner[cap], c.name)
            owner.setdefault(cap, c.name)
            if CAP_RE.fullmatch(cap) and cap not in caps:
                bad(f"component '{c.name}' owns capability '{cap}', which has no living spec "
                    f"and no delta spec in this change", c.name)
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
        cyc = find_cycle({c.name: [x for x in getattr(c, rel) if x in comps] for c in comps.values()})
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


NEW_MAP_FRONT = "---\nschema: 1\nshared: []\n---\n"


def living_capabilities(ws: Workspace) -> set:
    return {f.parent.relative_to(ws.specs).as_posix() for f in ws.specs.rglob("spec.md")} if ws.specs.is_dir() else set()


def living_system(ws: Workspace) -> Tuple[Optional[SystemMap], Report]:
    if not ws.system.is_file():
        return None, Report()
    return build_map(read(ws.system), SYSTEM_FILE)


def shared_owns(path: str, shared: List[str]) -> bool:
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


def owner_of(path: str, m: SystemMap) -> Optional[str]:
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


def unowned(paths: List[str], m: SystemMap) -> List[str]:
    out = []
    for p in paths:
        prefix = re.split(r"[*?\[]", p)[0].rstrip("/")
        if prefix and owner_of(prefix, m) is None and not shared_owns(p, m.shared):
            out.append(p)
    return out


def system_dependents(m: SystemMap, names: set) -> Tuple[List[str], List[str]]:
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


GATE_RE = re.compile(r"^\s*[-*]\s+\**([A-Za-z][\w .-]*?)\**\s*:\s*`([^`]+)`\s*$")

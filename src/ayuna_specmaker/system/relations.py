"""The rules between components: paths, capability owners, relationships and the files on disk."""

from __future__ import annotations

from ..model.workspace import Workspace
from ..util import Report, find_cycle
from .map import GLOB_CHARS, KIND_PATH, Component, SystemMap, inside, path_problem, shared_owns
from .page import CAP_RE, flag


class _Check:
    """With `focus`, problems that involve no component in it are warnings (see `flag`)."""

    def __init__(self, m: SystemMap, where: str, focus: set | None) -> None:
        self.m, self.where, self.focus, self.rep = m, where, focus, Report()
        self.plain_shared = [s for s in m.shared if not any(ch in s for ch in GLOB_CHARS) and not path_problem(s)]

    def bad(self, msg: str, *names: str) -> None:
        flag(self.rep, self.where, msg, list(names), self.focus)

    def paths(self) -> None:
        def label(name: str, path: str) -> str:
            return f"component '{name}'" if name else f"shared path '{path}'"
        for s in self.m.shared:
            problem = path_problem(s, globs=True)
            if problem:
                self.bad(f"shared path {problem}")
        named = [(c.path, c.name) for c in self.m.comps.values() if c.path and not path_problem(c.path)]
        named += [(s, "") for s in self.plain_shared]
        for k, (pa, na) in enumerate(named):
            for pb, nb in named[k + 1:]:
                if "." in (pa, pb) and not (na and nb):
                    continue        # a root component owns what no shared path claims (see owner_of)
                if inside(pa, pb) or inside(pb, pa):
                    self.bad(f"{label(na, pa)} ({pa}) and {label(nb, pb)} ({pb}) overlap: a path belongs to exactly "
                        f"one component", *[x for x in (na, nb) if x])

    def owners(self, caps: set) -> None:
        owner: dict[str, str] = {}
        for c in self.m.comps.values():
            for cap in c.capabilities:
                if cap in owner:
                    self.bad(f"capability '{cap}' is owned by both '{owner[cap]}' and '{c.name}'", owner[cap], c.name)
                owner.setdefault(cap, c.name)
                if CAP_RE.fullmatch(cap) and cap not in caps:
                    self.bad(f"component '{c.name}' owns capability '{cap}', which has no page in the "
                        f"master and none in this change", c.name)

    def links(self) -> None:
        comps = self.m.comps
        for c in comps.values():
            for d in c.depends:
                if d == c.name:
                    self.bad(f"component '{c.name}' depends on itself", c.name)
                elif d not in comps:
                    self.bad(f"component '{c.name}' depends on unknown component '{d}'", c.name, d)
                elif comps[d].kind != "library":
                    self.bad(f"component '{c.name}' depends on {comps[d].kind or 'component'} '{d}': "
                        f"only libraries can be code dependencies", c.name, d)
            for t in c.supports:
                if t == c.name:
                    self.bad(f"component '{c.name}' supports itself", c.name)
                elif t not in comps:
                    self.bad(f"component '{c.name}' supports unknown component '{t}'", c.name, t)
        for rel, label in (("depends", "Depends on"), ("supports", "Supports")):
            cyc = find_cycle({c.name: [x for x in getattr(c, rel) if x in comps] for c in comps.values()}, self.focus)
            if cyc:
                self.bad(f"{label} cycle: {' -> '.join(cyc)}", *cyc)

    def contracts(self) -> None:
        comps = self.m.comps
        for c in comps.values():
            for n, cp in c.contracts:
                if path_problem(cp):
                    continue
                if not (c.path and not path_problem(c.path) and inside(cp, c.path)) and not shared_owns(cp, self.m.shared):
                    self.bad(f"component '{c.name}': contract '{n}' ({cp}) must lie inside the component or a shared path",
                        c.name)
            for u in c.uses:
                t, _, n = u.partition("/")
                if t == c.name:
                    self.bad(f"component '{c.name}' uses its own contract '{u}'", c.name)
                elif t not in comps:
                    self.bad(f"component '{c.name}' uses '{u}' of unknown component '{t}'", c.name, t)
                elif n not in dict(comps[t].contracts):
                    self.bad(f"component '{c.name}' uses '{u}', but '{t}' has no contract named '{n}'", c.name, t)

    def disk(self, ws: Workspace) -> None:
        for c in self.m.comps.values():
            self._on_disk(ws, c)
        for s in self.plain_shared:
            if not (ws.project / s).exists():
                self.rep.warn(self.where, f"shared path '{s}' does not exist")

    def _on_disk(self, ws: Workspace, c: Component) -> None:
        if not c.path or path_problem(c.path) or c.kind not in KIND_PATH:
            return
        p = ws.project / c.path
        want = KIND_PATH[c.kind]
        if not p.exists():
            self.bad(f"component '{c.name}': {c.path} does not exist", c.name)
        elif want == "folder" and not p.is_dir():
            self.bad(f"{c.kind} '{c.name}': {c.path} must be a folder (a single-file component is a script)", c.name)
        elif want == "file" and not p.is_file():
            self.bad(f"script '{c.name}': {c.path} must be one file (a folder of supporting code is a tool)", c.name)
        for n, cp in c.contracts:
            if not path_problem(cp) and not (ws.project / cp).exists():
                self.bad(f"component '{c.name}': contract '{n}' ({cp}) does not exist", c.name)


def check_map(m: SystemMap, ws: Workspace, caps: set, where: str, disk: bool, focus: set | None = None) -> Report:
    check = _Check(m, where, focus)
    check.paths()
    check.owners(caps)
    check.links()
    check.contracts()
    if disk:
        check.disk(ws)
    return check.rep

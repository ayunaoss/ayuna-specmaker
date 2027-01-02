"""The rules between components: paths, capability owners, relationships and the files on disk."""

from __future__ import annotations

from ..model.workspace import HERE, Workspace
from ..util import Report, find_cycle
from .component import CAP_RE, OWNS_CAPABILITY
from .map import GLOB_CHARS, KIND_PATH, Component, Place, SystemMap, inside, path_problem, shared_owns
from .order import needs
from .page import flag


class _Check:
    """With `focus`, problems that involve no component in it are warnings (see `flag`)."""

    def __init__(self, m: SystemMap, where: str, focus: set | None) -> None:
        self.m, self.where, self.focus, self.rep = m, where, focus, Report()
        self.plain_shared = [s for s in m.shared if not any(ch in s for ch in GLOB_CHARS) and not path_problem(s)]

    def bad(self, msg: str, *names: str) -> None:
        flag(self.rep, self.where, msg, list(names), self.focus)

    def paths(self) -> None:
        def label(p: Place | None, path: str) -> str:
            return f"{'implementation' if p.named else 'component'} '{p.name}'" if p else f"shared path '{path}'"
        for s in self.m.shared:
            problem = path_problem(s, globs=True)
            if problem:
                self.bad(f"shared path {problem}")
        named: list[tuple[str, Place | None]] = [(x, p) for p in self.m.every_place() for x in p.folders if not path_problem(x)]
        named += [(s, None) for s in self.plain_shared]
        for k, (pa, na) in enumerate(named):
            for pb, nb in named[k + 1:]:
                if (na.project if na else self.m.here) != (nb.project if nb else self.m.here):
                    continue        # paths of different projects have nothing to do with each other
                if ("." in (pa, pb) and not (na and nb)) or (na and na is nb):
                    continue        # one at the root owns what no shared path claims (see place_of)
                if inside(pa, pb) or inside(pb, pa):
                    what = "implementation" if any(x and x.named for x in (na, nb)) else "component"
                    self.bad(f"{label(na, pa)} ({pa}) and {label(nb, pb)} ({pb}) overlap: a path belongs to exactly "
                        f"one {what}", *[x for p in (na, nb) if p for x in p.covers])

    def places(self, ids: dict[str, set[str]]) -> None:
        """The implementations cover each requirement of each component that they name. `ids`: component -> its requirements."""
        for p in self.m.named.values():
            if not p.covers:
                self.bad(f"implementation '{p.name}' needs '- Covers: <component>'", *self.m.comps)
            if p.name in self.m.comps and p.name not in p.covers:
                self.bad(f"implementation '{p.name}' has the name of a component that it doesn't cover: give it another name", p.name, *p.covers)
            for name, some in p.covers.items():
                if name not in self.m.comps:
                    self.bad(f"implementation '{p.name}' covers unknown component '{name}'", *p.covers)
                for x in some:
                    if x not in ids.get(name, set()):
                        self.bad(f"implementation '{p.name}' covers {x}, which is no requirement of '{name}'", name)
        for name in self.m.comps:
            found = self.m.places(name)
            if left := sorted(x for x in ids.get(name, ()) if not any(p.takes(name, x) for p in found)):
                self.bad(f"{', '.join(left)} of '{name}' {'is' if len(left) == 1 else 'are'} built nowhere: name {'it' if len(left) == 1 else 'them'} under Covers "
                         f"of an implementation ({', '.join(p.name for p in found)})", name)

    def owners(self, caps: set) -> None:
        """A component owns the capabilities that have a page in its folder. The field Capabilities may say so too."""
        for c in self.m.comps.values():
            own = {cap.split("/", 1)[1] for cap in caps if cap.startswith(f"{c.name}/")}
            # a library may instead be a contract library: shared definitions with no behaviour of its own
            if c.kind in OWNS_CAPABILITY and not own and not (c.kind == "library" and c.contracts):
                self.bad(f"{c.kind} '{c.name}' needs at least one capability: a page {c.name}/<capability>.md with its behaviour"
                         + (", or, as a library of shared definitions, its Contracts" if c.kind == "library" else ""), c.name)
            if "capabilities" not in c.fields:
                continue
            for cap in sorted({x for x in c.capabilities if CAP_RE.fullmatch(x)} - own):
                self.bad(f"component '{c.name}' names the capability '{cap}', which has no page {c.name}/{cap}.md in the "
                         f"master and none in this change", c.name)
            if more := sorted(own - set(c.capabilities)):
                self.rep.warn(self.where, f"component '{c.name}' doesn't name {', '.join(more)} under Capabilities: its folder decides, so that line can go")

    def links(self) -> None:
        comps = self.m.comps
        for c in comps.values():
            for d in c.depends:
                if d == c.name:
                    self.bad(f"component '{c.name}' depends on itself", c.name)
                elif d not in comps:
                    self.bad(f"component '{c.name}' depends on unknown component '{d}'", c.name, d)
            for t in c.supports:
                if t == c.name:
                    self.bad(f"component '{c.name}' supports itself", c.name)
                elif t not in comps:
                    self.bad(f"component '{c.name}' supports unknown component '{t}'", c.name, t)
        if cyc := find_cycle({c.name: [x for x in needs(c) if x in comps] for c in comps.values()}):
            # also when a change didn't cause it: no component in it could ever be built before the others
            self.rep.err(self.where, f"{' -> '.join(cyc)}: these components need each other through Depends on and Uses, so none could be built first. "
                         "Move what they share into a library that both depend on")
        if cyc := find_cycle({c.name: [x for x in c.supports if x in comps] for c in comps.values()}, self.focus):
            self.bad(f"Supports cycle: {' -> '.join(cyc)}", *cyc)

    def contracts(self) -> None:
        comps = self.m.comps
        for c in comps.values():
            for n, cp in c.contracts:
                if path_problem(cp) or self.m.here != HERE:        # the design project checks that, with its own shared paths
                    continue
                places = self.m.places(c.name)
                if not any(inside(cp, x) for p in places for x in p.folders if not path_problem(x)) and not shared_owns(cp, self.m.shared):
                    self.bad(f"component '{c.name}': contract '{n}' ({cp}) must lie inside the component{' (' + ', '.join(p.name for p in places) + ')' if places[0].named else ''} or a shared path",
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
        for p in self.m.all_places():
            for x in p.folders if p.named else ():
                if p.built and not path_problem(x) and not (ws.project / x).exists():
                    self.bad(f"implementation '{p.name}': {x} does not exist", *p.covers)
        for s in self.plain_shared:
            if not (ws.project / s).exists():
                self.rep.warn(self.where, f"shared path '{s}' does not exist")

    def _on_disk(self, ws: Workspace, c: Component) -> None:
        if not c.built or c.kind not in KIND_PATH:      # only its design is signed yet
            return
        p, want, mine = ws.project / c.path, KIND_PATH[c.kind], [x for x in self.m.places(c.name) if x.project == self.m.here]
        if not mine or mine[0].named:
            pass
        elif not c.path or path_problem(c.path):
            return
        elif not p.exists():
            self.bad(f"component '{c.name}': {c.path} does not exist", c.name)
        elif want == "folder" and not p.is_dir():
            self.bad(f"{c.kind} '{c.name}': {c.path} must be a folder (a single-file component is a script)", c.name)
        elif want == "file" and not p.is_file():
            self.bad(f"script '{c.name}': {c.path} must be one file (a folder of supporting code is a tool)", c.name)
        for n, cp in c.contracts:
            here = any(inside(cp, x) for p in mine for x in p.folders if not path_problem(x)) or self.m.here == HERE and shared_owns(cp, self.m.shared)
            if here and not path_problem(cp) and not (ws.project / cp).exists():
                self.bad(f"component '{c.name}': contract '{n}' ({cp}) does not exist", c.name)


    def carried(self) -> None:
        """An implementation names the file of a contract that one of its components exposes or uses, in its own folders."""
        for p in self.m.named.values():
            for key, x in p.contracts.items():
                owner, _, name = key.partition("/")
                if owner not in self.m.comps or name not in dict(self.m.comps[owner].contracts):
                    if owner in self.m.comps or owner in p.covers or self.m.here == HERE:
                        self.bad(f"implementation '{p.name}' names the contract '{key}', which no component lists under Contracts", *p.covers)
                elif owner not in p.covers and not any(key in self.m.comps[c].uses or owner in self.m.comps[c].depends for c in p.covers if c in self.m.comps):
                    self.bad(f"implementation '{p.name}' names the contract '{key}', and none of its components exposes or uses it", *p.covers)
                if not any(inside(x.path, f) for f in p.folders if not path_problem(f)):
                    self.bad(f"implementation '{p.name}': the file of the contract '{key}' ({x.path}) must lie in its folders", *p.covers)


def check_map(m: SystemMap, ws: Workspace, caps: set, ids: dict[str, set[str]], where: str, disk: bool, focus: set | None = None) -> Report:
    check = _Check(m, where, focus)
    check.paths()
    check.places(ids)
    check.owners(caps)
    check.links()
    check.contracts()
    check.carried()
    if disk:
        check.disk(ws)
    return check.rep

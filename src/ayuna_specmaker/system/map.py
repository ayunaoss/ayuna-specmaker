"""The system map: components, and who owns a path.

Each component has its folder in docs/design/ and its block on the page <component>/index.md there. A change edits that through
section 8 of its record. Before the first one is described, none of this applies (`guide system-map`).
"""

from __future__ import annotations

import fnmatch
import re
from typing import NamedTuple

from ..markdown import strip_comments
from ..model.workspace import HERE

KIND_PATH = {"library": "folder", "application": "folder", "tool": "folder", "script": "file"}
NONE_VALUES = {"", "-", "—", "–", "none", "n/a"}
GLOB_CHARS = "*?["
COMP_NAME_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


class Component:
    def __init__(self, name: str) -> None:
        self.name = name
        self.fields: dict[str, str] = {}
        self.gates: list[tuple[str, str, str]] = []  # (name, command, results file or "")
        self.contracts: list[tuple[str, str]] = []   # (name, path)
        self.built = True                            # false: only its design is signed yet
        self.owns: list[str] = []                    # the capabilities with a page in its folder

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


class Carried(NamedTuple):
    """The file of an implementation that carries a signed contract."""

    path: str
    copy: bool              # false: generated from it, or in another form


class Place:
    """An implementation: where one or more components are built. A component that none names is built in its Path alone."""

    def __init__(self, name: str, folders: list[str], covers: dict[str, tuple[str, ...]], named: bool = True) -> None:
        self.name, self.folders, self.covers, self.named = name, folders, covers, named      # covers: component -> its requirements, () for all
        self.project = HERE                          # the project with its code
        self.contracts: dict[str, Carried] = {}      # '<component>/<contract>' -> where its signed file is carried
        self.gates: list[tuple[str, str, str]] = []
        self.built = True                            # false: nothing of it has to be there yet

    @property
    def label(self) -> str:
        """What stands for it in the tables of a record and in statements."""
        return self.name if self.named else ", ".join(self.folders)

    def takes(self, component: str, requirement: str) -> bool:
        return component in self.covers and (not self.covers[component] or requirement in self.covers[component])


class SystemMap:
    def __init__(self, shared: list[str], comps: list[Component], places: list[Place] | None = None, here: str = HERE) -> None:
        self.shared, self.here = shared, here        # here: the name of the project that looks at the map
        self.named = {p.name: p for p in places or []}
        self.comps: dict[str, Component] = {}
        for c in comps:
            self.comps.setdefault(c.name, c)

    def places(self, name: str) -> list[Place]:
        """Every implementation of a component."""
        c = self.comps[name]
        if found := [p for p in self.named.values() if name in p.covers]:
            return found
        own = Place(name, [c.path] if c.path else [], {name: ()}, named=False)
        own.gates, own.built = c.gates, c.built
        return [own]

    def every_place(self) -> list[Place]:
        """In all projects."""
        return [*self.named.values(), *(p for x in self.comps for p in self.places(x) if not p.named)]

    def all_places(self) -> list[Place]:
        """Every implementation in this project: the only ones whose folders can be seen here."""
        return [p for p in self.every_place() if p.project == self.here]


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


def place_of(path: str, m: SystemMap) -> Place | None:
    """The implementation of this project that a path or pattern belongs to, or None. One at the root (`.`) owns only what no shared path claims."""
    path, root = re.split(r"[*?\[]", path)[0].rstrip("/") or ".", None
    for p in m.all_places():
        if any(x != "." and inside(path, x) for x in p.folders):
            return p
        root = p if "." in p.folders else root
    return None if shared_owns(path, m.shared) else root


def owner_of(path: str, m: SystemMap) -> str | None:
    """In words: the component, or the implementation with its components, 'shared' for shared paths, or None."""
    p = place_of(path, m)
    return (f"{', '.join(p.covers)} ({p.name})" if p.named else p.name) if p else "shared" if shared_owns(path, m.shared) else None


def owners_of(paths: list[str], m: SystemMap | None) -> list[str]:
    """The components that these paths and patterns belong to. A path in an implementation of several belongs to all of them."""
    return sorted({x for path in paths if (p := place_of(path, m)) for x in p.covers if x in m.comps}) if m else []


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

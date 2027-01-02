"""The settings in project.md that checks rely on: shared paths, gates, who signs, the main branch and the repositories. Nobody signs them,
so they are never edited beside the work that they check (design 8.5, rule 5)."""

from __future__ import annotations

import re
from typing import NamedTuple

from ..markdown import scan
from ..model.blocks import IMPLEMENTATIONS, component_page, kind_of, read_page
from .charter import OF_COMPONENT_RE, SHARED_PATHS
from .places import read_places

GATES = "quality gates"
DECIDE = ("human gates", "main branch")
SETTING_RE = re.compile(r"([^:]+):\s*(.*)")
NOT_YET = "none yet"           # a first URL is no change of one


class Guarded(NamedTuple):
    shared: frozenset[str]
    gates: dict[str, tuple[str, ...]]       # component -> its lines
    settings: dict[str, str]                # what decides who signs, what is compared and what every sprint runs


def guarded(text: str) -> Guarded:
    """Read line by line, so also a line that no check understands counts."""
    shared, gates, settings, section, name = set[str](), dict[str, tuple[str, ...]](), dict[str, str](), "", ""
    for x in scan(text):
        line = x.seen.strip()
        if x.kind or not line:
            continue
        if 0 < x.shape.level <= 2:
            section, name = x.shape.title.lower(), ""
        elif section == SHARED_PATHS:
            shared.add(line)
        elif section == GATES and x.shape.level:
            name = m[1] if x.shape.level == 3 and (m := OF_COMPONENT_RE.fullmatch(x.shape.title)) else line
        elif section == GATES and name:
            gates[name] = (*gates.get(name, ()), line)
        if x.shape.entry and (m := SETTING_RE.fullmatch(x.shape.entry)) and not x.shape.level:
            key = m[1].strip("*_` ").lower()
            if (section == GATES and not name) or section == "projects" or key in DECIDE:
                settings[key if section != GATES else f"gate {key}"] = m[2].strip()
    return Guarded(frozenset(shared), gates, settings)


def with_gates(paths: set[str], implementations: str) -> set[str]:
    """What can have gates of its own: the implementations, and the components that none of them covers. `paths`: the pages in
    docs/design/, `implementations`: the text of that page, or ""."""
    places = read_places({IMPLEMENTATIONS: read_page(IMPLEMENTATIONS, implementations)[0]}) if implementations else []
    comps = {p.split("/")[0] for p in paths if kind_of(p) == "component" and p == component_page(p.split("/")[0])}
    return comps - {x for p in places for x in p.covers} | {p.name for p in places}


def guarded_edits(before: str, now: str, both: set[str]) -> list[str]:
    """What was edited, in words. `both`: the components and implementations that were there before and still are. The gates of a component that comes
    or goes belong to that work, and before the first component no check uses these settings."""
    if not both:
        return []
    old, new = guarded(before), guarded(now)
    return [*(["shared paths"] if old.shared != new.shared else []),
            *(f"'{x}'" for x, said in old.settings.items() if said and "replace with your test command" not in said and said != NOT_YET and new.settings.get(x, "") != said),
            *(f"gates of {name}" for name in sorted(both) if old.gates.get(name) != new.gates.get(name))]

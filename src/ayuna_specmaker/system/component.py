"""One component: its block on docs/design/<component>/index.md, and the rules for it alone."""

from __future__ import annotations

import re

from ..markdown import scan, strip_comments
from ..model.blocks import Block
from ..util import Report
from .map import COMP_NAME_RE, KIND_PATH, NONE_VALUES, Component, norm_path, path_problem

OWNS_CAPABILITY = ("library", "application")
SUPPORT_KINDS = ("tool", "script")
CAP_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*(/[a-z0-9]+(-[a-z0-9]+)*)*")
COMP_RE = re.compile(r"Component:\s*`?([^`]*?)`?")
COMP_FIELD_RE = re.compile(r"\**(Kind|Path|Capabilities|Depends on|Supports|Uses|Contracts|Gates)\**\s*:\s*(.*)", re.IGNORECASE)
# a bullet that means one of the fields, and says it in other words
ALIKE_RE = re.compile(r"\W*(?:depend|need|requir|use|consum|contract|interface|support|kind|type|path|folder|capabilit)[\w ]*\W*:", re.IGNORECASE)
NESTED_FIELDS = {"contracts": "<name>: `<path>`"}
CONTRACT_KEY_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*/[a-z0-9]+(?:-[a-z0-9]+)*")
NESTED_RE = re.compile(r"\**([A-Za-z][\w .-]*?)\**\s*:\s*(`.*`)")



def read_component(b: Block) -> tuple[Component | None, Report]:
    """The component in a block of the group "Component". Line numbers are those of the file."""
    rep = Report()
    lines = scan(b.text)
    m = COMP_RE.fullmatch(lines[0].shape.title) if lines[0].shape.level == 3 else None
    if not m:
        rep.err(f"line {b.line}", f"'{lines[0].text.strip()}' must read '### Component: <name>'")
        return None, rep
    c, field, last = Component(m.group(1).strip()), "", 0
    for x in lines[1:]:
        if x.kind:
            continue
        line, entry, nested, at = x.seen, x.shape.entry, x.shape.indent > 0, f"line {b.line + x.no - 1}"
        if x.shape.level >= 3:
            rep.err(at, f"heading '{line.strip()[:60]}' inside component '{c.name}' would be hidden "
                        f"from checks; use '- Field: value' bullets")
            continue
        m = None if nested else COMP_FIELD_RE.fullmatch(entry)
        if m:
            last = x.no
            field = m.group(1).lower()
            if field in c.fields:
                rep.err(at, f"component '{c.name}' sets '{m.group(1)}' twice")
            c.fields[field] = m.group(2)
            if field == "gates":
                rep.err(at, f"the gates of a component stand in project.md: under '### {c.name}' in '## Quality Gates'")
            if field in NESTED_FIELDS and strip_comments(m.group(2)).strip().lower() not in NONE_VALUES:
                rep.err(at, f"list {field} as nested bullets under '- {m.group(1)}:', "
                            f"e.g. '    - {NESTED_FIELDS[field]}'")
        elif entry and nested and field in NESTED_FIELDS:
            g = NESTED_RE.fullmatch(entry)
            path = re.fullmatch(r"`([^`]+)`", g.group(2)) if g else None
            if not g or not path:
                rep.err(at, f"{field[:-1]} in '{c.name}' must read '    - {NESTED_FIELDS[field]}'")
            else:
                c.contracts.append((g.group(1).strip(), norm_path(path.group(1))))
        elif (entry and nested and field) or (line.strip() and not entry and field and x.no == last + 1):
            rep.err(at, f"'{line.strip()[:50]}' in component '{c.name}' isn't read: {field.capitalize()} stands on one line, with commas between")
            last = x.no
        elif entry and not nested and ALIKE_RE.match(entry):
            field = ""
            rep.err(at, f"'{line.strip()[:50]}' in component '{c.name}' isn't read: the fields are Kind, Path, Capabilities, Depends on, Supports, Uses and Contracts")
        elif entry and not nested:
            field = ""
            rep.warn(at, f"'{line.strip()[:50]}' in component '{c.name}' is not a component field "
                         f"(Kind, Path, Capabilities, Depends on, Supports, Uses, Contracts); it is kept but not checked")
    return c, rep


def lint_component(c: Component, rep: Report, where: str, built_in: list[str]) -> None:
    """`built_in`: the implementations that cover it."""
    if not COMP_NAME_RE.fullmatch(c.name):
        rep.err(where, f"component name '{c.name}' must be kebab-case (lib-a, app-b)")
    kind = c.kind
    if not kind:
        rep.err(where, f"component '{c.name}' needs '- Kind: library | application | tool | script'")
    elif kind not in KIND_PATH:
        rep.err(where, f"component '{c.name}': Kind '{kind}' must be library, application, tool or script")
    if built_in and "path" in c.fields:
        rep.err(where, f"component '{c.name}' has a Path, and implementations.md says that it is built in {', '.join(built_in)}: take Path out, so that one place says it")
    elif built_in:
        pass
    elif "path" not in c.fields:
        rep.err(where, f"component '{c.name}' needs '- Path: <folder>' (or the file, for a script), or an implementation that covers it")
    else:
        problem = path_problem(c.path)
        if problem:
            rep.err(where, f"component '{c.name}': Path {problem}")
        elif kind == "script" and c.path == ".":
            rep.err(where, f"script '{c.name}': Path must name the script file")
    for cap in c.capabilities:
        if not CAP_RE.fullmatch(cap):
            rep.err(where, f"component '{c.name}': capability '{cap}' must be kebab-case segments (area/feature)")
    if c.supports and kind and kind not in SUPPORT_KINDS:
        rep.err(where, f"{kind} '{c.name}' cannot have Supports: only tools and scripts support other components "
                f"(a code dependency goes under Depends on)")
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

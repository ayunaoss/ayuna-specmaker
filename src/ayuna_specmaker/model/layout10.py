"""The design as specmaker 1.0 laid it out, and how it becomes that of 1.1: one folder for each component (design 11.4).
`update` does it once, and `audit` repeats it, so it reads only texts and asks nothing."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import NamedTuple

from ..markdown import scan
from .blocks import CONTRACTS, INDEX, NAME, RESERVED, Block, Page, component_page, read_form, write_page
from .master import finish
from .workspace import Workspace

README, COMPONENTS, ROADMAP = "README.md", "components.md", "roadmap.md"
AREA_RE = re.compile(rf"areas/({NAME}(?:/{NAME})*)\.md")
FORMS = {README: (("Overview", "Structure", "Cross-cutting", "Technology and deployment", "Key decisions", "Not covered yet"), "Pages"),
         COMPONENTS: (("Shared paths", "Components"), ""),
         "areas": (("Overview", "Requirements", "Data", "Interfaces", "Flows and errors"), "")}
FIELD_RE = re.compile(r"\**([A-Z][\w ]*?)\**\s*:\s*(.*)")


class NewLayout(NamedTuple):
    pages: dict[str, str]                   # path in docs/design/ -> text
    shared: list[str]                       # lines for '## Shared Paths' in project.md
    gates: dict[str, list[str]]             # component -> lines for '### <component>' in its Quality Gates
    problems: list[str]


def is_old(ws: Workspace) -> bool:
    return (ws.design / README).is_file() and not (ws.design / INDEX).is_file()


def old_files(ws: Workspace) -> list[str]:
    """The pages of the old layout that are there."""
    areas = ws.design / "areas"
    found = sorted(f"areas/{f.relative_to(areas).as_posix()}" for f in areas.rglob("*.md") if f.is_file()) if areas.is_dir() else []
    return [p for p in (README, COMPONENTS) if (ws.design / p).is_file()] + [p for p in found if AREA_RE.fullmatch(p)]


def read_old(path: str, text: str) -> tuple[Page, list[tuple[int, str]]]:
    return read_form(text, *FORMS["areas" if AREA_RE.fullmatch(path) else path])


def owners(texts: Mapping[str, str]) -> tuple[dict[str, str], list[str]]:
    """(capability -> the component that lists it, all components)."""
    out, names = dict[str, str](), list[str]()
    for b in read_old(COMPONENTS, texts[COMPONENTS])[0].blocks if COMPONENTS in texts else ():
        if b.group == "Components":
            names.append(b.key)
            said = next((m[2] for x in scan(b.text) if not x.shape.indent and (m := FIELD_RE.fullmatch(x.shape.entry)) and m[1].lower() == "capabilities"), "")
            out |= {cap.strip(" `"): b.key for cap in said.split(",") if cap.strip(" `")}
    return out, names


def capabilities(texts: Mapping[str, str]) -> list[str]:
    return [m[1] for p in texts if (m := AREA_RE.fullmatch(p))]


def new_layout(texts: Mapping[str, str], chosen: Mapping[str, str], described: Mapping[str, str]) -> NewLayout:
    """`chosen`: the component that a person named for each capability without one. `described`: the blocks of components that
    are new with that. Every other block keeps its text, except that gates and shared paths go to project.md."""
    out, shared, gates, problems = dict[str, Page](), list[str](), dict[str, list[str]](), list[str]()
    listed = owners(texts)[0]
    for name, text in described.items():
        out[component_page(name)] = Page(name, (Block("Component", text),))
    for path, text in texts.items():
        page, odd = read_old(path, text)
        problems += [f"docs/design/{path} line {no}: {what}" for no, what in odd]
        if path == README:
            out[INDEX] = page._replace(listed=())
        elif path == COMPONENTS:
            for b in page.blocks:
                if b.group != "Components":
                    shared += [x.strip() for x in b.text.splitlines()[1:] if x.strip()]
                    continue
                if not re.fullmatch(NAME, b.key) or b.key in RESERVED:
                    problems.append(f"a component can't be called '{b.key}' any more, because docs/design/ has a page or folder of that name")
                kept, own = _without_gates(b)
                out[component_page(b.key)] = Page(b.key, (kept._replace(group="Component"),))
                if own:
                    gates[b.key] = own
    for cap in capabilities(texts):
        name = listed.get(cap) or chosen.get(cap, "")
        if component_page(name) not in out:
            problems.append(f"the capability '{cap}' needs a component")
        elif cap.split("/")[0] == CONTRACTS or cap.split("/")[-1] == "index":
            problems.append(f"the capability '{cap}' can't keep its name, because the folder of a component has a page or folder called so")
        else:
            out[f"{name}/{cap}.md"] = read_old(f"areas/{cap}.md", texts[f"areas/{cap}.md"])[0]
    return NewLayout({} if problems else {p: write_page(p, page) for p, page in finish(out, ()).items()}, shared, gates, problems)


def _without_gates(b: Block) -> tuple[Block, list[str]]:
    """(the block without its gates, the lines of the gates)."""
    kept, own, inside = list[str](), list[str](), False
    for x in scan(b.text):
        m = None if x.shape.indent else FIELD_RE.fullmatch(x.shape.entry)
        inside = m[1].lower() == "gates" if m else inside and (not x.text.strip() or x.text[:1].isspace())
        if not inside:
            kept.append(x.text)
        elif not m and x.text.strip():
            own.append(x.text.strip())
    return (b._replace(text="\n".join(kept).rstrip() + "\n") if len(kept) < len(b.text.splitlines()) else b), own


def new_charter(text: str, new: NewLayout) -> str:
    """project.md with the shared paths and the gates of the components."""
    for name, lines in new.gates.items():
        text = _append(text, "Quality Gates", ["", f"### {name}", "", *lines])
    return _append(text, "Shared Paths", new.shared) if new.shared else text


def _append(text: str, section: str, lines: list[str]) -> str:
    rows, at, end = text.splitlines(), None, len(text.splitlines())
    for x in scan(text):
        if not 0 < x.shape.level <= 2:
            continue
        if at is not None:
            end = x.no - 1
            break
        if x.shape.title.lower() == section.lower():
            at = x.no
    if at is None:
        return text.rstrip() + "\n\n" + "\n".join([f"## {section}", "", *lines]).replace("\n\n\n", "\n\n") + "\n"
    while end > at and not rows[end - 1].strip():
        end -= 1
    after = rows[end:]
    return "\n".join([*rows[:end], *([""] if end == at else []), *lines, *after]).rstrip() + "\n"

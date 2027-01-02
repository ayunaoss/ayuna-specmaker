"""What the kind of a change means for its files: the record it starts with, its row, and a kind that changes later
(design 4.1)."""

from __future__ import annotations

import re

from .markdown import scan, text_lines
from .model.record import NAMES, OF_KIND, parse_record, record_file, split_record
from .model.roadmap import HEADER, ROADMAP_FILE, living_roadmap, roadmap_progress
from .model.workspace import Change, Workspace
from .rows import own_row, plan_now, signed_plan
from .util import TEMPLATES, has_content, read, write_text

TRACK_OF = {"roadmap": "full", "spike": "lite"}     # these kinds have no choice
ASIDE = "aside.md"


def template(kind: str, track: str) -> str:
    """The body of a new record."""
    def of(name: str) -> dict[int, str]:
        return raw_sections(split_record(read(TEMPLATES / f"record-{name}.md"))[1])
    parts = of(kind) if kind in ("spike", "build") else of(track) | (of(kind) if kind == "design" else {})
    return "".join(text for n, text in parts.items() if n in OF_KIND[kind])


def raw_sections(body: str) -> dict[int, str]:
    """Number -> the section word for word, with its heading."""
    lines, at = text_lines(body), dict[int, int]()
    for x in scan(body):
        if x.shape.level == 2 and 8 not in at and (m := re.fullmatch(r"(?:(\d)\.\s+)?(\S.*)", x.shape.title)):
            n = next((k for k, name in NAMES.items() if name.lower() == m[2].lower()), 0)
            if n and n not in at:
                at[n] = x.no - 1
    ends = [*list(at.values())[1:], len(lines)]
    return {n: "".join(lines[a:b]) for (n, a), b in zip(at.items(), ends, strict=True)}


def reshape(c: Change, kind: str, track: str) -> list[str]:
    """Gives the record the sections of another kind. What it has no place for goes to aside.md in the change folder,
    where the features that follow can use it. Returns the names of what was set aside."""
    f = record_file(c)
    head, body = split_record(read(f))
    old, new = raw_sections(body), raw_sections(template(kind, track))
    seen = parse_record(body)
    written = {n for n in old if has_content(re.sub(r"(?m)^[^\n|#]{1,60}:\s*$", "", seen.seen(n)))}
    write_text(f, head + "".join(old[n].rstrip() + "\n\n" if n in written else text for n, text in new.items()))
    lost = [old[n] for n in old if n in written and n not in new]
    moved = []
    for name in ("backlog.md", *(("contracts",) if kind in ("roadmap", "spike") else ())):
        if c.p(name).exists():
            to = next(p for n in range(1, 1000) if not (p := c.p(f"aside-{n}-{name}" if n > 1 else f"aside-{name}")).exists())
            c.p(name).rename(to)
            moved.append(c.rel(to))
    if lost:
        aside = c.p(ASIDE)
        before = read(aside) if aside.is_file() else f"# Set aside: {c.id}\n\nDrafts from before this change became `{kind}`. Nobody reviewed or signed them.\n"
        write_text(aside, before.rstrip() + "\n\n" + "".join(x.rstrip() + "\n\n" for x in lost))
        moved.insert(0, c.rel(aside))
    return moved


def add_spike_row(c: Change) -> str:
    """A spike's row comes with it, and the roadmap too if there is none. Returns what was done."""
    if own_row(c):
        return ""
    f, what = c.ws.design / ROADMAP_FILE, re.sub(r"(?i)^spike\W*", "", c.state["title"]).replace("|", "\\|")
    row = f"| {c.feature} | Spike: {what} | Must | none | | High | 1 |\n"
    ms = roadmap_progress(c.ws, living_roadmap(c.ws)[0])
    current = next((m for m in ms if m["current"]), None)
    text = read(f) if f.is_file() else "# Roadmap\n"
    if not current:
        name = f"m{len(ms) + 1}-answers"
        write_text(f, text.rstrip() + f"\n\n## Milestone: {name}\n- Goal: the questions that the first features wait for are answered\n\n{HEADER}{row}")
        return f"{ROADMAP_FILE}: added the milestone '{name}' with a row for '{c.feature}'; correct both with the user"
    write_text(f, _insert(text, current["name"], row))
    return f"{ROADMAP_FILE}: added a row for '{c.feature}' under '{current['name']}'; correct it with the user"


def _insert(text: str, milestone: str, row: str) -> str:
    """After the last row of the milestone's table, or in a new table under its text."""
    lines, inside, last, end = text_lines(text), False, 0, 0
    for x in scan(text):
        if x.shape.level == 2:
            inside = bool(re.fullmatch(rf"Milestone:\s*`?{re.escape(milestone)}`?", x.shape.title))
        if inside:
            end = x.no if x.seen.strip() else end
            last = x.no if x.shape.cells else last
    at = last or end
    if not lines[at - 1].endswith("\n"):
        lines[at - 1] += "\n"
    return "".join([*lines[:at], *([] if last else ["\n", HEADER]), row, *lines[at:]])


def row_refused(ws: Workspace, feature: str) -> str:
    """Why a feature can't start from its row: nobody signed the row as it is now."""
    now, signed = plan_now(ws).rows.get(feature), signed_plan(ws).rows.get(feature)
    return "" if now is None or now == signed else (
        f"'{feature}' has a row in {ROADMAP_FILE} that " + ("differs from the one that was signed" if signed else "nobody signed")
        + ": a change of kind `roadmap` signs it first (`new <id> --kind roadmap`), or take the row out, and the feature's own signature covers a new one")

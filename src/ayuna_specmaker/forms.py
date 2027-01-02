"""The sprint file, pre-filled with what the script knows. What only the agent or a person can say stays empty, and
`ask` refuses it empty (design 11.3)."""

from __future__ import annotations

import re

from .markdown import scan, sections, summary
from .model.backlog import Backlog
from .model.workspace import Change
from .plan_order import story_order
from .util import TEMPLATES, find_section, read, today, write_text


def write_sprint_file(c: Change, n: int, b: Backlog) -> str:
    """The sprint file with its goal, stories and evidence. One that is there already stays."""
    f = c.sprint_file(n)
    if f.is_file():
        return f"sprint file: {c.rel(f)} (kept, it was there)"
    rows = "".join(f"| {s.id} {s.title.replace('|', '/')} | {s.size} | {', '.join(s.covers) or '-'} | {'done' if s.done else 'open'} |\n" for s in (b.stories[x] for x in story_order(b, n)))
    text = read(TEMPLATES / "sprint.md")
    for mark, value in (("<!-- N -->", str(n)), ("<!-- change-id -->", c.id), ("<!-- goal -->", b.plan_goals.get(n, "")),
                        ("<!-- stories -->\n", rows), ("<!-- run -->", c.run_name(n))):
        text = text.replace(mark, value)
    f.parent.mkdir(parents=True, exist_ok=True)
    write_text(f, text)
    return f"sprint file: {c.rel(f)}, with the goal and the stories"


def log_progress(c: Change, n: int, line: str, closed: str = "") -> None:
    """One more line under Progress, and `done` in the row of a closed story."""
    f = c.sprint_file(n)
    text = read(f)
    lines = text.splitlines(keepends=True)
    found = scan(text)
    heads = [(x.no - 1, x.shape.title) for x in found if x.shape.level == 2]
    at = next((i for i, h in heads if "progress" in h.lower()), None)
    if at is None:
        lines += ["\n", "## Progress\n"]
        end = len(lines)
    else:
        end = next((i for i, _ in heads if i > at), len(lines))
        while end > at + 1 and not lines[end - 1].strip():
            end -= 1
    first = end - 1 == at or end > len(found) or not found[end - 1].shape.marker
    if not lines[end - 1].endswith("\n"):
        lines[end - 1] += "\n"
    lines.insert(end, ("\n" if first else "") + f"- {today()} {line}\n" + ("\n" if end < len(lines) and lines[end].strip() else ""))
    if closed:
        for x in scan("".join(lines)):
            if x.shape.cells and re.match(rf"{closed}\b", x.shape.cells[0]) and x.shape.cells[-1] == "open":
                lines[x.no - 1] = re.sub(r"\bopen(?=\s*\|?\s*$)", "done", lines[x.no - 1].rstrip("\n")) + "\n"
    write_text(f, "".join(lines))


def tldr_empty(text: str) -> bool:
    """The `> **TL;DR**` line, with the quoted lines below it, says nothing."""
    return not re.search(r"\w", summary(text) or "")


def label_empty(text: str, label: str) -> bool:
    """A line `- <label>: ...` is missing, or says nothing on it and on the lines below that belong to it."""
    found = False
    for x in (x for x in scan(text) if not x.kind):
        ln = x.seen
        if found:
            if not ln.strip() or not ln[0].isspace():
                break
            if re.search(r"\w", ln):
                return False
        elif not x.shape.indent and (m := re.fullmatch(rf"\**{re.escape(label)}\**\s*:\**\s*(.*)", x.shape.entry, re.IGNORECASE)):
            if re.search(r"\w", m[1]):
                return False
            found = True
    return True


def section_empty(text: str, name: str) -> bool:
    """Says it nothing, not even a word? Comments, headings, labels without a value and the head of a table don't count."""
    return not any(re.search(r"\w", x.seen) and not x.shape.head and not x.shape.level and not re.match(r"\s*(?:```|~~~)", x.seen)
                   and not re.fullmatch(r"[*\w ]{1,40}:\**", x.shape.entry) for x in scan(find_section(sections(text, 2), name) or ""))


def empty_sprint_fields(c: Change, n: int) -> list[str]:
    """What the sprint file still has to say before a person is asked."""
    f = c.sprint_file(n)
    text = read(f) if f.is_file() else ""
    return [*(["TL;DR"] if tldr_empty(text) else []),
            *(x for x in ("Manually verified scenarios", "Known issues carried forward") if label_empty(text, x)),
            *(["Demo"] if section_empty(text, "demo") else [])]

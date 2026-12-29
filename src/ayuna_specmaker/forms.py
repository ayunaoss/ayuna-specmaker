"""The sprint file, pre-filled with what the script knows. What only the agent or a person can say stays empty, and
`ask` refuses it empty (design 11.3)."""

from __future__ import annotations

import re

from .markdown import outline, scan, sections, strip_comments
from .model.backlog import Backlog
from .model.workspace import Change
from .plan_order import story_order
from .util import TABLE_RULE_RE, TEMPLATES, find_section, read, today, write_text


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
    heads = [(x.no - 1, x.seen) for x in scan(text) if not x.kind and re.match(r"##\s", x.seen)]
    at = next((i for i, h in heads if "progress" in h.lower()), None)
    if at is None:
        lines += ["\n", "## Progress\n"]
        end = len(lines)
    else:
        end = next((i for i, _ in heads if i > at), len(lines))
        while end > at + 1 and not lines[end - 1].strip():
            end -= 1
    first = end - 1 == at or not re.match(r"\s*[-*]\s", lines[end - 1])
    if not lines[end - 1].endswith("\n"):
        lines[end - 1] += "\n"
    lines.insert(end, ("\n" if first else "") + f"- {today()} {line}\n" + ("\n" if end < len(lines) and lines[end].strip() else ""))
    if closed:
        row = re.compile(rf"^(\|\s*{closed}\b.*\|)\s*open\s*\|\s*$")
        lines = [row.sub(r"\1 done |", ln.rstrip("\n")) + "\n" if row.match(ln) else ln for ln in lines]
    write_text(f, "".join(lines))


def tldr_empty(text: str) -> bool:
    """The `> **TL;DR**` line, with the quoted lines below it, says nothing."""
    m = re.search(r"(?m)^>\s*\**TL;DR\**:?[ \t]*(.*(?:\n>.*)*)", strip_comments(text))
    return not m or not re.search(r"\w", m[1])


def label_empty(text: str, label: str) -> bool:
    """A line `- <label>: ...` is missing, or says nothing on it and on the lines below that belong to it."""
    lines, found = [ln for ln, fenced, _ in outline(text) if not fenced], False
    for ln in lines:
        if found:
            if not ln.strip() or not ln[0].isspace():
                break
            if re.search(r"\w", ln):
                return False
        elif m := re.match(rf"[-*]\s+\**{re.escape(label)}\**\s*:\**\s*(.*)$", ln, re.IGNORECASE):
            if re.search(r"\w", m[1]):
                return False
            found = True
    return True


def section_empty(text: str, name: str) -> bool:
    """Says it nothing, not even a word? Comments, headings, labels without a value and the head of a table don't count."""
    lines = strip_comments(find_section(sections(text, 2), name) or "").splitlines()
    head = {k for k, ln in enumerate(lines) if k + 1 < len(lines) and ln.strip().startswith("|") and TABLE_RULE_RE.fullmatch(lines[k + 1].strip())}
    return not any(re.search(r"\w", ln) and k not in head and not re.match(r"\s*(?:#|```|~~~)", ln)
                   and not re.fullmatch(r"\s*[-*]\s+[*\w ]{1,40}:\**\s*", ln) for k, ln in enumerate(lines))


def empty_sprint_fields(c: Change, n: int) -> list[str]:
    """What the sprint file still has to say before a person is asked."""
    f = c.sprint_file(n)
    text = read(f) if f.is_file() else ""
    return [*(["TL;DR"] if tldr_empty(text) else []),
            *(x for x in ("Manually verified scenarios", "Known issues carried forward") if label_empty(text, x)),
            *(["Demo"] if section_empty(text, "demo") else [])]

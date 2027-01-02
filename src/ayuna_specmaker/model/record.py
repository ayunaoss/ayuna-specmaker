"""The decision record of a change: its sections, and the changes to the design in section 8 (design 3.6)."""

from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from ..markdown import Line, scan, strip_comments, text_lines
from ..util import CHANGE_ID_RE, read
from .blocks import Block, read_blocks
from .workspace import Change, Workspace

SECTIONS = {1: "Why", 2: "Impact", 3: "Challenge", 4: "Unknowns and risks", 5: "Approach", 6: "Decisions", 7: "Build",
            8: "Changes to the design"}
SPIKE_SECTIONS = {9: "Experiment", 10: "Answer"}       # they have no number in the heading
FIRST = 11                             # the section of a build file that stands before the numbered ones
BUILD_SECTIONS = {FIRST: "Components"}
UNNUMBERED = {**SPIKE_SECTIONS, **BUILD_SECTIONS}
NAMES = {**SECTIONS, **UNNUMBERED}
OF_KIND = {"code": (1, 2, 3, 4, 5, 6, 7, 8), "design": (1, 2, 3, 4, 5, 6, 7, 8), "build": (7, 11), "docs": (1, 2, 3, 4, 6, 8), "roadmap": (1, 2, 3, 4, 5), "spike": (1, 2, 3, 4, 9, 10)}
LINES = ("New dependencies or services", "Touches login, secrets, personal data or payments")
BUILD_FILE = "build.md"
WHERE = "record"                           # how messages name the record of the change they are about
HEAD_RE = re.compile(r"(?:([1-8])\.\s*)?(\S.*)")
PAGE_HEAD_RE = re.compile(r"Page:\s*`?([^`]*?)`?")
TOPIC_RE = re.compile(r"(\S.*?):\s*N/A\b[\s:-]*(.*)", re.IGNORECASE)
DECISION_RE = re.compile(r"(D\d+):\s*(.*)")
REF_RE = re.compile(r"(?<![\w/-])([a-z0-9]+(?:-[a-z0-9]+)*)/(D\d+)\b")
FIELD_RE = re.compile(r"\**([A-Z][\w ,/]*?)\**\s*:\**\s*(.*)")


class PageChange(NamedTuple):
    """A block of section 8, and the page of the master it belongs to."""

    page: str
    block: Block


class Decision(NamedTuple):
    id: str
    title: str
    fields: dict[str, str]          # field in lower case -> text
    text: str

    @property
    def supersedes(self) -> list[tuple[str, str]]:
        return REF_RE.findall(self.fields.get("supersedes", ""))

    @property
    def costly(self) -> bool:
        return self.fields.get("costly to reverse", "").lower().startswith("yes")


class Record(NamedTuple):
    sections: dict[int, list[Line]]          # number -> its lines, without the heading
    changes: tuple[PageChange, ...]
    skipped: dict[str, str]                  # topic of section 8 -> why it has no block
    odd: tuple[tuple[int, str], ...]         # (line, what can't be read)

    def text(self, n: int) -> str:
        return "\n".join(x.text for x in self.sections.get(n, []))

    def seen(self, n: int) -> str:
        """A section as a reader sees it: without comments."""
        return "\n".join(x.seen for x in self.sections.get(n, []))

    def fields(self, n: int) -> dict[str, str]:
        """Text under each `###` heading of a section, by the heading in lower case. "" is what stands before them."""
        out: dict[str, list[str]] = {"": []}
        now = out[""]
        for x in self.sections.get(n, []):
            if x.shape.level == 3 and x.shape.title:
                now = out.setdefault(x.shape.title.lower(), [])
            else:
                now.append(x.text)
        return {k: "\n".join(v) for k, v in out.items()}

    def field(self, n: int, name: str, seen: bool = False) -> str | None:
        """The text under a `###` heading that starts with this name. `seen`: without comments."""
        found = next((v for k, v in self.fields(n).items() if k.startswith(name)), None)
        return strip_comments(found) if found and seen else found


def title(n: int) -> str:
    return str(n) if n in SECTIONS else NAMES[n]


def record_path(ws: Workspace, cid: str) -> Path:
    return ws.design / "decisions" / f"{cid}.md"


def record_file(c: Change) -> Path:
    """The record of a change. A `build` change decides nothing, so it has a build file in its own folder instead."""
    return c.p(BUILD_FILE) if c.kind == "build" else record_path(c.ws, c.id)


def record_ids(ws: Workspace) -> list[str]:
    folder = ws.design / "decisions"
    return sorted(f.stem for f in folder.glob("*.md") if CHANGE_ID_RE.fullmatch(f.stem)) if folder.is_dir() else []


def split_record(text: str) -> tuple[str, str]:
    """(the title and header, everything below them). People sign the second part; the script writes the first."""
    at = next((x.no for x in scan(text) if x.shape.level == 2), None)
    lines = text_lines(text)
    return ("".join(lines[:at - 1]), "".join(lines[at - 1:])) if at else (text, "")


def answer_at(text: str) -> int:
    """Where the Answer section of a spike begins; the end of the text without one."""
    at = next((x.no for x in scan(text) if x.shape.level == 2 and x.shape.title.lower() == "answer"), None)
    return len("".join(text_lines(text)[:at - 1])) if at else len(text)


def body_digest(text: str, spike: bool = False) -> str:
    """What people approve. The answer of a spike comes later, and the signature after its sprint covers it."""
    body = split_record(text)[1]
    return hashlib.sha256(body[:answer_at(body) if spike else None].encode()).hexdigest()


def answer_digest(text: str) -> str:
    return hashlib.sha256(text[answer_at(text):].encode()).hexdigest()


def named_items(body: str, label: str) -> list[str]:
    """The text of a line '<label>: ...' and the list or the wrapped lines under it, one entry for each item. A label
    that is a list item itself has only what is indented further."""
    m = re.search(rf"^([ \t]*)([-*]\s+)?\**{re.escape(label)}\**\s*:\**[ \t]*(.*?)[ \t]*$", body, re.MULTILINE | re.IGNORECASE)
    if not m:
        return []
    out, gap = [m[3]] if m[3] else [], False
    for ln in body[m.end():].splitlines()[1:]:
        item = re.match(r"([ \t]*)([-*][ \t]+)?(\S.*?)\s*$", ln)
        if not item:
            gap = True
            continue
        deeper = len(item[1]) > len(m[1])
        if re.match(r"[|#]|<!--", item[3]) or (m[2] and not deeper) or (gap and not item[2]) or (gap and m[3] and not deeper) or (
                not item[2] and not deeper and any(item[3].strip("*_ ").lower().startswith(x.lower()) for x in (*LINES, "Contradictions"))):
            break
        if item[2] or not out:
            out.append(item[3])
        else:
            out[-1] += " " + item[3]
        gap = False
    return out


def named_line(body: str, label: str) -> str:
    return "; ".join(named_items(body, label))


def own_record(c: Change) -> Record:
    """What its own file says. `load_record` also has what a `build` change takes from the designs it builds."""
    f = record_file(c)
    return parse_record(read(f) if f.is_file() else "")


@lru_cache(maxsize=1024)       # an audit reads every record for each change
def parse_record(text: str) -> Record:
    parts: dict[int, list[Line]] = {}
    odd: list[tuple[int, str]] = []
    now: list[Line] | None = None
    for x in scan(text):
        m = HEAD_RE.fullmatch(x.shape.title) if x.shape.level == 2 and 8 not in parts else None
        if not m:
            if now is not None:
                now.append(x)
            continue
        n = int(m.group(1) or 0) or next((k for k, v in UNNUMBERED.items() if v.lower() == m.group(2).lower()), 0)
        now = []
        if not n or m.group(2).lower() != NAMES[n].lower():
            odd.append((x.no, f"'{x.seen.strip()}' is no section of a record ("
                              + ", ".join(f"{k}. {v}" for k, v in SECTIONS.items()) + ")"))
        elif n in parts:
            odd.append((x.no, f"section {title(n)} is here twice"))
        else:
            if parts and n % FIRST < max(k % FIRST for k in parts):
                odd.append((x.no, f"section {title(n)} must come before section {title(max(parts, key=lambda k: k % FIRST))}"))
            parts[n] = now
    changes, skipped, more = _read_changes(parts.get(8, []))
    return Record(parts, tuple(changes), skipped, tuple(odd + more))


def _read_changes(lines: list[Line]) -> tuple[list[PageChange], dict[str, str], list[tuple[int, str]]]:
    """Section 8: topics that need no block, then the blocks under '## Page: <file>' and their group."""
    changes: list[PageChange] = []
    skipped: dict[str, str] = {}
    odd: list[tuple[int, str]] = []
    heads = [(k, m.group(1)) for k, x in enumerate(lines) if x.shape.level == 2 and (m := PAGE_HEAD_RE.fullmatch(x.shape.title))]
    for x in lines[:heads[0][0] if heads else len(lines)]:
        m = TOPIC_RE.fullmatch(x.shape.entry)
        if m:
            skipped[m.group(1).lower()] = m.group(2)
        elif x.seen.strip():
            odd.append((x.no, f"'{x.seen.strip()[:60]}' is under no '## Page: <file>' heading, so it would be lost"))
    for i, (k, page) in enumerate(heads):
        blocks, more = read_blocks(lines[k + 1:heads[i + 1][0] if i + 1 < len(heads) else len(lines)], marked=True)
        changes += [PageChange(page, b) for b in blocks]
        odd += more
    return changes, skipped, odd


def decisions(record: Record) -> list[Decision]:
    """D1, D2... of section 6."""
    out: list[Decision] = []
    lines: list[str] = []
    for x in record.sections.get(6, []):
        m = DECISION_RE.fullmatch(x.shape.title) if x.shape.level == 3 else None
        if m:
            lines = []
            out.append(Decision(m.group(1), strip_comments(m.group(2)).strip(), {}, ""))
        if out:
            lines.append(x.seen)
            out[-1] = out[-1]._replace(text="\n".join(lines))
    return [d._replace(fields=read_fields(d.text)) for d in out]


def read_fields(text: str) -> dict[str, str]:
    """'- Name: text' lines, each with the lines indented under it. The first of a name counts."""
    out: dict[str, str] = {}
    name = ""
    for x in scan(text):
        line = x.seen
        m = FIELD_RE.fullmatch(x.shape.entry) if not x.shape.indent else None
        if m:
            name = m.group(1).strip().lower()
            out.setdefault(name, m.group(2))
        elif name and line[:1].isspace() and line.strip():
            out[name] += "\n" + line.strip()
        elif line.strip():
            name = ""
    return out

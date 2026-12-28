"""The decision record of a change: its eight sections, and the changes to the design in section 8 (design 3.6)."""

from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from ..markdown import Line, scan, strip_comments, text_lines
from ..util import CHANGE_ID_RE, read
from ..workspace import Change, Workspace
from .blocks import Block, read_blocks

SECTIONS = {1: "Why", 2: "Impact", 3: "Challenge", 4: "Unknowns and risks", 5: "Approach", 6: "Decisions", 7: "Build",
            8: "Changes to the design"}
WHERE = "record"                           # how messages name the record of the change they are about
HEAD_RE = re.compile(r"##\s+(?:([1-8])\.\s*)?(\S.*?)\s*$")
PAGE_HEAD_RE = re.compile(r"##\s+Page:\s*`?([^`]*?)`?\s*$")
TOPIC_RE = re.compile(r"[-*]\s+(\S.*?):\s*N/A\b[\s:-]*(.*?)\s*$", re.IGNORECASE)
DECISION_RE = re.compile(r"###\s+(D\d+):\s*(.*?)\s*$")
REF_RE = re.compile(r"(?<![\w/-])([a-z0-9]+(?:-[a-z0-9]+)*)/(D\d+)\b")
FIELD_RE = re.compile(r"^[-*]\s+\**([A-Z][\w ,/]*?)\**\s*:\**\s*(.*?)\s*$")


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
            m = None if x.kind else re.match(r"###\s+(\S.*?)\s*$", x.seen)
            if m:
                now = out.setdefault(m.group(1).lower(), [])
            else:
                now.append(x.text)
        return {k: "\n".join(v) for k, v in out.items()}

    def field(self, n: int, name: str) -> str | None:
        return next((v for k, v in self.fields(n).items() if k.startswith(name)), None)


def record_path(ws: Workspace, cid: str) -> Path:
    return ws.design / "decisions" / f"{cid}.md"


def record_ids(ws: Workspace) -> list[str]:
    folder = ws.design / "decisions"
    return sorted(f.stem for f in folder.glob("*.md") if CHANGE_ID_RE.fullmatch(f.stem)) if folder.is_dir() else []


def split_record(text: str) -> tuple[str, str]:
    """(the title and header, everything below them). People sign the second part; the script writes the first."""
    at = next((x.no for x in scan(text) if not x.kind and re.match(r"##\s", x.seen)), None)
    lines = text_lines(text)
    return ("".join(lines[:at - 1]), "".join(lines[at - 1:])) if at else (text, "")


def body_digest(text: str) -> str:
    return hashlib.sha256(split_record(text)[1].encode()).hexdigest()


def load_record(change: Change) -> Record:
    f = record_path(change.ws, change.id)
    return parse_record(read(f) if f.is_file() else "")


@lru_cache(maxsize=1024)       # an audit reads every record for each change
def parse_record(text: str) -> Record:
    parts: dict[int, list[Line]] = {}
    odd: list[tuple[int, str]] = []
    now: list[Line] | None = None
    for x in scan(text):
        m = None if x.kind or 8 in parts else HEAD_RE.match(x.seen)
        if not m:
            if now is not None:
                now.append(x)
            continue
        n = int(m.group(1) or 0)
        now = []
        if not n or m.group(2).lower() != SECTIONS[n].lower():
            odd.append((x.no, f"'{x.seen.strip()}' is no section of a record ("
                              + ", ".join(f"{k}. {v}" for k, v in SECTIONS.items()) + ")"))
        elif n in parts:
            odd.append((x.no, f"section {n} is here twice"))
        else:
            if parts and n < max(parts):
                odd.append((x.no, f"section {n} must come before section {max(parts)}"))
            parts[n] = now
    changes, skipped, more = _read_changes(parts.get(8, []))
    return Record(parts, tuple(changes), skipped, tuple(odd + more))


def _read_changes(lines: list[Line]) -> tuple[list[PageChange], dict[str, str], list[tuple[int, str]]]:
    """Section 8: topics that need no block, then the blocks under '## Page: <file>' and their group."""
    changes: list[PageChange] = []
    skipped: dict[str, str] = {}
    odd: list[tuple[int, str]] = []
    heads = [(k, m.group(1)) for k, x in enumerate(lines) if not x.kind and (m := PAGE_HEAD_RE.match(x.seen))]
    for x in lines[:heads[0][0] if heads else len(lines)]:
        m = None if x.kind else TOPIC_RE.match(x.seen)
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
        m = None if x.kind else DECISION_RE.match(x.seen)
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
    for line in text.splitlines():
        m = FIELD_RE.match(line)
        if m:
            name = m.group(1).strip().lower()
            out.setdefault(name, m.group(2))
        elif name and line[:1].isspace() and line.strip():
            out[name] += "\n" + line.strip()
        elif line.strip():
            name = ""
    return out

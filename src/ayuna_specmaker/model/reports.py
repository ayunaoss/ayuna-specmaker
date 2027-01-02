"""What a reviewer's report says: its verdict, its findings with their fields, and its marks (design 5.1)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import NamedTuple

from ..markdown import rows, scan, sections
from ..util import find_section, read
from .workspace import Change

MARKS = ("same", "stronger", "weaker")
SERIOUS = ("blocker", "major")
VERDICT_RE = re.compile(r"^\s*[-*]\s*Verdict\s*:\s*(PASS-WITH-NOTES|PASS|FAIL)\b", re.MULTILINE | re.IGNORECASE)
FINDING_RE = re.compile(r"(G\d+)\s+\[(Blocker|Major|Nit)\]\s*(.*)", re.IGNORECASE)
FIELD_RE = re.compile(r"\s*[-*+]?\s*\**(Evidence|Breaks|Origin)\**\s*:\**\s*(.*)", re.IGNORECASE)


class Finding(NamedTuple):
    id: str                             # G1
    severity: str                       # blocker, major or nit
    title: str
    evidence: str = ""
    breaks: str = ""
    origin: str = ""


def report_name(n: int, lens: str) -> str:
    return f"accredit-r{n}-{lens}.md"


def report_file(c: Change, n: int, lens: str) -> Path:
    return c.p(f"reviews/{report_name(n, lens)}")


def report_text(c: Change, n: int, lens: str) -> str:
    f = report_file(c, n, lens)
    return read(f) if f.is_file() else ""


def reports_of(c: Change, n: int) -> dict[str, str]:
    """Reviewer -> what it reported in this round."""
    return {f.stem.removeprefix(f"accredit-r{n}-"): read(f) for f in sorted(c.p("reviews").glob(f"accredit-r{n}-*.md"))}


def complete(text: str) -> bool:
    """A finished report has its verdict and a '## Findings' heading."""
    return bool(VERDICT_RE.search(text)) and any(x.shape.level == 2 and x.shape.title.lower() == "findings" for x in scan(text))


def read_report(text: str) -> list[Finding]:
    """Also a finding in a code block or comment: a reviewer meant it, so it must not go unseen."""
    out: list[Finding] = []
    inside = False
    for x in scan(text):
        head = x.shape.level or (x.kind and re.match(r"#{1,6}\s", x.text))
        if x.shape.level == 3 or (x.kind and re.match(r"###\s", x.text)):
            m = FINDING_RE.fullmatch(x.shape.title if not x.kind else x.text[3:].strip())
            inside = bool(m)
            if m:
                out.append(Finding(m[1].upper(), m[2].lower(), m[3]))
        elif head:
            inside = False
        elif inside and (m := FIELD_RE.fullmatch(x.text)) and not getattr(out[-1], m[1].lower()):
            out[-1] = out[-1]._replace(**{m[1].lower(): m[2].strip()})
    return out


def findings(text: str, *severities: str) -> list[tuple[str, str]]:
    return [(f.id, f.title) for f in read_report(text) if f.severity in severities]


def plain_name(item: str) -> str:
    """An item's name without Markdown, so that a report or an --accept needn't repeat backticks and escapes."""
    return " ".join(re.sub(r"[`*]", "", item.replace("\\|", "|")).split()).strip("_ ")


def marks(text: str) -> dict[str, str]:
    """Item (its plain name) -> mark, from the table under '## Changes'."""
    out: dict[str, str] = {}
    for x in rows(find_section(sections(text, 2), "changes") or ""):
        cells = x.cells
        if len(cells) >= 2 and cells[1].strip("*_` ").lower() in MARKS:
            name, mark = plain_name(cells[0]), cells[1].strip("*_` ").lower()
            out[name] = "weaker" if "weaker" in (mark, out.get(name)) else mark     # a second row takes nothing back
    return out

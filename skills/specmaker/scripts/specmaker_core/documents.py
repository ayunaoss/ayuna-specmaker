"""Design document lint (HLD, LLD) and ADR checks."""

from __future__ import annotations

import re
from typing import List

from .util import find_section, has_content, read, Report, sections, strip_comments
from .workspace import Change


HLD_REQUIRED = {
    "full": ["problem", "goals", "non-goals", "success", "solution overview", "alternatives", "risks"],
    "lite": ["problem", "goals", "solution overview"],
}


LLD_REQUIRED = {
    "full": ["architecture", "data model", "interfaces", "error handling", "cross-cutting",
             "technology", "alternatives", "test strategy", "implementation phases", "file boundary", "risks"],
    "lite": ["architecture", "interfaces", "test strategy", "file boundary"],
}
PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME|XXX)\b|<[a-z][a-z \-]*>")
WORD_BUDGET = {"hld.md": 2500, "lld.md": 6000}


def lint_doc(change: Change, name: str, required: List[str]) -> Report:
    rep = Report()
    f = change.p(name)
    if not f.is_file():
        rep.err(name, "missing")
        return rep
    text = read(f)
    secs = sections(text, 2)
    for key in required:
        body = find_section(secs, key)
        if body is None:
            rep.err(name, f"missing section containing '{key}'")
        elif not has_content(body):
            rep.err(name, f"section '{key}' is empty (write 'N/A - <reason>' if it does not apply)")
    for i, line in enumerate(strip_comments(text).splitlines(), 1):
        if PLACEHOLDER_RE.search(re.sub(r"`[^`]*`", "", line)):
            rep.warn(name, f"line {i} looks like an unresolved placeholder: {line.strip()[:80]}")
    words = len(strip_comments(text).split())
    budget = WORD_BUDGET.get(name)
    if budget and words > budget:
        rep.warn(name, f"{words} words (budget {budget}); people must be able to read this - cut or move detail to appendices")
    if not re.search(r"^>\s*\**(TL;DR|Summary)", text, re.M | re.I):
        rep.warn(name, "no '> **TL;DR**' summary block near the top")
    oq = find_section(secs, "open question")
    if oq and re.search(r"^\s*[-*]\s+\[ \]", oq, re.M):
        rep.warn(name, "has unchecked open questions")
    return rep


def check_adrs(change: Change) -> Report:
    rep = Report()
    nums = set()
    for f in change.adrs():
        where = change.rel(f)
        m = re.match(r"^(\d{4})-[a-z0-9-]+\.md$", f.name)
        if not m:
            rep.err(where, "ADR file name must be NNNN-kebab-title.md")
        elif m.group(1) in nums:
            rep.err(where, f"duplicate ADR number {m.group(1)}")
        else:
            nums.add(m.group(1))
        text = read(f)
        if not re.search(r"^\s*[-*]?\s*\**Status\**\s*:\s*\**\s*(Proposed|Accepted|Superseded|Deprecated|Rejected)", text, re.M | re.I):
            rep.err(where, "needs 'Status: Proposed|Accepted|Superseded|Deprecated|Rejected'")
        secs = sections(text, 2)
        for key in ("context", "options", "decision", "consequences"):
            body = find_section(secs, key)
            if body is None or not has_content(body):
                rep.err(where, f"missing or empty section containing '{key}'")
        opts = find_section(secs, "options")
        if opts is not None and len(re.findall(r"^###\s+", opts, re.M)) < 2:
            rep.err(where, "'Options Considered' needs at least two '### Option' subsections")
    return rep

"""What a reviewer's report asks of the user, and whether its reviewer was a fresh one (design 5.1)."""

from __future__ import annotations

import re

from ..instructions import BLIND
from ..markdown import scan, sections
from ..model.ledger import entries
from ..model.reports import report_name, report_text, reports_of
from ..model.versions import Version
from ..model.workspace import Change
from ..util import Report, find_section, has_content

ISOLATION_RE = re.compile(r"(?i)\bIsolation\b\W*:\W*([a-z-]+)")
FRESH = ("full", "partial", "cold-read")
QUESTION_RE = re.compile(r"\**(Q\d+)\**\s*:\**\s*(\S.*)")
PARAPHRASE = ("what this proposes", "existing system works")


def check_isolation(text: str, where: str, rep: Report) -> None:
    m = ISOLATION_RE.search(text)
    if not m or m[1].lower() not in FRESH:
        rep.err(where, ("needs its line 'Isolation: full | partial | cold-read', as `doctor --isolation check` printed it" if not m else
                        f"says 'Isolation: {m[1]}', so its reviewer wasn't a fresh one: a new session writes the report again (`guide reviewing`)"))


def questions(text: str) -> dict[str, str]:
    """Q1 -> what the reviewer asks the owner."""
    lines = scan(find_section(sections(text, 2), "questions") or "")
    return {m[1].upper(): m[2].strip() for x in lines if not x.kind and (m := QUESTION_RE.fullmatch(x.shape.entry or x.seen.strip()))}


def asked(c: Change, count: list[Version]) -> dict[str, str]:
    """`<report>#Q1` -> the question, of every report of a count, and the paraphrase of its last naive reader."""
    out, last = {}, ""
    for v in count:
        for lens, text in reports_of(c, v.round).items():
            name = report_name(v.round, lens).removesuffix(".md")
            out |= {f"{name}#{q}": said for q, said in questions(text).items()}
            last = name if lens == BLIND else last
    return out | ({f"{last}#paraphrase": "is this what you meant?"} if last else {})


def answered(c: Change, count: list[Version]) -> dict[str, str]:
    """The same references -> what the user said, where they did."""
    said = [(ref.lower().replace(".md#", "#"), text) for _, kind, ref, text in entries(c) if kind == "answer"]
    return {x: found[-1] for x in asked(c, count) if (found := [t for ref, t in said if re.search(rf"(?<![\w-]){re.escape(x.lower())}(?![\w-])", ref)])}


def check_answered(c: Change, count: list[Version], rep: Report) -> None:
    done = answered(c, count)
    for ref, what in asked(c, count).items():
        if ref not in done:
            rep.err("reviews/", (f"the user hasn't said whether the paraphrase in {ref.split('#')[0]}.md is what they meant: show it to them" if ref.endswith("#paraphrase") else
                                 f"{ref} asks the owner: {what[:160]}. Ask the user") + f", then `ledger {c.id} --kind answer --ref {ref} \"<their words>\"`")


def check_paraphrase(c: Change, v: Version, rep: Report) -> None:
    text = report_text(c, v.round, BLIND)
    parts = {(x.shape.title or "").lower() for x in scan(text) if x.shape.level}
    lacks = [p for p in PARAPHRASE if not any(p in t for t in parts) or not any(has_content(body) for t, body in _bodies(text) if p in t.lower())]
    if lacks:
        rep.err("reviews/", f"{report_name(v.round, BLIND)} doesn't say in its own words: {', '.join(lacks)}; each is a section before the findings")


def _bodies(text: str) -> list[tuple[str, str]]:
    return [(t, b) for level in (2, 3) for t, b in sections(text, level).items()]


def answer_lines(c: Change, count: list[Version]) -> list[str]:
    """For the person who signs: what reviewers asked, and what was written down as their answer."""
    what = asked(c, count)
    return [f"{'the paraphrase of a new reader' if ref.endswith('#paraphrase') else f'a reviewer asked: {what[ref]}'} - your answer: {text}" for ref, text in answered(c, count).items()]

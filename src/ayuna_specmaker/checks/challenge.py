"""Everything asked for earns its place: section 3 names its goal, what happens without it, and what simpler or
existing option was checked (design 4.3)."""

from __future__ import annotations

import re

from ..model.parts import Challenge, challenges, plain
from ..model.record import WHERE, Record
from ..model.workspace import Change
from ..rows import rows_to_sign
from ..specs import delta_req_ids
from ..util import Report

ID = r"\b(?:[A-Z][A-Z0-9]*-\d+|G\d+)\b"
NOTHING_RE = re.compile(r"\W*(?:none(?: found)?|n/a|nothing)?\W*", re.IGNORECASE)
COLUMNS = (("goal", "the goal it serves"), ("without", "what happens without it"), ("checked", "which simpler or existing option was checked, and where you looked"))


def check_challenge(c: Change, record: Record, rep: Report) -> None:
    if c.kind == "docs":                # the code is there already, so nothing is argued away
        return
    rows = challenges(record)
    if not rows:
        rep.err(WHERE, "section 3 (Challenge) needs its table '| Requirement | Goal | Without it | Simpler or existing option checked | Outcome |' with at "
                "least one row")
        return
    goals = goal_ids(record)
    if c.kind != "spike" and not goals:
        rep.err(WHERE, "'### Goals' in section 1 needs its goals as a list with IDs: '- G1: ...'")
    for r in rows:
        _check_row(r, goals, rep)
    named = " ".join(f"{r.what} {r.goal}" for r in rows)
    if lost := [g for g in goals if not re.search(rf"\b{g}\b", named)]:
        rep.err(WHERE, f"section 3 (Challenge) says nothing about {', '.join(lost)}: every goal earns its place there")
    dropped = {x for r in rows if r.dropped for x in _names(r)}
    if c.phase != "ideate" and not c.state["skip_specs"] and c.kind in ("code", "design"):
        _check_served(goals, rows, dropped, rep)
    here = {x for r in rows for x in _names(r)}
    _still_there(dropped, set(goals), "section 1 (it belongs to the non-goals)", rep)
    if c.phase != "ideate":
        asked = {rid for rid, how in delta_req_ids(c).items() if how != "REMOVED"}
        if lacks := sorted(asked - here):
            rep.err(WHERE, f"section 3 (Challenge) has no row for {', '.join(lacks)}")
        _still_there(dropped, asked, "section 8", rep)
    elif c.kind == "roadmap":
        asked = {x for x, row in rows_to_sign(c).items() if row}
        if lacks := sorted(asked - here):
            rep.err(WHERE, f"section 3 (Challenge) has no row for the feature(s) {', '.join(lacks)}, which this change adds or changes in the roadmap")
        _still_there(dropped, asked, "the roadmap", rep)


def _check_served(goals: list[str], rows: list[Challenge], dropped: set[str], rep: Report) -> None:
    """A goal is reached by a requirement that is there, or its own row says why none is needed. The signer sees that row."""
    served = {g for r in rows if not r.dropped and not _names(r) & set(goals) for g in re.findall(r"\bG\d+\b", r.goal)}
    told = {g for r in rows if re.search(r"(?i)\bno requirement\b.{0,5}\bbecause\b\W*\w", r.outcome) for g in _names(r)}
    for g in goals:
        if g not in served | dropped | told:
            rep.err(WHERE, f"section 3 (Challenge): no requirement serves {g}: name {g} in the Goal cell of the requirement that reaches it, "
                    f"or write in its own row as outcome `Kept: no requirement, because <why>`")


def _names(r: Challenge) -> set[str]:
    """What a row is about: the IDs that it begins with, or else those it mentions, or else its first word. A scenario
    is no whole requirement."""
    if re.search(ID, r.what):
        m = re.match(rf"\W*{ID}(?:\.\d+)?(?:\W+(?:and\W+)?{ID}(?:\.\d+)?)*", r.what)
        return set(re.findall(rf"{ID}(?!\.\d)", m[0] if m else r.what))
    return {plain(r.what).split()[0].rstrip(":,")} if plain(r.what) else set()


def _still_there(dropped: set[str], asked: set[str], where: str, rep: Report) -> None:
    for x in sorted(asked & dropped):
        rep.err(WHERE, f"section 3 says that {x} is dropped, and {where} still has it")


def _check_row(r: Challenge, goals: list[str], rep: Report) -> None:
    name = plain(r.what) or "(no name)"
    if blank := [x for x in (r.what, r.goal, r.without, r.checked, r.outcome) if not x.strip()]:
        rep.err(WHERE, f"section 3 (Challenge): the row of {name} has {len(blank)} blank cell(s); each one needs an answer")
        return
    if r.dropped:
        return
    for key, what in COLUMNS:
        if NOTHING_RE.fullmatch(getattr(r, key)):
            rep.err(WHERE, f"section 3 (Challenge): {name} doesn't say {what}; without that it is dropped")
    if goals and not r.dropped and not re.search(r"\bG\d+\b", f"{r.what} {r.goal}"):
        rep.err(WHERE, f"section 3 (Challenge): {name} names no goal of section 1 (G1, G2...); without one it is dropped")
    if unknown := [g for g in re.findall(r"\bG\d+\b", r.goal) if g not in goals]:
        rep.err(WHERE, f"section 3 (Challenge): {name} serves {', '.join(unknown)}, which is no goal of section 1")


def goal_ids(record: Record) -> list[str]:
    return list(dict.fromkeys(re.findall(r"(?m)^\s*(?:[-*]\s+)?\**(G\d+)\b", record.field(1, "goals", seen=True) or "")))


def argued(record: Record) -> list[str]:
    """What the challenge ended with, for the person who signs: what was dropped, and what else has an outcome."""
    return [f"challenge: {plain(r.what)}: {r.outcome}" for r in challenges(record)]

"""What stands inside the sections of a record: checks to keep, the challenge, dependencies, an experiment and its answer
(design 4.2 to 4.6)."""

from __future__ import annotations

import re
from typing import NamedTuple

from ..files import SCENARIO_ID_RE
from ..util import TABLE_RULE_RE, table_cells
from .record import LINES, Record, named_items, named_line

KEEP = "must keep working"
NONE_RE = re.compile(r"\W*(?:none|n/a|no|-)(?![\w-])", re.IGNORECASE)      # and not a name such as `no-login`
UNCLEAR = "unclear"


def table(text: str, *first: str) -> list[list[str]]:
    """The rows of the first table whose first column has one of these names; each row has as many cells as the header."""
    rows: list[list[str]] = []
    width = 0
    for ln in text.splitlines():
        if not ln.strip().startswith("|"):
            if width:
                break
            continue
        cells = [x.replace("\\|", "|") for x in table_cells(ln)]
        if width and not TABLE_RULE_RE.fullmatch(ln.strip()):
            rows.append((cells + [""] * width)[:width])
        elif cells[0].strip("*_` ").lower() in first:
            width = len(cells)
    return rows


def plain(cell: str) -> str:
    return cell.strip("*_` ")


# ---- section 2

def regression_checks(record: Record) -> tuple[list[str], list[str]]:
    """(scenario IDs and exact names of tests that must pass at every sign-off, entries that can't be read)."""
    names: list[str] = []
    odd: list[str] = []
    for ln in (record.field(2, KEEP, seen=True) or "").splitlines():
        if not (m := re.match(r"\s*[-*]\s+(\S.*)$", ln)):
            continue
        said = re.match(r"`([^`]+)`", m[1]) or re.match(rf"\**({SCENARIO_ID_RE.pattern})", m[1])
        if said:
            names.append(said[1].strip())
        elif not NONE_RE.match(m[1]):
            odd.append(m[1])
    return list(dict.fromkeys(names)), odd


def is_scenario(name: str) -> bool:
    return bool(SCENARIO_ID_RE.fullmatch(name))


def settled_differences(record: Record) -> dict[str, str]:
    """Text of a known difference in the master -> resolved or stays, from section 2."""
    found = re.findall(r"(?im)^\s*[-*]\s+Known difference:\s*(\S.*?)\s*:\s*\**(resolved|stays)\**\s*\.?\s*$", record.seen(2))
    return {" ".join(text.split()): mark.lower() for text, mark in found}


# ---- section 3

class Challenge(NamedTuple):
    what: str               # a goal, feature, capability or requirement
    goal: str
    without: str
    checked: str
    outcome: str

    @property
    def dropped(self) -> bool:
        return bool(re.match(r"\W*drop", self.outcome, re.IGNORECASE))


CHALLENGE_HEADS = ("requirement", "feature", "goal", "capability")


def challenges(record: Record) -> list[Challenge]:
    return [Challenge(*(row + [""] * 5)[:5]) for row in table(record.seen(3), *CHALLENGE_HEADS)]


def without_outcomes(text: str) -> str:
    """Section 3 without the last column: filling in an outcome is no edit (design 5.1)."""
    out, inside = [], False
    for ln in text.split("\n"):
        cells = table_cells(ln) if ln.strip().startswith("|") else []
        inside = bool(cells) and (inside or plain(cells[0]).lower() in CHALLENGE_HEADS)
        out.append("| " + " | ".join(cells[:4]) + " |" if inside else ln)
    return "\n".join(out)


# ---- section 6

DEPENDENCY_COLUMNS = ("Dependency", "Source", "Known weaknesses", "Licence", "Reach", "Pinning", "Checked on")


def new_dependencies(record: Record) -> list[str]:
    """The names in the line 'New dependencies or services:', without what stands in brackets behind them."""
    items = named_items(record.seen(6), LINES[0])
    if items and NONE_RE.match(items[0]):
        but = re.search(r"\b(?:except(?: for)?|apart from|besides|other than)\s+(.+)", items[0], re.IGNORECASE)
        items = [but[1]] if but else []         # what follows `none` is another list
    names = []
    for item in items:
        described = False
        for part in (re.split(r"[,;]\s*|\s+and\s+", re.sub(r"\([^()]*\)", "", item))):
            name, *use = re.split(r"\s+[-\u2013\u2014]\s+|:\s", part, maxsplit=1)
            # in a list each item is one dependency, and the commas of its description name no other
            if plain(name) and (len(items) == 1 or not described or use or re.search(r"\s\W*v?\d", name)):
                names.append(plain(name))
            described = described or bool(use)
    return [re.split(r"[\s`]", x)[0] if re.search(r"\s\W*v?\d", x) else x for x in names]


def dependency_checks(record: Record) -> list[list[str]]:
    return table(record.seen(6), "dependency", "dependency or service", "service")


# ---- a spike

class Experiment(NamedTuple):
    hours: float | None
    money: str
    results: dict[str, list[str]]       # possible result in lower case -> the features whose rows it changes


def experiment(record: Record) -> Experiment:
    limit = record.field(9, "limit", seen=True) or ""
    hours = named_line(limit, "Hours")
    number = re.match(r"\d+(?:\.\d+)?", hours)
    rows = table(record.field(9, "results", seen=True) or "", "result")
    return Experiment(float(number[0]) if number else None, named_line(limit, "Money"), {
        plain(r[0]).lower(): [] if NONE_RE.match(r[-1]) else [plain(x) for x in r[-1].split(",") if plain(x)] for r in rows if plain(r[0])})


def answer(record: Record) -> tuple[str, str]:
    """(the result in lower case, the evidence below it)."""
    body = record.seen(10).strip()
    m = re.match(r"\**Result\**\s*:\**[ \t]*(.*?)[ \t]*(?:\n|\Z)", body, re.IGNORECASE)
    return (plain(m[1]).rstrip(".").lower(), body[m.end():].strip()) if m else ("", body)

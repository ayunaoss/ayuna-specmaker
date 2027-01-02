"""What stands inside the sections of a record: checks to keep, the challenge, dependencies, an experiment and its answer
(design 4.2 to 4.6)."""

from __future__ import annotations

import re
from typing import NamedTuple

from ..files import SCENARIO_ID_RE
from ..markdown import scan
from .record import LINES, Record, named_items, named_line

KEEP = "must keep working"
NONE_RE = re.compile(r"\W*(?:none|n/a|no|-)(?![\w-])", re.IGNORECASE)      # and not a name such as `no-login`
UNCLEAR = "unclear"


def table(text: str, *first: str) -> list[list[str]]:
    """The rows of the first table whose first column has one of these names; each row has as many cells as the header."""
    return [list(r.values()) for r in named_rows(text, *first)]


def named_rows(text: str, *first: str) -> list[dict[str, str]]:
    """The same, with the name of its column for each cell. A name that is there twice gets a number."""
    rows: list[dict[str, str]] = []
    names: list[str] = []
    for x in scan(text):
        cells = [*x.shape.cells]
        if not cells:
            if names:
                break
        elif names and not x.shape.rule:
            rows.append(dict(zip(names, cells + [""] * len(names), strict=False)))
        elif not names and plain(cells[0]).lower() in first:
            names = [name if name not in cells[:k] else f"{name} {k + 1}" for k, name in enumerate(cells)]
    return rows


def plain(cell: str) -> str:
    return cell.strip("*_` ")


# ---- section 2

def regression_checks(record: Record) -> tuple[list[str], list[str]]:
    """(scenario IDs and exact names of tests that must pass at every sign-off, entries that can't be read)."""
    names: list[str] = []
    odd: list[str] = []
    for entry in (x.shape.entry for x in scan(record.field(2, KEEP, seen=True) or "") if x.shape.entry):
        said = re.match(r"`([^`]+)`", entry) or re.match(rf"\**({SCENARIO_ID_RE.pattern})", entry)
        if said:
            names.append(said[1].strip())
        elif not NONE_RE.match(entry):
            odd.append(entry)
    return list(dict.fromkeys(names)), odd


def is_scenario(name: str) -> bool:
    return bool(SCENARIO_ID_RE.fullmatch(name))


def settled_differences(record: Record) -> dict[str, str]:
    """Text of a known difference in the master -> resolved or stays, from section 2."""
    found = (re.fullmatch(r"Known difference:\s*(\S.*?)\s*:\s*\**(resolved|stays)\**\s*\.?", x.shape.entry, re.IGNORECASE) for x in scan(record.seen(2)))
    return {" ".join(m[1].split()): m[2].lower() for m in found if m}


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
    for x in scan(text):
        cells = x.shape.cells
        inside = bool(cells) and (inside or plain(cells[0]).lower() in CHALLENGE_HEADS)
        out.append("| " + " | ".join(c.replace("|", "\\|") for c in cells[:4]) + " |" if inside else x.text)
    return "\n".join(out)


# ---- section 6

DEPENDENCY_COLUMNS = ("Dependency", "Source", "Known weaknesses", "Maintenance", "Compared with", "Licence", "Reach", "Pinning", "Checked on")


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


def dependency_checks(record: Record) -> list[dict[str, str]]:
    """Column -> cell. A record from before 1.1 has two columns less."""
    known = {x.lower(): x for x in DEPENDENCY_COLUMNS}
    rows = named_rows(record.seen(6), "dependency", "dependency or service", "service")
    return [{DEPENDENCY_COLUMNS[0] if k == 0 else known.get(plain(name).lower(), name): cell for k, (name, cell) in enumerate(r.items())} for r in rows]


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

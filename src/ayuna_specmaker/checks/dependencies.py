"""A new dependency or service is listed in section 6 with its security check (design 4.6)."""

from __future__ import annotations

import re

from ..model.parts import DEPENDENCY_COLUMNS, dependency_checks, new_dependencies, plain
from ..model.record import WHERE, Record
from ..util import Report

NAME = DEPENDENCY_COLUMNS[0]
NEW_COLUMNS = {"Maintenance", "Compared with"}         # since 1.1
DATE_RE = re.compile(r"\b\d{4}-\d{2}(?:-\d{2})?\b")
# the first choice; anything else needs its reason
PERMISSIVE_RE = re.compile(r"(?<![\w-])(?:MIT(?:-0)?|(?:0|[234][- ]clause[- ])?BSD(?:-\w+)*|Apache(?:[- ](?:License[- ])?(?:v(?:ersion )?)?2(?:\.0)?)?|ISC|PSF(?:-2\.0|L)?|"
                           r"Python-2\.0|Zlib|BSL-1\.0|Unlicense|CC0(?:-1\.0)?|PostgreSQL|public domain)(?![\w-])", re.IGNORECASE)
REASON_RE = re.compile(r"\bbecause\s+\w", re.IGNORECASE)


def _names(name: str, cell: str) -> bool:
    return bool(re.match(rf"{re.escape(name)}(?![\w-])", plain(cell).replace("`", ""), re.IGNORECASE))


def check_dependencies(record: Record, rep: Report, signed: bool) -> None:
    """`signed`: a person has approved the design, so a table with the columns of 1.0 stays as it is."""
    names, rows = new_dependencies(record), dependency_checks(record)
    head = "| " + " | ".join(DEPENDENCY_COLUMNS) + " |"
    for name in names:
        mine = [r for r in rows if _names(name, r[NAME])]
        if not mine:
            rep.err(WHERE, f"section 6 lists {name} without its security check: add a row to the table '{head}'; if it is only a "
                    "description of another one, put that in brackets")
            continue
        _check_row(name, mine[0], signed and not NEW_COLUMNS & mine[0].keys(), rep)
    for r in rows:
        if not any(_names(name, r[NAME]) for name in names):
            rep.err(WHERE, f"section 6 checks {plain(r[NAME]) or '(no name)'}, which the line 'New dependencies or services:' doesn't name")


def _check_row(name: str, cells: dict[str, str], old: bool, rep: Report) -> None:
    what = f"the security check of {name} in section 6"
    if lacks := [x for x in DEPENDENCY_COLUMNS if not (old and x in NEW_COLUMNS) and not cells.get(x, "").strip("-– ")]:
        rep.err(WHERE, f"{what} doesn't say: {', '.join(lacks)}; what can't be confirmed is an unknown of section 4")
        return
    if not re.search(r"\b\d{4}-\d{2}-\d{2}\b", cells["Checked on"]):
        rep.err(WHERE, f"{what} needs its date (YYYY-MM-DD) under 'Checked on'")
    if old:
        return
    if not DATE_RE.search(cells["Maintenance"]):
        rep.err(WHERE, f"{what} needs the date of its last release (YYYY-MM or YYYY-MM-DD) under 'Maintenance'; for a service, since when its version is supported")
    if not PERMISSIVE_RE.search(cells["Licence"]) and not REASON_RE.search(cells["Licence"]):
        rep.err(WHERE, f"{what}: '{plain(cells['Licence'])}' is no permissive licence (MIT, BSD, Apache-2.0 ...), and those come first: "
                "choose one that has it, or write '<licence>, because ...'")


def checked_dependencies(record: Record) -> list[str]:
    """Each security check as one line, for the signer and the report."""
    return ["; ".join([f"security check of {plain(r[NAME])}", *(f"{k}: {v}" for k, v in r.items() if k != NAME)]) for r in dependency_checks(record)]

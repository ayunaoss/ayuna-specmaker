"""A new dependency or service is listed in section 6 with its security check (design 4.6)."""

from __future__ import annotations

import re

from ..model.parts import DEPENDENCY_COLUMNS, dependency_checks, new_dependencies, plain
from ..model.record import WHERE, Record
from ..util import Report


def _names(name: str, cell: str) -> bool:
    return bool(re.match(rf"{re.escape(name)}(?![\w-])", plain(cell).replace("`", ""), re.IGNORECASE))


def check_dependencies(record: Record, rep: Report) -> None:
    names, rows = new_dependencies(record), dependency_checks(record)
    head = "| " + " | ".join(DEPENDENCY_COLUMNS) + " |"
    for name in names:
        mine = [r for r in rows if _names(name, r[0])]
        if not mine:
            rep.err(WHERE, f"section 6 lists {name} without its security check: add a row to the table '{head}'; if it is only a "
                    "description of another one, put that in brackets")
            continue
        cells = dict(zip(DEPENDENCY_COLUMNS, mine[0], strict=False))
        if lacks := [x for x in DEPENDENCY_COLUMNS if not cells.get(x, "").strip("-– ")]:
            rep.err(WHERE, f"the security check of {name} in section 6 doesn't say: {', '.join(lacks)}; what can't be confirmed is an unknown of section 4")
        elif not re.search(r"\b\d{4}-\d{2}-\d{2}\b", cells["Checked on"]):
            rep.err(WHERE, f"the security check of {name} in section 6 needs its date (YYYY-MM-DD) under 'Checked on'")
    for r in rows:
        if not any(_names(name, r[0]) for name in names):
            rep.err(WHERE, f"section 6 checks {plain(r[0]) or '(no name)'}, which the line 'New dependencies or services:' doesn't name")


def checked_dependencies(record: Record) -> list[str]:
    """Each security check as one line, for the signer and the report."""
    return ["; ".join([f"security check of {plain(r[0])}", *(f"{k}: {v}" for k, v in zip(DEPENDENCY_COLUMNS[1:], r[1:], strict=False))]) for r in dependency_checks(record)]

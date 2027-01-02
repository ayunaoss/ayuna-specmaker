"""The verifier looked at every scenario and every part of the design that the sprint builds: its tables name each one (design 7)."""

from __future__ import annotations

import re

from ..markdown import placed
from ..model.backlog import Backlog
from ..model.workspace import Change
from ..util import Report
from .answers import check_isolation

CODE_AT_RE = re.compile(r"code:\s*`?([^\s`|,;]+?)(?::\d+(?:-\d+)?)?(?=[`\s|,;]|$)", re.IGNORECASE)


def to_prove(b: Backlog, stories: list[str]) -> tuple[list[str], list[str]]:
    """(the scenarios that these stories cover, the parts of the design that they build). `Build` is the whole section, and no part."""
    mine = [b.stories[x] for x in stories if x in b.stories]
    return sorted({sc for s in mine for sc in s.covers}), sorted({x for s in mine for x in s.design if x.lower() != "build"})


def _rows(text: str) -> tuple[list[tuple[str, ...]], list[tuple[str, ...]]]:
    """(rows of the table of scenarios, rows of the design conformance)."""
    scenarios: list[tuple[str, ...]] = []
    parts: list[tuple[str, ...]] = []
    inside = False
    for x, name in placed(text):
        cells = tuple(cell.strip() for cell in x.shape.cells)
        if not cells:
            inside = False
        elif x.shape.head:
            inside = cells[0].lower().startswith("scenario")
        elif not x.shape.rule:
            if inside:
                scenarios.append(cells)
            elif name.startswith("design conformance"):
                parts.append(cells)
    return scenarios, parts


def check_proof(c: Change, text: str, where: str, b: Backlog, stories: list[str], serious: bool) -> Report:
    """`serious`: the report has a Blocker or Major, which then says why something isn't proven."""
    rep = Report()
    check_isolation(text, where, rep)
    wanted, parts = to_prove(b, stories)
    rows, fixed = _rows(text)
    found = {m[0].upper(): r for r in rows if (m := re.search(r"[A-Z][A-Z0-9]*-\d+\.\d+", r[0], re.IGNORECASE))}
    if lacks := [sc for sc in wanted if sc not in found]:
        rep.err(where, f"its table '| Scenario | Implemented at | Test | Test is meaningful | Result |' has no row for {', '.join(lacks)}")
    for sc in (x for x in wanted if x in found):
        at, test, good = (*found[sc][1:4], "", "", "")[:3]
        named = CODE_AT_RE.findall(at)
        if not serious and (not named or not all((c.ws.project / f).exists() for f in named)):
            rep.err(where, f"{sc}: 'Implemented at' must name code that is there, as code:<path>:<line>, and says '{at[:60]}'")
        if not serious and (not re.search(r"\w", test) or not re.match(r"\W*yes\b", good, re.IGNORECASE)):
            rep.err(where, f"{sc}: no test is named, or it isn't called meaningful ('{good[:40]}'), and no Blocker or Major says so")
        if not serious and re.search(r"(?i)\b(?:no|not|missing|fail\w*|differs|unclear|partly)\b|^\W*$", (*found[sc][4:5], "")[0]):
            rep.err(where, f"{sc}: its result is '{(*found[sc][4:5], '')[0][:40]}', and no Blocker or Major says so")
    told = "\n".join(" | ".join(r[:2]) for r in fixed).lower().replace("`", "")
    if lacks := [x for x in parts if re.sub(r"\.md(?=#| |$)", "", x.lower()) not in re.sub(r"\.md(?=#| |$)", "", told)]:
        rep.err(where, f"its table '## Design conformance' has no row whose Source is {', '.join(lacks)}")
    return rep

"""The Experiment and Answer sections of a spike (design 4.5)."""

from __future__ import annotations

from ..model.parts import experiment, plain, table
from ..model.record import WHERE, Record
from ..model.workspace import Change
from ..util import CHANGE_ID_RE, Report, has_content
from .template import without_blanks


def check_experiment(c: Change, record: Record, rep: Report) -> None:
    e = experiment(record)
    if not e.hours:
        rep.err(WHERE, "'### Limit' under Experiment needs the line '- Hours: <number>'")
    if not e.money:
        rep.err(WHERE, "'### Limit' under Experiment needs the line '- Money: ...' ('0' is an answer)")
    if len(e.results) < 2:
        rep.err(WHERE, "'### Results' under Experiment needs a table '| Result | What it means | Changes in the roadmap |' with at least two possible "
                "results: with only one, nothing would be learned")
    for result, features in e.results.items():
        if not features and not _says_none(record, result):
            rep.err(WHERE, f"the result '{result}' doesn't say which features of the roadmap it changes ('none' is an answer)")
        for x in features:
            if not CHANGE_ID_RE.fullmatch(x):
                rep.err(WHERE, f"the result '{result}' names '{x}', which is no feature name (kebab-case)")
    if has_content(without_blanks(record.seen(10))) and not (c.state["approval"] or c.state["amendments"]):
        rep.err(WHERE, "the Answer section has content, and the experiment isn't agreed yet: move it aside")


def _says_none(record: Record, result: str) -> bool:
    return any(plain(r[0]).lower() == result and r[-1].strip() for r in table(record.field(9, "results", seen=True) or "", "result"))

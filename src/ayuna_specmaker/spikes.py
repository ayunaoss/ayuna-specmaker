"""Spikes: small changes whose only product is an answer (design 4.5)."""

from __future__ import annotations

import json
import math
import re
from datetime import datetime
from typing import NamedTuple

from .model.attempts import Attempt, attempts, newest
from .model.building import load_record
from .model.design_files import design_digests
from .model.parts import UNCLEAR, answer, experiment
from .model.record import answer_at, parse_record, record_file, record_path
from .model.state import Row
from .model.workspace import Change, Workspace
from .rows import changed_rows, dependents, drafts, plan_now, rows_to_sign, signed_plan
from .sizing import MAX_HOURS
from .unknowns import design_unknowns
from .util import STATE_FILE, Report, digest, has_content, read, sha256

ASSUMED_RE = re.compile(r"(?is)(?=.*\bassum)(?=.*\btripwire)")
STORY = """\
# Backlog: {id}

> **TL;DR** The one story of a spike: run the experiment, and write the answer down.

#### S1 - Answer the question of {id}
- **Size**: S
- **Priority**: Must
- **Depends**: none
- [ ] T1.1 Run the experiment of the record; keep its files in the experiment/ folder of this change - files: {folder}/experiment/** - needs: none
- [ ] T1.2 Write the Answer section of the record - files: {record} - needs: T1.1

## Sprint Plan

| Sprint | Goal | Stories | Points |
|---|---|---|---|
| 1 | The question is answered | S1 | 2 |
"""


class Result(NamedTuple):
    spike: str              # the feature
    attempt: Attempt
    said: str               # its result in lower case


def fixed_backlog(c: Change) -> str:
    return STORY.format(id=c.id, folder=c.dir.relative_to(c.ws.project).as_posix(), record=record_file(c).relative_to(c.ws.project).as_posix())


def spike_mark(c: Change) -> str:
    """Ties the verifier's report to what it looked at. A spike changes no code, so this is its record, its answer, the
    files of the experiment and the rows that the answer changes."""
    f = record_file(c)
    text = read(f) if f.is_file() else ""
    return digest({"design": design_digests(c), "answer": text[answer_at(text):], "files": {c.rel(x): sha256(x) for x in experiment_files(c)},
                   "rows": {k: r.model_dump() if r else None for k, r in rows_to_sign(c).items()}})[:16]


def experiment_files(c: Change) -> list:
    return sorted(f for f in c.p("experiment").rglob("*") if f.is_file() and not f.is_symlink())


def kind_of(ws: Workspace, feature: str, rows: dict[str, Row]) -> str:
    """The kind of its newest attempt; one that never started says in its row that it is a spike."""
    a = newest(attempts(ws), feature)
    if a and a.state in ("active", "archived", "designed", "dropped"):
        folder = ws.changes / a.id if a.state == "active" else ws.archive / a.folder
        try:
            return str(json.loads(read(folder / STATE_FILE)).get("kind"))
        except (OSError, ValueError, AttributeError):
            return ""
    return "spike" if feature in rows and re.match(r"\W*spike\s*:", rows[feature].gives, re.IGNORECASE) else "code"


def is_spike(ws: Workspace, feature: str, rows: dict[str, Row]) -> bool:
    return kind_of(ws, feature, rows) == "spike"


def story_hours(c: Change) -> float:
    """How long one story may take: the project's limit, or the lower one that a spike sets itself."""
    own = experiment(load_record(c)).hours if c.kind == "spike" else None
    return min(own or math.inf, MAX_HOURS)


def results_needed(c: Change) -> list[Result]:
    """The answers of all finished spikes that this feature needs, the oldest first."""
    rows, found, out = plan_now(c.ws).rows, attempts(c.ws), []
    for name in rows[c.feature].needs if c.feature in rows else []:
        a = newest(found, name)
        if a and a.state == "archived" and is_spike(c.ws, name, rows) and (f := record_path(c.ws, a.id)).is_file():
            out.append(Result(name, a, answer(parse_record(read(f)))[0]))
    return sorted(out, key=lambda r: _archived_at(c.ws, r.attempt))


def _archived_at(ws: Workspace, a: Attempt) -> float:
    history = json.loads(read(ws.archive / a.folder / STATE_FILE))["history"]
    return max((datetime.fromisoformat(e["at"]).timestamp() for e in history if e["event"] == "archive"), default=0.0)


def check_needed_results(c: Change) -> Report:
    """After an unclear answer a design needs a newer spike, or says what it assumes and what would show that it is wrong."""
    rep, found = Report(), results_needed(c)
    assumed = [u for u in design_unknowns(c) if u.cls == "assume"]
    for k, r in enumerate(found):
        named = any(re.search(rf"(?<![\w-]){re.escape(r.spike)}(?![\w-])", f"{u.question} {u.affects} {u.answer}") for u in assumed)
        if r.said == UNCLEAR and not found[k + 1:] and not named:
            rep.err("record", f"the spike '{r.spike}' ended unclear: this feature needs a newer spike in its row, or an unknown of class assume in "
                    f"section 4 that names {r.spike} and has a tripwire")
    return rep


def check_answer(c: Change) -> Report:
    """The Answer section, and the roadmap rows that follow from it."""
    rep, record = Report(), load_record(c)
    results, (said, evidence) = experiment(record).results, answer(record)
    if not said:
        rep.err("record", "the Answer section must start with 'Result: <one of the listed results, or unclear>'")
        return rep
    if said != UNCLEAR and said not in results:
        rep.err("record", f"the result '{said}' is none of those listed under Experiment ({', '.join(results)}), and not {UNCLEAR}")
        return rep
    if not has_content(evidence):
        rep.err("record", "the Answer section needs the evidence and how to repeat it, below the result")
    # a second run of the sprint meets the rows that the first one signed
    plan, before = plan_now(c.ws), signed_plan(c.ws, without=c.id)
    now, signed = plan.rows, before.rows
    named = results.get(said, [])
    after = [x for x in dependents(c.ws, c.feature) if x not in named]
    theirs = {x for x in drafts(c) if x not in signed}             # their own signature covers these rows
    for x in named:
        if (x in now or x in signed) and now.get(x) == signed.get(x) and x not in theirs:
            rep.err("roadmap.md", f"the result '{said}' changes '{x}', and its row is still as it was signed")
    if said == UNCLEAR:
        for x in after:
            row = now.get(x)
            newer = row and [n for n in row.needs if n not in (signed[x].needs if x in signed else (c.feature,)) and is_spike(c.ws, n, now)
                             and (newest(attempts(c.ws), n) or Attempt("", "")).state != "archived"]
            if row and not newer and not ASSUMED_RE.match(row.because):
                rep.err("roadmap.md", f"'{x}' needs this spike, and its answer is unclear: give the row a new spike under Needs, an assumption with a "
                        f"tripwire under Because, or take the row out")
    new_spikes = {n for x in after for n in (now[x].needs if x in now else ()) if is_spike(c.ws, n, now)}
    allowed = {c.feature, *named, *(after if said == UNCLEAR else ()), *(new_spikes if said == UNCLEAR else ())}
    if odd := sorted(changed_rows(plan, before).keys() - theirs - allowed):
        rep.err("roadmap.md", f"the result '{said}' doesn't change {', '.join(odd)}: put the row back, or sign it with a change of kind `roadmap`")
    return rep

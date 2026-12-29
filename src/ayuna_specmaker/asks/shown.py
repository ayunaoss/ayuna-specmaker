"""What a person sees of a record before they sign: its impact, what was argued, and what it relies on (design 4)."""

from __future__ import annotations

from ..checks.challenge import argued
from ..checks.dependencies import checked_dependencies
from ..checks.impact import confirmed
from ..evidence.gates import security_gate
from ..model.ledger import kept
from ..model.parts import experiment, regression_checks
from ..model.record import Record, named_line
from ..model.workspace import Change
from ..spikes import results_needed


def argued_lines(c: Change, record: Record) -> list[str]:
    out = [f"impact confirmed: {confirmed(c, record)}"]
    out += [f"must keep working: {name}" for name in regression_checks(record)[0]]
    if said := named_line(record.seen(3), "Contradictions"):
        out.append(f"contradictions: {said}")
    out += argued(record)
    out += [f"kept against a challenge: {x}" for x in kept(c)]
    out += checked_dependencies(record)
    out += [f"result of the spike {r.spike}: {r.said or 'none written'}" for r in results_needed(c)]
    if c.kind == "spike":
        e = experiment(record)
        out.append(f"experiment: at most {e.hours or 0:g} hour(s), money: {e.money}; possible results: {', '.join(e.results)}")
    if c.kind == "code" and not security_gate(c.ws):
        out.append("no security check: project.md names no gate `security`, so each sprint needs a person's acceptance")
    return out

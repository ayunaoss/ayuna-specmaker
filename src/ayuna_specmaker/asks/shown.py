"""What a person sees of a record before they sign: its impact, what was argued, and what it relies on (design 4)."""

from __future__ import annotations

from ..approvals.progress import CHANGE_RE, STORY_RE, next_revision
from ..checks.challenge import argued
from ..checks.dependencies import checked_dependencies
from ..checks.impact import confirmed
from ..model.ledger import kept
from ..model.parts import experiment, regression_checks
from ..model.record import Record, named_line
from ..model.state import CODE
from ..model.workspace import Change
from ..reopening import hits
from ..requests import delta_req_hashes, reopened_by
from ..rework import signed_works
from ..spikes import results_needed
from ..system.charter import security_gate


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
    if c.kind in CODE and not security_gate(c.ws):
        out.append("no security check: project.md names no gate `security`, so each sprint needs a person's acceptance")
    return out


def rework_lines(c: Change, design: dict, asked_anew: bool) -> list[str]:
    """The whole rework table, and what opens again with this signature (design 4.7)."""
    out, found = [], signed_works(c.ws)
    for name, r in design["revisions"].items() if asked_anew else ():
        out.append(f"design of {name}: revision {next_revision(found, c.state['change_uid'], name, r['fingerprint'], r['new'])}"
                   + (" (new)" if r["new"] else "; it isn't complete until " + ("a `build` change builds it" if c.kind == "design" else "this change is archived")))
    out += [f"builds {name} r{x['revision']}{f' in {where}' if name in design['places'] else ''}, from {', '.join(ids)}"
            for name, x in design["implements"].items() for where, ids in x["at"].items()]
    for r in design["rework"]:
        if r["unbuilt"]:
            out.append(f"not built yet: {r['component']} ({r['where']}), {r['because']}: it is built to this design")
            continue
        where = "" if STORY_RE.fullmatch(r["where"]) or CHANGE_RE.fullmatch(r["where"]) or r["here"] or r["outcome"] != "rework" else \
            " - NOT in this plan: it stays open, and nothing that needs it can be built, until a later change builds it"
        out.append(f"{r['outcome']}: {r['component']} ({r['where']}), {r['because']}: {r['why']}{where}")
    again = hits(c, delta_req_hashes(c)) if asked_anew and c.track == "full" else {}
    return out + [f"opens again: sprint {n}, because {reopened_by(why)}" for n, why in again.items()]

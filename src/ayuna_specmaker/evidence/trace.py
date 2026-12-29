"""The scenario -> story -> test matrix."""

from __future__ import annotations

from datetime import datetime

from ..files import scan_refs
from ..model.backlog import parse_backlog
from ..model.workspace import Change
from ..specs import delta_scenarios, retired_scenarios
from ..util import now, read, write_text
from .gates import read_gates


def proven(change: Change, sprint: int | None = None) -> dict[str, str]:
    """Scenario -> outcome of its tests, from the gate record of one sprint, or of all, where the latest run counts."""
    runs = [rec for n in ([str(sprint)] if sprint else change.state["sprints"]) if (rec := read_gates(change, int(n)))]
    out: dict[str, str] = {}
    for rec in sorted(runs, key=lambda r: datetime.fromisoformat(r["at"])):
        out |= {sc: said for sc, said in rec["scenarios"].items() if said != "missing" or sc not in out}
    return out


def trace_matrix(change: Change, only: list[str] | None = None, sprint: int | None = None) -> tuple[str, list[str]]:
    """(the matrix, scenarios that no test proves). The gates say what is proven; files that name an ID only show where
    to look."""
    scen, said = delta_scenarios(change), proven(change, sprint)
    b = None
    if change.p("backlog.md").is_file():
        b, _ = parse_backlog(read(change.p("backlog.md")))
    by_scn: dict[str, list[str]] = {}
    if b:
        for s in b.stories.values():
            for sc in s.covers:
                by_scn.setdefault(sc, []).append(s.id)
    ids = sorted(scen) if only is None else sorted(i for i in scen if i in only)
    refs = scan_refs(change.ws, ids)
    gaps = []
    rows = ["| Scenario | Requirement | Stories | Status | Result | Tests that name it | Other code |",
            "|---|---|---|---|---|---|---|"]
    for sc in ids:
        rid, title = scen[sc]
        stories = by_scn.get(sc, [])
        st = "-"
        if b and stories:
            st = "done" if all(b.stories[x].done for x in stories) else "open"
        tests = refs[sc]["tests"]
        result = said.get(sc, "missing")
        if result != "passed":
            gaps.append(sc)
        rows.append(f"| {sc} {title} | {rid} | {', '.join(stories) or '**none**'} | {st} | {result} | "
                    f"{'<br>'.join(tests) or '-'} | {'<br>'.join(refs[sc]['code']) or '-'} |")
    head = (f"# Traceability: {change.id}\n\nGenerated {now()} by specmaker trace. "
            f"{len(ids)} scenario(s), {len(ids) - len(gaps)} proven by a test, {len(gaps)} not.\n\n")
    out = head + "\n".join(rows) + "\n"
    retired = retired_scenarios(change) if only is None else {}
    if retired:
        rrefs = scan_refs(change.ws, sorted(retired))
        removers: dict[str, list[str]] = {}
        if b:
            for s in b.stories.values():
                for rid in s.removes:
                    removers.setdefault(rid, []).append(s.id)
        rows = ["| Retired scenario | Why | Stories | Still referenced by |", "|---|---|---|---|"]
        for sid, why in sorted(retired.items()):
            left = rrefs[sid]["tests"] + rrefs[sid]["code"]
            if left:
                gaps.append(sid)
            rid = sid.rsplit(".", 1)[0]
            rows.append(f"| {sid} | {why} | {', '.join(removers.get(rid, [])) or '-'} | "
                        f"{'<br>'.join(left) or 'nothing (confirmed)'} |")
        out += "\n## Removals\n\nThese must have no tests or code left.\n\n" + "\n".join(rows) + "\n"
    return out, gaps


def write_trace(c: Change, n: int, covers: list[str]) -> str:
    """The matrix of one sprint, beside its other evidence."""
    f = c.p(f"reviews/{c.run_name(n)}-trace.md")
    write_text(f, trace_matrix(c, only=covers, sprint=n)[0])
    return c.rel(f)

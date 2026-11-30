"""The scenario -> story -> test matrix."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .backlog import parse_backlog
from .files import scan_refs
from .specs import delta_scenarios, retired_scenarios
from .util import now, read
from .workspace import Change


def trace_matrix(change: Change, only: Optional[List[str]] = None) -> Tuple[str, List[str]]:
    scen = delta_scenarios(change)
    b = None
    if change.p("backlog.md").is_file():
        b, _ = parse_backlog(read(change.p("backlog.md")))
    by_scn: Dict[str, List[str]] = {}
    if b:
        for s in b.stories.values():
            for sc in s.covers:
                by_scn.setdefault(sc, []).append(s.id)
    ids = sorted(scen) if only is None else sorted(i for i in scen if i in only)
    refs = scan_refs(change.ws, ids)
    gaps = []
    rows = ["| Scenario | Requirement | Stories | Status | Tests | Other code refs |",
            "|---|---|---|---|---|---|"]
    for sc in ids:
        rid, title = scen[sc]
        stories = by_scn.get(sc, [])
        st = "-"
        if b and stories:
            st = "done" if all(b.stories[x].done for x in stories) else "open"
        tests = refs[sc]["tests"]
        if not tests:
            gaps.append(sc)
        rows.append(f"| {sc} {title} | {rid} | {', '.join(stories) or '**none**'} | {st} | "
                    f"{'<br>'.join(tests) or '**none**'} | {'<br>'.join(refs[sc]['code']) or '-'} |")
    head = (f"# Traceability: {change.id}\n\nGenerated {now()} by specmaker.py trace. "
            f"{len(ids)} scenario(s), {len(ids) - len(gaps)} with tests, {len(gaps)} without.\n\n")
    out = head + "\n".join(rows) + "\n"
    retired = retired_scenarios(change) if only is None else {}
    if retired:
        rrefs = scan_refs(change.ws, sorted(retired))
        removers: Dict[str, List[str]] = {}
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

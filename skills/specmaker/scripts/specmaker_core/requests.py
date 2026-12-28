"""Change requests: impact of changed requirements and reopening signed-off sprints."""

from __future__ import annotations

import hashlib
import re
from typing import Dict, List, Optional

from .backlog import parse_backlog
from .files import scan_refs, task_paths
from .specs import capability_of, delta_scenarios, load_living, parse_requirements
from .system.contracts import change_contracts, contract_paths, contract_users, contracts_in
from .system.delta import effective_system
from .system.map import living_system, owner_of, system_dependents
from .util import now, read


def delta_req_hashes(c: "Change") -> Dict[str, str]:
    out = {}
    for f in c.delta_specs():
        reqs, _, _ = parse_requirements(read(f), delta=True)
        for r in reqs:
            out[r.id] = hashlib.sha256((r.section + "\n" + r.text).encode()).hexdigest()
    return out


def baseline_hashes(c: "Change") -> Optional[Dict[str, str]]:
    """Requirement hashes of the approved design before the latest amendment (snapshot taken by `amend`).

    With the design reopened and no amendment snapshot, fall back to the current approval's hashes."""
    amends = c.state.get("amendments", [])
    if amends and amends[-1].get("req_hashes_before") is not None:
        return amends[-1]["req_hashes_before"]
    acc = c.state.get("accreditation") or {}
    if not acc.get("lock") and acc.get("req_hashes"):
        return acc["req_hashes"]
    return None


def reopen_affected_sprints(c: "Change", rec: dict) -> List[str]:
    """After a re-accreditation, reopen signed-off sprints whose stories cover changed requirements."""
    amends = c.state.get("amendments", [])
    if amends and amends[-1].get("wording_only"):
        return ["wording-only amendment: no sprints reopened"]
    old = baseline_hashes(c) if amends else None
    if old is None:
        return []
    new = rec.get("req_hashes", {})
    changed = {rid for rid in set(old) | set(new) if old.get(rid) != new.get(rid)}
    rec["changed_requirements"] = sorted(changed)
    if not changed or not c.p("backlog.md").is_file():
        return [f"changed requirements since last approval: {', '.join(sorted(changed)) or 'none'}"]
    b, _ = parse_backlog(read(c.p("backlog.md")))
    out = [f"changed requirements since last approval: {', '.join(sorted(changed))}"]
    for n, s in sorted(c.state.get("sprints", {}).items(), key=lambda kv: int(kv[0])):
        if s.get("status") != "signed-off":
            continue
        hit = sorted({sc for sid in s.get("stories", b.plan.get(int(n), [])) if sid in b.stories
                      for sc in b.stories[sid].covers if sc.rsplit(".", 1)[0] in changed})
        if hit:
            s.setdefault("history", []).append({k: v for k, v in s.items() if k != "history"})
            for k in ("by", "via", "at", "context", "accepted_gaps", "deviations", "accepted_findings", "code_read"):
                s.pop(k, None)  # the signed sign-off lives on in history only
            s.update({"status": "reopened", "reopened_at": now(), "reopen_scenarios": hit})
            out.append(f"sprint {n} REOPENED: its stories cover changed scenarios {', '.join(hit)}; "
                       f"re-run it (`sprint-start {c.id} {n}`) and sign it off again")
    return out


def impact_report(c: "Change", reqs_arg: Optional[List[str]]) -> str:
    old_h = baseline_hashes(c)
    now_h = delta_req_hashes(c)
    if reqs_arg:
        changed = sorted(set(reqs_arg))
        basis = "requirements named on the command line"
    elif old_h is not None:
        old = old_h
        acc_now = c.state.get("accreditation") or {}
        changed = sorted(rid for rid in set(old) | set(now_h) if old.get(rid) != now_h.get(rid))
        basis = ("changes made by the latest amendment (design before the amendment vs the re-approved design)"
                 if acc_now.get("lock") else "delta specs compared with the design before the current amendment")
    else:
        changed = sorted(now_h)
        basis = "all requirements of this change (nothing approved yet)"
    b = parse_backlog(read(c.p("backlog.md")))[0] if c.p("backlog.md").is_file() else None
    sprint_of = {sid: n for n, ids in (b.plan.items() if b else []) for sid in ids}
    sprints = c.state.get("sprints", {})
    scen = delta_scenarios(c)
    lines = [f"# Impact: {c.id}", "", f"Generated {now()} by specmaker.py impact. Basis: {basis}.", ""]
    if not changed:
        files = [x for st in (b.stories.values() if b else []) for x in task_paths(st)]
        return "\n".join(lines + ["No changed requirements.", ""] + impact_components(c, [], files)).rstrip() + "\n"
    rows = ["| Requirement | Scenarios | Stories (sprint: status) | Files (from tasks) | Tests |", "|---|---|---|---|---|"]
    touched_sprints: Dict[int, str] = {}
    all_scn: List[str] = []
    all_files: List[str] = []
    for rid in changed:
        scns = sorted(s for s in scen if s.rsplit(".", 1)[0] == rid)
        stories = []
        files: List[str] = []
        if b:
            for sid, st in b.stories.items():
                if any(sc.rsplit(".", 1)[0] == rid for sc in st.covers):
                    n = sprint_of.get(sid)
                    status = sprints.get(str(n), {}).get("status", "not started") if n else "unplanned"
                    stories.append(f"{sid} (S{n}: {status})" if n else f"{sid} (unplanned)")
                    files += task_paths(st)
                    scns = sorted(set(scns) | {sc for sc in st.covers if sc.rsplit(".", 1)[0] == rid})
                    if n:
                        touched_sprints[n] = status
        all_scn += scns
        all_files += files
        rows.append(f"| {rid}{'' if rid in now_h else ' (removed)'} | {', '.join(scns) or '-'} | "
                    f"{'<br>'.join(stories) or '-'} | {'<br>'.join(sorted(set(files))) or '-'} | {{tests:{rid}}} |")
    refs = scan_refs(c.ws, sorted(set(all_scn)))
    text = "\n".join(rows)
    for rid in changed:
        tests = sorted({t for sc in all_scn if sc.rsplit(".", 1)[0] == rid for t in refs.get(sc, {}).get("tests", [])})
        text = text.replace(f"{{tests:{rid}}}", "<br>".join(tests) or "-")
    lines.append(text)
    lines.append("")
    lines += impact_components(c, changed, all_files)
    done = sorted(n for n, st in touched_sprints.items() if st == "signed-off")
    live = sorted(n for n, st in touched_sprints.items() if st in ("active", "interrupted"))
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Changed requirements: {', '.join(changed)}")
    lines.append(f"- Signed-off sprints affected (reopen on re-approval): {', '.join(map(str, done)) or 'none'}")
    lines.append(f"- In-progress sprints affected: {', '.join(map(str, live)) or 'none'}")
    if done:
        lines.append(f"- Rewind candidate: `rewind {c.id} --to sprint:{min(done)}` discards all code since sprint {min(done)} began")
    elif live:
        lines.append(f"- Rewind candidate: `rewind {c.id} --to sprint` discards the active sprint's work; "
                     f"`--to head` discards only uncommitted work")
    else:
        lines.append("- No implemented work is affected; no rewind needed")
    return "\n".join(lines) + "\n"


def impact_components(c: "Change", reqs: List[str], files: List[str]) -> List[str]:
    """'## Components' lines for impact: owners of the changed requirements and files, what depends on
    them, and the tools and scripts that support them. Empty without a system map."""
    m = effective_system(c)[0]
    if m is None:
        return []
    cap_of = {rid: cap for rid, (cap, _) in load_living(c.ws).items()}
    for f in c.delta_specs():
        cap_of.update({r.id: capability_of(c, f) for r in parse_requirements(read(f), delta=True)[0]})
    by_cap = {cap: comp.name for comp in m.comps.values() for cap in comp.capabilities}
    touched = {by_cap[cap_of[r]] for r in reqs if cap_of.get(r) in by_cap}
    touched |= {o for f in files if (o := owner_of(re.split(r"[*?\[]", f)[0].rstrip("/") or ".", m)) and o != "shared"}
    deps, sup = system_dependents(m, touched)
    _, decls, _ = change_contracts(c)
    living = set(contract_paths(living_system(c.ws)[0]))
    contracts = []
    for key in sorted(contracts_in(files, m) | set(decls)):
        # a contract this change adds has no users before it, so it needs no declaration
        kind, adr = decls.get(key, ("undeclared" if key in living else "new", None))
        users = contract_users(m, key)
        contracts.append(f"  - {key} ({kind}{f', ADR {adr}' if adr else ''}): used by {', '.join(users) or 'nobody'}")
    return ["## Components", "",
            f"- Touched: {', '.join(sorted(touched)) or 'none'}",
            f"- Depend on them (re-run their gates, check their scenarios): {', '.join(deps) or 'none'}",
            f"- Tools and scripts that support them: {', '.join(sup) or 'none'}",
            "- Contracts changed:" + ("" if contracts else " none"), *contracts, ""]

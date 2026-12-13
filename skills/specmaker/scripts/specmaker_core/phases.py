"""Phase gates, review reports, sprint checks and the next step."""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from .approvals import check_approvals, FINDING_KINDS
from .backlog import Backlog, check_backlog, parse_backlog, plan_approval_problem, plan_required, plan_with_verdict
from .documents import check_adrs, HLD_REQUIRED, lint_doc, LLD_REQUIRED
from .files import changed_files, path_allowed, task_paths
from .gates import check_gates_evidence
from .specs import check_removals, check_specs
from .system.check import check_system
from .system.contracts import undeclared_contracts
from .system.delta import change_unowned
from .unknowns import check_unknowns
from .util import find_section, has_content, PHASES, read, Report, sections, strip_comments
from .workspace import Change


def design_report(change: Change) -> Report:
    rep = Report()
    track = change.track
    if track == "full" or change.p("hld.md").is_file():
        rep.extend(lint_doc(change, "hld.md", HLD_REQUIRED[track]))
        rep.extend(check_unknowns(change, "hld.md", strict=False))
    rep.extend(lint_doc(change, "lld.md", LLD_REQUIRED[track]))
    rep.extend(check_unknowns(change, "lld.md", strict=True))
    rep.extend(check_specs(change))
    rep.extend(check_adrs(change))
    rep.extend(check_system(change))
    if track == "full" and not change.adrs():
        rep.warn("adrs/", "no ADRs; record framework, data, and deployment decisions unless project.md already settles them")
    return rep


# Minimum review lenses that must have reported (in any round) before a verdict.
REQUIRED_LENSES = {"full": ["consistency", "readiness"], "lite": ["readiness"]}
REVIEW_NAME_RE = re.compile(r"^accredit-r(\d+)-([a-z0-9-]+)\.md$")


def review_lenses(change: "Change") -> Dict[str, List[int]]:
    """lens -> rounds it reported in, from reviews/accredit-r<N>-<lens>.md."""
    out: Dict[str, List[int]] = {}
    d = change.p("reviews")
    if d.is_dir():
        for f in d.glob("accredit-r*-*.md"):
            m = REVIEW_NAME_RE.match(f.name)
            if m:
                out.setdefault(m.group(2), []).append(int(m.group(1)))
    return out


REPORT_VERDICT_RE = re.compile(r"^\s*[-*]\s*Verdict\s*:\s*(PASS-WITH-NOTES|PASS|FAIL)\b", re.M | re.I)
REPORT_BLOCKER_RE = re.compile(r"^###\s+(G\d+)\s+\[Blocker\]", re.M | re.I)
LEDGER_ENTRY_RE = re.compile(r"^- \*\*(L-\d+)\*\* `([A-Z]+)`[^\n]*?\(re: ([^)]*)\)", re.M)
LEDGER_REF_RE = re.compile(r"(?<![\w-])(?:accredit-)?(r\d+-[a-z0-9-]+?)(?:\.md)?#(G\d+)", re.I)


def verification_verdict(text: str) -> Optional[str]:
    """The binding verdict of a verifier report: its last Verdict line (a header line may come first)."""
    found = re.findall(r"^\W*Verdict\W*:\s*(PASS-WITH-NOTES|PASS|FAIL)\b", text, re.M | re.I)
    return found[-1].upper() if found else None


def report_complete(text: str) -> bool:
    """A finished review report has its Verdict line and a '## Findings' heading."""
    return bool(REPORT_VERDICT_RE.search(text)) and bool(re.search(r"^##\s+Findings\s*$", text, re.M | re.I))


def ledger_refs(change: "Change") -> Dict[Tuple[str, str], List[Tuple[str, str]]]:
    """(report file name, G<n>) -> [(ledger entry, kind)], from '(re: <report>#G<n>)' references."""
    out: Dict[Tuple[str, str], List[Tuple[str, str]]] = {}
    f = change.p("ledger.md")
    if f.is_file():
        for m in LEDGER_ENTRY_RE.finditer(read(f)):
            for rm in LEDGER_REF_RE.finditer(m.group(3)):
                out.setdefault(("accredit-" + rm.group(1).lower() + ".md", rm.group(2).upper()), []).append((m.group(1), m.group(2).lower()))
    return out


def check_review_reports(change: "Change", verdict: str) -> Report:
    """Reports must be complete, and every Blocker resolved: fixed and re-reviewed (a later round
    of that lens), or settled in the ledger. A Blocker is never declined."""
    rep = Report()
    lenses = review_lenses(change)
    refs = ledger_refs(change)
    for lens, rounds in sorted(lenses.items()):
        name = f"accredit-r{max(rounds)}-{lens}.md"
        text = read(change.p("reviews") / name)
        if not report_complete(text):
            msg = (f"{name} is incomplete (no 'Verdict:' line or '## Findings'): the reviewer did not finish; "
                   f"retry once, or record the lens as not run")
            if lens in REQUIRED_LENSES[change.track]:
                rep.err("reviews/", msg)
            else:
                rep.warn("reviews/", msg)
            continue
        blockers = REPORT_BLOCKER_RE.findall(text)
        vm = REPORT_VERDICT_RE.search(text)
        if vm and vm.group(1).upper() == "FAIL" and not blockers:
            rep.err("reviews/", f"{name} says FAIL but lists no '### G<n> [Blocker] ...' finding; "
                    f"fix the report's format so each Blocker can be resolved and traced")
        elif vm and vm.group(1).upper() != "FAIL" and blockers:
            rep.err("reviews/", f"{name} lists Blocker(s) {', '.join(blockers)} but its verdict is "
                    f"{vm.group(1).upper()}; a report with any Blocker is FAIL")
        for g in blockers:
            # Only the lens's latest report counts: a later round means the fix was re-reviewed.
            # The ledger is append-only, so the latest settling entry is the one that stands.
            entries = refs.get((name, g.upper()), [])
            stance = [(lid, k) for lid, k in entries if k in FINDING_KINDS]
            last = stance[-1] if stance else None
            stray = [lid for lid, k in entries if k not in FINDING_KINDS]
            hint = f"; {', '.join(stray)} reference it but are not finding outcomes" if stray else ""
            if last and last[1] == "declined":
                rep.err("ledger.md", f"{last[0]} declines Blocker {name}#{g}; a Blocker is never declined: fix it and "
                        f"re-review, contest or escalate it (`--kind contested|escalated`), or make it a condition" + hint)
            elif not last or (last[1] == "condition" and verdict != "conditional"):
                rep.err("reviews/", f"Blocker {name}#{g} is unresolved: fix it and re-review the lens "
                        f"(round {max(rounds) + 1}), contest or escalate it (`ledger --kind contested|escalated "
                        f"--ref {name}#{g}`), or make it a condition of a conditional verdict (`--kind condition`)"
                        + hint)
    return rep


def gate(change: Change, target: str) -> Report:
    rep = Report()
    cur = change.phase
    order = PHASES.index
    if target == "archived":
        rep.err("phase", "use `archive` to archive a change")
        return rep
    if target not in PHASES:
        rep.err("phase", f"unknown phase '{target}'")
        return rep
    if order(target) <= order(cur):
        rep.err("phase", f"'{target}' is not ahead of '{cur}'; use `amend` to reopen design")
        return rep
    docs_jump = change.state.get("docs_only") and cur == "accredit" and target == "retro"
    if order(target) != order(cur) + 1 and not docs_jump:
        rep.err("phase", f"phases advance one at a time ({cur} -> {PHASES[order(cur) + 1]})"
                + ("; a docs-only change may go accredit -> retro" if change.state.get("docs_only") else ""))
        return rep
    open_reqs = [f"{cid} is still '{r['status']}'" for cid, r in sorted(change.state.get("requests", {}).items())
                 if r.get("status") in ("parked", "amend", "applying")]
    if target == "retro" and open_reqs:
        for msg in open_reqs:
            rep.err("requests", msg + "; decide or apply it before retro")
    if docs_jump:
        rep.extend(check_approvals(change))
        acc = change.state.get("accreditation") or {}
        if acc.get("verdict") not in ("approved", "conditional"):
            rep.err("accreditation", "design is not accredited")
        if change.lock_drift():
            rep.err("lock", "design changed after accreditation: " + ", ".join(change.lock_drift()))
        return rep
    if target in ("scrum", "sprint", "retro"):
        rep.extend(check_approvals(change))
    if target == "propose":
        rep.extend(lint_doc(change, "hld.md", HLD_REQUIRED[change.track]))
        rep.extend(check_unknowns(change, "hld.md", strict=False))
    elif target == "accredit":
        rep.extend(design_report(change))
    elif target == "scrum":
        acc = change.state.get("accreditation") or {}
        if acc.get("verdict") not in ("approved", "conditional"):
            rep.err("accreditation", "design is not accredited; run the accredit phase and record a human verdict")
        drift = change.lock_drift()
        if drift:
            rep.err("lock", "design changed after accreditation: " + ", ".join(drift))
    elif target == "sprint":
        brep, _ = check_backlog(change)
        rep.extend(brep)
        problem = plan_approval_problem(change)
        if problem and brep.ok:
            rep.err("plan", problem.replace("<id>", change.id))
        drift = change.lock_drift()
        if drift:
            rep.err("lock", "design changed after accreditation: " + ", ".join(drift))
    elif target == "retro":
        if change.state.get("docs_only"):
            return rep
        brep, b = check_backlog(change)
        rep.errors += brep.errors      # a missing or broken backlog cannot show that the planned work is done
        sprints = change.state.get("sprints", {})
        if b is None or not b.plan:
            rep.err("backlog.md", "no readable sprint plan, so there is nothing to show every sprint was signed off")
        else:
            for n in sorted(b.plan):
                if sprints.get(str(n), {}).get("status") != "signed-off":
                    rep.err("sprints", f"sprint {n} is not signed off"
                            + (f" (it is {sprints[str(n)]['status']})" if str(n) in sprints else ""))
        for n, s in sorted(sprints.items()):
            if s.get("status") in ("active", "interrupted", "reopened") and (b is None or int(n) not in b.plan):
                rep.err("sprints", f"sprint {n} is {s['status']} but no longer in the sprint plan")
        rep.extend(check_removals(change))
        rep.extend(check_system(change, disk=True))

    return rep


def next_step(change: Change) -> str:
    ph = change.phase
    if ph == "ideate":
        return "Converse to shape the HLD (skill: specmaker-ideate), then `phase <id> propose`."
    if ph == "propose":
        return "Draft LLD, delta specs and ADRs (skill: specmaker-propose), then `phase <id> accredit`."
    if ph == "accredit":
        acc = change.state.get("accreditation") or {}
        if acc.get("verdict") == "rejected":
            return "Verdict was rejected: address findings, `amend`, and re-run accredit."
        if acc.get("verdict") in ("approved", "conditional"):
            return "Accredited. Run `phase <id> scrum` (skill: specmaker-scrum)."
        if plan_with_verdict(change) and plan_required(change) and not change.state.get("docs_only"):
            return ("Run fresh-context reviews, draft backlog.md (skill: specmaker-scrum), then get one human verdict "
                    "on the design and the plan: `accredit <id> --verdict ... --with-plan` (skill: specmaker-accredit).")
        return "Run fresh-context reviews and get the human verdict (skill: specmaker-accredit)."
    if ph == "scrum":
        pa = (change.state.get("plan_approvals") or [{}])[-1]
        acc = change.state.get("accreditation") or {}
        if (pa.get("with_accreditation") and pa.get("at") == acc.get("at") and acc.get("verdict") == "approved"
                and change.p("backlog.md").is_file() and not plan_approval_problem(change)):
            return "The plan was approved with the design verdict and is unchanged: `phase <id> sprint` (skill: specmaker-sprint)."
        if plan_required(change) and plan_approval_problem(change):
            return ("Build backlog.md with sprint plan (skill: specmaker-scrum); a person approves it with "
                    "`approve-plan <id>`; then `phase <id> sprint`.")
        return "Build backlog.md with sprint plan (skill: specmaker-scrum), then `phase <id> sprint`."
    reqs = change.state.get("requests", {})
    blockers = [k for k, r in reqs.items() if r.get("status") == "parked" and r.get("blocker")]
    to_apply = [k for k, r in reqs.items() if r.get("status") == "amend"]
    if blockers:
        return f"Triage blocker request(s) {', '.join(sorted(blockers))} now: `impact <id>`, then `cr decide` (skill: specmaker)."
    if to_apply:
        return f"Apply {', '.join(sorted(to_apply))}: optional `rewind`, then `amend <id> --cr {','.join(sorted(to_apply))} --to ideate|propose`."
    if ph == "sprint":
        sprints = change.state.get("sprints", {})
        active = [n for n, s in sprints.items() if s.get("status") == "active"]
        if active:
            return f"Continue sprint {active[0]} (skill: specmaker-sprint); finish with `signoff <id> {active[0]}`."
        parked = sorted(k for k, r in reqs.items() if r.get("status") == "parked")
        if parked:
            return f"Sprint boundary: triage parked requests {', '.join(parked)} together (`cr list`, `cr decide`) before starting the next sprint."
        b = parse_backlog(read(change.p("backlog.md")))[0] if change.p("backlog.md").is_file() else None
        todo = [n for n in sorted(b.plan) if sprints.get(str(n), {}).get("status") != "signed-off"] if b else []
        if todo:
            st = sprints.get(str(todo[0]), {}).get("status")
            return f"Start sprint {todo[0]}{f' (it was {st})' if st else ''}: `sprint-start <id> {todo[0]}` (skill: specmaker-sprint)."
        return "All sprints signed off: `phase <id> retro`."
    if ph == "retro":
        if change.p("retro.md").is_file():
            return "Review `archive <id> --dry-run` with the user, then `archive <id>` (skill: specmaker-retro)."
        return "Write retro.md and merge specs (skill: specmaker-retro), then `archive <id>`."
    return "Archived."


def check_sprint(c: Change, n: int, for_signoff: bool) -> Report:
    rep = Report()
    f = c.sprint_file(n)
    where = c.rel(f)
    if not f.is_file():
        rep.err(where, "missing")
        return rep
    secs = sections(read(f), 2)
    for key in ("goal", "committed", "verification", "sign-off"):
        body = find_section(secs, key)
        if body is None:
            rep.err(where, f"missing section containing '{key}'")
        elif key != "sign-off" and not has_content(body):
            rep.err(where, f"section '{key}' is empty")
    dev = find_section(secs, "deviation")
    if dev and re.search(r"^\s*[-*]\s+\[ \]", strip_comments(dev), re.M):
        rep.err(where, "has unresolved deviations ('- [ ]' under Deviations); resolve or `amend` the design")
    brep, b = check_backlog(c)
    if not b:
        rep.extend(brep)
        return rep
    planned = b.plan.get(n)
    if planned is None:
        rep.err("backlog.md", f"sprint {n} is not in the Sprint Plan")
        return rep
    if for_signoff:
        for sid in planned:
            s = b.stories.get(sid)
            if s and not s.done:
                open_t = [t[0] for t in s.tasks if not t[1]]
                rep.err("backlog.md", f"{sid} has open tasks: {', '.join(open_t)}")
        vf = c.verification_file(n)
        prior = c.state.get("sprints", {}).get(str(n), {}).get("prior_verifications", [])
        if not vf.is_file():
            rep.err(c.rel(vf), "missing fresh-context verification report")
        elif vf.name in prior:
            rep.err(c.rel(vf), "this verification predates the sprint's (re)start; run a new verifier round "
                    "(sprint-NN-verification-r<N>.md)")
        else:
            verdict = verification_verdict(read(vf))
            if not verdict:
                rep.err(c.rel(vf), "needs a 'Verdict: PASS | PASS-WITH-NOTES | FAIL' line")
            elif verdict == "FAIL":
                rep.err(c.rel(vf), "verification verdict is FAIL")
        drift = c.lock_drift()
        if drift:
            rep.err("lock", "design changed after accreditation: " + ", ".join(drift))
        rep.extend(check_boundary(c, n, b))
        rep.extend(check_gates_evidence(c, n))
        rep.extend(check_approvals(c))
    return rep


def deviation_paths(text: str) -> List[str]:
    """Paths declared in '## Deviations' bullets: backticked tokens, or path-like words."""
    out: List[str] = []
    for ln in text.splitlines():
        if not re.match(r"^\s*[-*]\s+", ln):
            continue
        ticks = re.findall(r"`([^`]+)`", ln)
        cand = ticks or re.findall(r"[\w.*?\[\]@+-]+(?:/[\w.*?\[\]@+-]+)+|[\w*?-]+\.[\w]+", ln)
        out += [t.strip() for t in cand if t.strip()]
    return out


def check_boundary(c: Change, n: int, b: Backlog) -> Report:
    """Changed files must be inside the sprint's task file boundary or be declared as deviations."""
    rep = Report()
    base = c.state.get("sprints", {}).get(str(n), {}).get("base_sha")
    if not base:
        rep.warn("boundary", "no git base recorded for this sprint; file boundary not checked")
        return rep
    changed = changed_files(c.ws, base)
    if changed is None:
        rep.warn("boundary", "git diff failed; file boundary not checked")
        return rep
    allowed: List[str] = []
    for sid in b.plan.get(n, []):
        if sid in b.stories:
            allowed += task_paths(b.stories[sid])
    sprint_text = read(c.sprint_file(n)) if c.sprint_file(n).is_file() else ""
    dev = strip_comments(find_section(sections(sprint_text, 2), "deviation") or "")
    declared = deviation_paths(dev)
    for f in changed:
        if not path_allowed(f, allowed) and not path_allowed(f, declared):
            rep.err("boundary", f"{f} changed but is outside the sprint's task files; "
                    f"revert it or record it under '## Deviations' in {c.rel(c.sprint_file(n))}")
    stray = change_unowned(c, changed, True)
    if stray is None:
        rep.err("boundary", f"changed files not checked against the system map: it does not merge with this "
                f"change (`check {c.id} system`)")
    for f in stray or []:
        rep.err("boundary", f"{f} changed but belongs to no component and no shared path in the system map; "
                f"`amend` to add the component, or list the path under 'shared' in specmaker/system.md")
    if stray is not None:
        for key in undeclared_contracts(c, changed):
            rep.err("boundary", f"contract '{key}' changed, but lld.md does not declare it: `amend` the design "
                    f"with '- {key}: compatible' or 'breaking (ADR NNNN)' under Interfaces")
    return rep

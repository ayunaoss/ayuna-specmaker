"""Phase gates, review reports, sprint checks and the next step."""

from __future__ import annotations

import re

from .approvals import FINDING_KINDS, check_approvals
from .backlog import Backlog, check_backlog, parse_backlog, plan_approval_problem, plan_required, plan_with_verdict
from .documents import HLD_REQUIRED, LLD_REQUIRED, check_adrs, check_boundary_paths, lint_doc, list_entry, tidy_path
from .files import OUTPUT_DIRS, changed_files, guarded, path_allowed, path_named, task_paths
from .gates import check_gates_evidence
from .markdown import outline, sections, strip_comments, unclosed
from .specs import check_removals, check_specs
from .system.check import check_system
from .system.contracts import undeclared_contracts
from .system.delta import change_unowned
from .unknowns import check_unknowns
from .util import PHASES, TABLE_RULE_RE, Report, find_section, has_content, read, table_cells
from .workspace import Change


def design_report(change: Change) -> Report:
    rep = Report()
    track = change.track
    if track == "full" or change.p("hld.md").is_file():
        rep.extend(lint_doc(change, "hld.md", HLD_REQUIRED[track]))
        rep.extend(check_unknowns(change, "hld.md", strict=False))
    rep.extend(lint_doc(change, "lld.md", LLD_REQUIRED[track]))
    rep.extend(check_unknowns(change, "lld.md", strict=True))
    rep.extend(check_boundary_paths(change))
    rep.extend(check_specs(change))
    rep.extend(check_adrs(change))
    rep.extend(check_system(change))
    if track == "full" and not change.adrs():
        rep.warn("adrs/", "no ADRs; record framework, data, and deployment decisions unless project.md already settles them")
    return rep


# Minimum review lenses that must have reported (in any round) before a verdict.
REQUIRED_LENSES = {"full": ["consistency", "readiness"], "lite": ["readiness"]}
REVIEW_NAME_RE = re.compile(r"^accredit-r(\d+)-([a-z0-9-]+)\.md$")


def review_lenses(change: Change) -> dict[str, list[int]]:
    """lens -> rounds it reported in, from reviews/accredit-r<N>-<lens>.md."""
    out: dict[str, list[int]] = {}
    d = change.p("reviews")
    if d.is_dir():
        for f in d.glob("accredit-r*-*.md"):
            m = REVIEW_NAME_RE.match(f.name)
            if m:
                out.setdefault(m.group(2), []).append(int(m.group(1)))
    return out


REPORT_VERDICT_RE = re.compile(r"^\s*[-*]\s*Verdict\s*:\s*(PASS-WITH-NOTES|PASS|FAIL)\b", re.MULTILINE | re.IGNORECASE)
REPORT_BLOCKER_RE = re.compile(r"^###\s+(G\d+)\s+\[Blocker\]", re.MULTILINE | re.IGNORECASE)
LEDGER_ENTRY_RE = re.compile(r"^- \*\*(L-\d+)\*\* `([A-Z]+)`[^\n]*?\(re: ([^)]*)\)", re.MULTILINE)
LEDGER_REF_RE = re.compile(r"(?<![\w-])(?:accredit-)?(r\d+-[a-z0-9-]+?)(?:\.md)?#(G\d+)", re.IGNORECASE)


def verification_verdict(text: str) -> str | None:
    """The binding verdict of a verifier report: its last Verdict line (a header line may come first)."""
    found = re.findall(r"^\W*Verdict\W*:\s*(PASS-WITH-NOTES|PASS|FAIL)\b", text, re.MULTILINE | re.IGNORECASE)
    return found[-1].upper() if found else None


def report_complete(text: str) -> bool:
    """A finished review report has its Verdict line and a '## Findings' heading."""
    return bool(REPORT_VERDICT_RE.search(text)) and bool(re.search(r"^##\s+Findings\s*$", text, re.MULTILINE | re.IGNORECASE))


def ledger_refs(change: Change) -> dict[tuple[str, str], list[tuple[str, str]]]:
    """(report file name, G<n>) -> [(ledger entry, kind)], from '(re: <report>#G<n>)' references."""
    out: dict[tuple[str, str], list[tuple[str, str]]] = {}
    f = change.p("ledger.md")
    if f.is_file():
        for m in LEDGER_ENTRY_RE.finditer(read(f)):
            for rm in LEDGER_REF_RE.finditer(m.group(3)):
                out.setdefault(("accredit-" + rm.group(1).lower() + ".md", rm.group(2).upper()), []).append((m.group(1), m.group(2).lower()))
    return out


def check_review_reports(change: Change, verdict: str) -> Report:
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


FINDING_RE = re.compile(r"^###[ \t]+(G\d+)[ \t]+\[(Blocker|Major|Nit)\][ \t]*(.*?)[ \t]*$", re.IGNORECASE)
SEVERITY_RE = re.compile(r"\[[^\w\[\]]*(?:Blocker|Major)[^\w\[\]]*\]", re.IGNORECASE)
# a line that opens with a severity, or with an id and a severity: '- **Major**: x', '| G1 | Major | x |'
LOOSE_FINDING_RE = re.compile(r"^[\W_]*(?:\d+[.)][\W_]*)?(?:G\d+\b[^\w\n]*(?:Blocker|Major)\b|"
                              r"(?:severity\W*)?(?:Blocker|Major)s?(?:\s+findings?)?(?:\*\*|__|\s*[\])}:|\u2013\u2014]|\s+-\s))(.*)$", re.IGNORECASE)
EARLIER_ROUND_RE = re.compile(r"\b(?:round \d+|r\d+)\b", re.IGNORECASE)


def read_findings(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """([(severity, 'G1 <title>')], lines that look like a finding but are not in the report format)."""
    found: list[tuple[str, str]] = []
    odd: list[str] = []
    for ln, fenced, name in outline(text):
        here = name.startswith("findings")
        m = FINDING_RE.match(ln)
        if m and not fenced:
            found.append((m.group(2).lower(), f"{m.group(1).upper()} {m.group(3)}".strip()))
        elif fenced:
            if here and m and m.group(2).lower() != "nit":
                odd.append(ln.strip())
        elif re.match(r"^#{3,}\s", ln):
            if (here and re.match(r"^###\s", ln)) or SEVERITY_RE.search(ln) or re.match(r"^#+\W*G\d+\b", ln):
                odd.append(ln.strip())
        elif here:
            loose = LOOSE_FINDING_RE.match(ln)
            none = loose and re.match(r"[\W_]*(?:none|no|\d+)\b[\W_]*(?:$|(?:Nit|Major|Blocker)s?\b)", loose.group(1) or "", re.IGNORECASE)
            closed = EARLIER_ROUND_RE.search(ln) and re.search(r"\b(?:fixed|resolved|closed)\b", ln, re.IGNORECASE) \
                and not re.search(r"\bnot\b|n't\b|\bstill\b", ln, re.IGNORECASE)
            if (loose or (SEVERITY_RE.search(ln) and re.match(r"^\s*(?:[-*+]\s|\d+[.)]\s|\*|G\d)", ln))) and not none and not closed:
                odd.append(ln.strip())
    return found, odd


def verifier_findings(text: str, severity: str) -> list[str]:
    """'G1 <title>' for each finding of one severity in a verifier report."""
    return [title for sev, title in read_findings(text)[0] if sev == severity]


def conformance_results(text: str) -> list[str]:
    """The Result column of every table under '## Design conformance'."""
    lines = [ln.strip() for ln, fenced, name in outline(text) if name.startswith("design conformance")]
    out: list[str] = []
    for k, st in enumerate(lines):
        header = k + 1 < len(lines) and lines[k + 1].startswith("|") and TABLE_RULE_RE.fullmatch(lines[k + 1])
        if st.startswith("|") and not header and not TABLE_RULE_RE.fullmatch(st):
            out.append(table_cells(st)[-1].strip("*_` ").lower())
    return out


def check_conformance(text: str, where: str, verdict: str | None) -> Report:
    """The verifier must compare the build with the approved design item by item, and a verdict other than FAIL
    must agree with what it found."""
    rep = Report()
    if not any(name.startswith("findings") for _, _, name in outline(text)):
        rep.err(where, "has no '## Findings' section; write 'None above a Nit.' in it when there is nothing to report")
    if unclosed(text):
        rep.err(where, "a code fence or comment is never closed, so findings after it could go unseen; close it")
    odd = read_findings(text)[1]
    if odd:
        rep.err(where, f"cannot read the finding '{odd[0][:80]}'; write it as '### G<n> [Blocker|Major|Nit] <title>'")
    blockers = verifier_findings(text, "blocker")
    if blockers and verdict != "FAIL":
        rep.err(where, f"lists Blocker(s) {', '.join(blockers)} but its verdict is {verdict}; a report with a Blocker is FAIL")
    results = conformance_results(text)
    if not results:
        rep.err(where, "has no '## Design conformance' table comparing the build with the approved design")
    unknown = sorted({r or "(empty)" for r in results if r not in ("match", "differs", "missing", "extra")})
    if unknown:
        rep.err(where, f"Design conformance results must be match, differs, missing or extra (found: {', '.join(unknown)})")
    off = [r for r in results if r in ("differs", "missing", "extra")]
    if off and not blockers and not verifier_findings(text, "major"):
        rep.err(where, f"Design conformance has {len(off)} row(s) that do not match the design, but no Blocker or "
                f"Major finding reports them")
    return rep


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
    if dev and re.search(r"^\s*[-*]\s+\[ \]", strip_comments(dev), re.MULTILINE):
        rep.err(where, "has unresolved deviations ('- [ ]' under Deviations); resolve or `amend` the design")
    if guarded(c) and unclosed(read(c.sprint_file(n))):
        rep.err(where, "a code fence or comment is never closed, so deviations after it could go unseen; close it")
    _, stray, pending = parse_deviations(c, n) if guarded(c) else ([], [], False)
    if pending and not (dev and re.search(r"^\s*[-*]\s+\[ \]", strip_comments(dev), re.MULTILINE)):
        rep.err(where, "has unresolved deviations ('- [ ]' under Deviations); resolve or `amend` the design")
    if stray:
        rep.err(where, f"Deviations has text outside a bullet ('{stray[0][:60]}'); write each deviation as "
                f"'- [x] <path or decision> - <reason>', so that the person signing off sees it")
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
            if guarded(c):
                rep.extend(check_conformance(read(vf), c.rel(vf), verdict))
        drift = c.lock_drift()
        if drift:
            rep.err("lock", "design changed after accreditation: " + ", ".join(drift))
        rep.extend(check_boundary(c, n, b))
        rep.extend(check_gates_evidence(c, n))
        rep.extend(check_approvals(c))
    return rep


NO_DEVIATION_RE = re.compile(r"[*_\s]*(?:none|n/a|no deviations?|-)[*_.\s]*", re.IGNORECASE)


def parse_deviations(c: Change, n: int) -> tuple[list[str], list[str], bool]:
    """(bullets of every Deviations section in the sprint file, each with its wrapped lines; lines in no bullet;
    whether a bullet is still open, '- [ ]')."""
    f = c.sprint_file(n)
    items: list[str] = []
    stray: list[str] = []
    pending = joining = False
    for ln, fenced, name in outline(read(f)) if f.is_file() else []:
        if "deviation" not in name:
            joining = False
            continue
        m = None if fenced else re.match(r"^\s*[-*+]\s+(\[[ xX]\]\s*)?(.*\S)\s*$", ln)
        if m:
            pending |= (m.group(1) or "").startswith("[ ]")
            items.append(m.group(2))
            joining = True
        elif not ln.strip():
            joining = joining and fenced
        elif items and (joining or fenced or ln[0].isspace()):
            items[-1] += " " + ln.strip()
        else:
            stray.append(ln.strip())
    return ([x for x in items if not NO_DEVIATION_RE.fullmatch(x)],
            [x for x in stray if not NO_DEVIATION_RE.fullmatch(x)], pending)


def sprint_deviations(c: Change, n: int) -> list[str]:
    """What the person signing off accepts."""
    return parse_deviations(c, n)[0]


def deviation_paths(text: str) -> list[str]:
    """Paths declared in '## Deviations' bullets: backticked tokens, or path-like words."""
    out: list[str] = []
    for ln in text.splitlines():
        if not re.match(r"^\s*[-*]\s+", ln):
            continue
        ticks = re.findall(r"`([^`]+)`", ln)
        cand = ticks or re.findall(r"[\w.*?\[\]@+-]+(?:/[\w.*?\[\]@+-]+)+|[\w*?-]+\.[\w]+", ln)
        out += [t.strip() for t in cand if t.strip()]
    return out


def deviated_files(c: Change, n: int) -> list[str]:
    """What the sprint's deviations name, less what git would refuse as a path. A name that is no file matches nothing."""
    return [p for x in sprint_deviations(c, n) for p in deviation_paths("- " + x)
            if p[0] not in ":/-" and ".." not in p.split("/")]


def check_boundary(c: Change, n: int, b: Backlog) -> Report:
    """Changed files must be inside the sprint's task file boundary or be declared as deviations."""
    rep = Report()
    base = c.state.get("sprints", {}).get(str(n), {}).get("base_sha")
    if not base:
        rep.warn("boundary", "no git base recorded for this sprint; file boundary not checked")
        return rep
    changed = changed_files(c.ws, base, guarded(c))
    if changed is None:
        rep.warn("boundary", "git diff failed; file boundary not checked")
        return rep
    allowed: list[str] = []
    for sid in b.plan.get(n, []):
        if sid in b.stories:
            allowed += task_paths(b.stories[sid])
    sprint_text = read(c.sprint_file(n)) if c.sprint_file(n).is_file() else ""
    dev = strip_comments(find_section(sections(sprint_text, 2), "deviation") or "")
    declared = deviation_paths(dev)
    if guarded(c):
        items = sprint_deviations(c, n)
        declared = [tidy_path(p) for x in items for p in deviation_paths(f"- {x}") + list_entry(x, judge=False)[0]]
    named = path_named if guarded(c) else path_allowed
    for f in changed:
        if not named(f, allowed) and not named(f, declared):
            rep.err("boundary", f"{f} changed but is outside the sprint's task files; "
                    f"revert it or record it under '## Deviations' in {c.rel(c.sprint_file(n))}"
                    + (" (generated output belongs in .gitignore)" if set(f.split("/")[:-1]) & OUTPUT_DIRS else ""))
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

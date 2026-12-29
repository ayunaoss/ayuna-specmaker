"""One sprint: its file, its tasks, its verifier report, and the files it changed (design 5, 7, 8)."""

from __future__ import annotations

import re

from ..approvals.statement import approved, not_committed
from ..approvals.verify import check_approvals
from ..backlog import Backlog, check_backlog
from ..documents import list_entry, tidy_path
from ..evidence.code import fingerprint
from ..files import OUTPUT_DIRS, path_named, task_paths
from ..gates import check_gates_evidence
from ..git.compare import Code
from ..git.states import Repo
from ..markdown import outline, sections, unclosed
from ..model.record import load_record
from ..needs import unapproved
from ..spikes import spike_mark
from ..system.contracts import undeclared_contracts
from ..system.delta import change_unowned
from ..util import Report, find_section, has_content, read
from ..workspace import Change
from .verifier import check_conformance, code_line, departing, earlier_marks, verification_verdict, verifier_findings

__all__ = ["check_sprint", "departures", "deviated_files", "sprint_deviations", "verifier_findings"]


def check_sprint(c: Change, n: int, repo: Repo | None = None, code: Code | None = None) -> Report:
    """The sprint file, and with the sprint's own `code` everything a signature needs."""
    rep, f = Report(), c.sprint_file(n)
    where = c.rel(f)
    if not f.is_file():
        rep.err(where, "missing")
        return rep
    _check_file(c, n, where, rep)
    brep, b = check_backlog(c)
    if not b or n not in b.plan:
        rep.extend(brep)
        rep.err("backlog.md", f"sprint {n} is not in the Sprint Plan")
        return rep
    if repo is None or code is None:
        return rep
    rep.extend(brep)
    for s in (b.stories[x] for x in b.plan[n] if x in b.stories):
        if not s.done:
            rep.err("backlog.md", f"{s.id} has open tasks: {', '.join(t[0] for t in s.tasks if not t[1])}")
    _check_verifier(c, n, code, rep)
    rep.extend(unapproved(c))
    rep.extend(check_boundary(c, n, b, code))
    rep.extend(check_gates_evidence(c, n, repo))
    rep.extend(check_approvals(c))
    if waiting := not_committed(c):
        rep.err("approvals", f"commit the last decision first ({', '.join(waiting)})")
    return rep


def _check_file(c: Change, n: int, where: str, rep: Report) -> None:
    text = read(c.sprint_file(n))
    secs = sections(text, 2)
    for key in ("goal", "committed", "verification"):
        body = find_section(secs, key)
        if body is None:
            rep.err(where, f"missing section containing '{key}'")
        elif not has_content(body):
            rep.err(where, f"section '{key}' is empty")
    if unclosed(text):
        rep.err(where, "a code fence or comment is never closed, so deviations after it could go unseen; close it")
    _, stray, pending = parse_deviations(c, n)
    if pending:
        rep.err(where, "has unresolved deviations ('- [ ]' under Deviations); resolve or `amend` the design")
    if stray:
        rep.err(where, f"Deviations has text outside a bullet ('{stray[0][:60]}'); write each deviation as "
                f"'- [x] <path or decision> - <reason>', so that the person signing sees it")


def _check_verifier(c: Change, n: int, code: Code, rep: Report) -> None:
    mark = spike_mark(c) if c.kind == "spike" else fingerprint(code)
    vf = c.verification_file(n)
    where = c.rel(vf)
    if not vf.is_file():
        rep.err(where, "missing fresh-context verification report")
        return
    text = read(vf)
    verdict = verification_verdict(text)
    if not verdict:
        rep.err(where, "needs a 'Verdict: PASS | PASS-WITH-NOTES | FAIL' line")
    elif verdict == "FAIL":
        rep.err(where, "verification verdict is FAIL")
    rep.extend(check_conformance(text, where, verdict))
    if code_line(text) != mark:
        rep.err(where, f"needs the line '- Code: {mark}' that `gates` printed for this code"
                + (f"; it is about {code_line(text)}, so the code changed since: run a new verifier round" if code_line(text) else ""))
    blocks = {f"{page}#{b.key}" for page, b in load_record(c).changes}
    for page, key, title in departing(text):
        if f"{page}#{key}" not in blocks:
            rep.err(where, f"'{title}' names the block {page}#{key}, which section 8 of the record doesn't change")
    marks = earlier_marks(text)
    if open_ones := [k for k in (f"{d['page']}#{d['key']}" for d in _earlier(c)) if k not in marks]:
        rep.err(where, f"must say under '## Earlier departures' whether each is open or resolved: {', '.join(open_ones)}")


def _earlier(c: Change) -> list[dict]:
    """Departures that were still open at the last signature of a sprint that stands."""
    gone = {int(n) for n, s in c.state["sprints"].items() if s["status"] == "rewound"}
    said = [s.sprint for _, s in approved(c, "sprint") if s.sprint and s.sprint.n not in gone]
    return [d.model_dump() for d in said[-1].departures] if said else []


def departures(c: Change, n: int) -> list[dict]:
    """Where the code differs from section 8 once this sprint is signed: earlier ones still open, and new ones."""
    vf = c.verification_file(n)
    text = read(vf) if vf.is_file() else ""
    marks, new = earlier_marks(text), [{"page": p, "key": k, "text": t} for p, k, t in departing(text)]
    named = {(d["page"], d["key"]) for d in new}
    return [d for d in _earlier(c) if marks.get(f"{d['page']}#{d['key']}") != "resolved"
            and (d["page"], d["key"]) not in named] + new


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


def check_boundary(c: Change, n: int, b: Backlog, code: Code) -> Report:
    """The sprint's own files must be inside its tasks or declared as deviations."""
    rep, changed = Report(), sorted(code)
    allowed = [p for sid in b.plan.get(n, []) if sid in b.stories for p in task_paths(b.stories[sid])]
    declared = [tidy_path(p) for x in sprint_deviations(c, n) for p in deviation_paths(f"- {x}") + list_entry(x, judge=False)[0]]
    for f in changed:
        if not path_named(f, allowed) and not path_named(f, declared):
            rep.err("boundary", f"{f} changed but is outside the sprint's task files; "
                    f"revert it or record it under '## Deviations' in {c.rel(c.sprint_file(n))}"
                    + (" (generated output belongs in .gitignore)" if set(f.split("/")[:-1]) & OUTPUT_DIRS else ""))
    stray = change_unowned(c, changed, True)
    if stray is None:
        rep.err("boundary", f"changed files not checked against the system map: it does not merge with this "
                f"change (`check {c.id} system`)")
        return rep
    for f in stray:
        rep.err("boundary", f"{f} changed but belongs to no component and no shared path in the system map; "
                f"`amend` to add the component, or list the path under 'Shared paths' in components.md")
    for key in undeclared_contracts(c, changed):
        rep.err("boundary", f"contract '{key}' changed, but the record does not declare it: `amend` the design "
                f"with '- {key}: compatible' or 'breaking (D<n>)' under Contracts in section 7")
    return rep

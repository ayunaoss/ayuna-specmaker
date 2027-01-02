"""One sprint: its file, its tasks, its verifier report, and the files it changed (design 5, 7, 8)."""

from __future__ import annotations

import re
from pathlib import Path

from ..approvals.statement import approved, not_committed
from ..approvals.verify import check_approvals
from ..documents import boundary_paths, list_entry, tidy_path
from ..evidence.code import fingerprint
from ..evidence.gates import check_gates_evidence
from ..files import MANIFEST_RE, OUTPUT_DIRS, path_named, task_paths
from ..git.compare import Code
from ..git.states import Repo
from ..instructions import FOLDER, Inputs, design_files, problem_of
from ..markdown import placed, scan, sections, unclosed
from ..model.backlog import Backlog
from ..model.building import load_record
from ..model.roadmap import ROADMAP_FILE
from ..model.seen import taken_back
from ..model.workspace import Change
from ..needs import unapproved
from ..ready import built_places
from ..spikes import experiment_files, spike_mark
from ..system.carried import check_carried, for_the_verifier
from ..system.contracts import undeclared_contracts
from ..system.delta import change_unowned
from ..util import Report, find_section, has_content, read
from .backlog import check_backlog
from .proof import check_proof, to_prove
from .verifier import (
    check_conformance,
    check_earlier,
    code_line,
    departing,
    earlier_marks,
    verification_verdict,
    verifier_findings,
)

__all__ = ["check_sprint", "check_verifier", "departures", "deviated_files", "sprint_deviations", "verifier_findings"]


def check_sprint(c: Change, n: int, repo: Repo | None = None, code: Code | None = None, verifier: bool = True) -> Report:
    """The sprint file, and with the sprint's own `code` everything a signature needs. `verifier`: with the verifier's report."""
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
    if verifier:
        rep.extend(check_verifier(c, n, code))
    rep.extend(unapproved(c))
    rep.extend(check_boundary(c, n, b, code))
    rep.extend(check_gates_evidence(c, n, repo))
    rep.extend(check_carried(c, built_places(c, b), n == max(b.plan)))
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


def check_verifier(c: Change, n: int, code: Code) -> Report:
    """Can the verifier's last report be signed?"""
    rep = Report()
    mark = code_mark(c, code)
    vf = c.verification_file(n)
    where = c.rel(vf)
    if not vf.is_file():
        rep.err(where, "missing fresh-context verification report")
        return rep
    text = read(vf)
    verdict = verification_verdict(text)
    if not verdict:
        rep.err(where, "needs a 'Verdict: PASS | PASS-WITH-NOTES | FAIL' line")
    elif verdict == "FAIL":
        rep.err(where, "verification verdict is FAIL")
    rep.extend(check_conformance(text, where, verdict))
    for why in taken_back(c, f"{c.run_name(n)}-verification"):
        rep.err("reviews/", why)
    if c.kind != "spike" and (b := check_backlog(c)[1]):
        serious = any(verifier_findings(text, x) for x in ("blocker", "major"))
        rep.extend(check_proof(c, text, where, b, c.state["sprints"][str(n)]["stories"], serious))
    if code_line(text) != mark:
        rep.err(where, f"needs the line '- Code: {mark}' that `gates` printed for this code"
                + (f"; it is about {code_line(text)}, so the code changed since: run a new verifier round" if code_line(text) else ""))
    elif why := problem_of(c.p(f"{FOLDER}/{vf.name}"), for_verifier(c, n, vf.name, mark)):
        rep.err(f"{FOLDER}/{vf.name}", f"{why}: `gates {c.id} {n}` writes the verifier's instructions, and a new verifier uses them")
    blocks = {f"{page}#{b.key}" for page, b in load_record(c).changes}
    for page, key, title in departing(text):
        if f"{page}#{key}" not in blocks:
            rep.err(where, f"'{title}' names the block {page}#{key}, which section 8 of the record doesn't change")
    marks = earlier_marks(text)
    if open_ones := [k for k in (f"{d['page']}#{d['key']}" for d in _earlier(c)) if k not in marks]:
        rep.err(where, f"must say under '## Earlier departures' whether each is open or resolved: {', '.join(open_ones)}")
    if last := last_report(c, n, vf.name):
        rep.extend(check_earlier(text, read(last), where))
    return rep


def last_report(c: Change, n: int, report: str) -> Path | None:
    """The report before this one in the same run of the sprint, if it has a Blocker or Major."""
    m = re.search(r"-r(\d+)\.md$", report)
    k = int(m[1]) - 1 if m else 0
    f = c.p(f"reviews/{c.run_name(n)}-verification{'' if k == 1 else f'-r{k}'}.md")
    return f if k and f.is_file() and any(verifier_findings(read(f), x) for x in ("blocker", "major")) else None


def code_mark(c: Change, code: Code) -> str:
    """Ties a verifier's report to what it looked at."""
    return spike_mark(c) if c.kind == "spike" else fingerprint(code)


def for_verifier(c: Change, n: int, report: str, mark: str) -> Inputs:
    """What the verifier of a sprint gets."""
    here, m = c.dir.relative_to(c.ws.project).as_posix(), re.search(r"-r(\d+)\.md$", report)
    old = [f"reviews/{f.name}" for f in sorted(c.p("reviews").glob("sprint-*-verification*.md"))
           if not f.name.startswith(f"{c.run_name(n)}-verification")] if _earlier(c) else []
    own = [c.rel(c.sprint_file(n)), "backlog.md", f"reviews/{c.run_name(n)}-gates.json", f"reviews/{c.run_name(n)}-trace.md",
           *(c.rel(f) for f in (experiment_files(c) if c.kind == "spike" else ())), *old]
    rows = [(c.ws.design / ROADMAP_FILE).relative_to(c.ws.project).as_posix()] if c.kind == "spike" and (c.ws.design / ROADMAP_FILE).is_file() else []
    b = check_backlog(c)[1] if c.kind != "spike" else None
    scenarios, parts = to_prove(b, c.state["sprints"][str(n)]["stories"]) if b else ([], [])
    return Inputs(change=c.id, who="verifier", mode="VERIFY", track=c.track, spike=c.kind == "spike", round=int(m[1]) if m else 1, report=f"{here}/reviews/{report}",
                  files=[*design_files(c), *rows, *(f"{here}/{x}" for x in own)], ledger=f"{here}/ledger.md" if c.p("ledger.md").is_file() else "",
                  charter=(c.ws.root / "project.md").relative_to(c.ws.project).as_posix(), code=mark, base=c.state["sprints"][str(n)]["base_sha"],
                  earlier=[f"{here}/{c.rel(last)}"] if (last := last_report(c, n, report)) else [],
                  departures=[f"{d['page']}#{d['key']}" for d in _earlier(c)], contracts=for_the_verifier(c, built_places(c)),
                  scenarios=scenarios, parts=parts)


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
    for x, name in placed(read(f)) if f.is_file() else []:
        ln, fenced, shape = x.seen, bool(x.kind), x.shape
        if "deviation" not in name:
            joining = False
            continue
        if shape.entry and shape.marker in "-*+":
            m = re.match(r"\[([ xX])\]\s*(?=\S)", shape.entry)
            pending |= bool(m) and m[1] == " "
            items.append(shape.entry[m.end():] if m else shape.entry)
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
    for ln in (x.shape.entry for x in scan(text) if x.shape.entry):
        ticks = re.findall(r"`([^`]+)`", ln)
        cand = ticks or re.findall(r"[\w.*?\[\]@+-]+(?:/[\w.*?\[\]@+-]+)+|[\w*?-]+\.[\w]+", ln)
        out += [t.strip() for t in cand if t.strip()]
    return out


def deviated_files(c: Change, n: int, b: Backlog, code: Code | None = None) -> list[str]:
    """What the sprint's deviations name, less what git would refuse as a path. With the sprint's own `code` also each
    changed file outside the tasks, however the bullet names it, and no name that looks like code (`Clock.advance(x)`)."""
    tasks = [p for x in b.plan.get(n, []) if x in b.stories for p in task_paths(b.stories[x])]
    return [*(f for f in code or () if not path_named(f, tasks)), *(p for x in sprint_deviations(c, n) for p in deviation_paths("- " + x)
            if p[0] not in ":/-" and ".." not in p.split("/")
            and (code is None or "/" in p or not re.search(r"[\s()=]", p) or any(path_named(f, [p, tidy_path(p)]) for f in code)))]


def outside_files(c: Change, n: int, stories: list, code: Code) -> list[str]:
    """Files of the sprint that no task of these stories names, and no deviation."""
    allowed = [p for s in stories for p in task_paths(s)]
    declared = [tidy_path(p) for x in sprint_deviations(c, n) for p in deviation_paths(f"- {x}") + list_entry(x, judge=False)[0]]
    return [f for f in sorted(code) if not path_named(f, allowed) and f not in declared]         # a pattern declares nothing: who signs must see each file


def check_boundary(c: Change, n: int, b: Backlog, code: Code) -> Report:
    """The sprint's own files must be inside its tasks or declared as deviations."""
    rep, changed = Report(), sorted(code)
    for f in (x for x in changed if MANIFEST_RE.search(x) and not path_named(x, boundary_paths(c))):
        rep.err("boundary", f"{f} says what the project depends on, and the File boundary of the approved design doesn't have it: no deviation covers that. Revert it, "
                f"or a request and `amend` add the dependency to the design")
    for f in outside_files(c, n, [b.stories[x] for x in b.plan.get(n, []) if x in b.stories], code):
        rep.err("boundary", f"{f} changed but is outside the sprint's task files; "
                f"revert it or record it by its own path under '## Deviations' in {c.rel(c.sprint_file(n))}"
                + (" (generated output belongs in .gitignore)" if set(f.split("/")[:-1]) & OUTPUT_DIRS else ""))
    stray = change_unowned(c, changed, True)
    if stray is None:
        rep.err("boundary", f"changed files not checked against the system map: it does not merge with this "
                f"change (`check {c.id} system`)")
        return rep
    for f in stray:
        rep.err("boundary", f"{f} changed but belongs to no component and no shared path in the system map; "
                f"`amend` to add the component, or list the path under '## Shared Paths' in project.md")
    for key in undeclared_contracts(c, changed):
        rep.err("boundary", f"contract '{key}' changed, but the record does not declare it: `amend` the design "
                f"with '- {key}: compatible' or 'breaking (D<n>)' under Contracts in section 7")
    return rep

"""`ask <id> sprint N`: is the work done, proven and as designed? (design 5, 6.1, 7, 8)"""

from __future__ import annotations

import shlex

from ..approvals.statement import Statement, approved, content, point_of, start_of
from ..checks.backlog import check_backlog, regression_due, sprint_load, stories_to_read
from ..checks.lite import check_lite
from ..checks.record import check_links
from ..checks.reviews import agreed_weaker, check_reviews
from ..checks.scanners import dependency_lines, other_lines, security_gaps
from ..checks.sprint import check_sprint, departures, deviated_files, sprint_deviations, verifier_findings
from ..evidence.code import design_edits, fingerprint, kept, sprint_code, uncommitted
from ..evidence.gates import gate_lines, gates_file, read_gates, test_gaps
from ..evidence.trace import write_trace
from ..files import path_named, task_paths
from ..forms import empty_sprint_fields
from ..git.compare import Code, next_start
from ..git.states import Repo
from ..instructions import FOLDER
from ..linked.current import seen
from ..model.backlog import Backlog
from ..model.building import load_record
from ..model.ledger import agreements, stops, words_of
from ..model.parts import answer
from ..model.record import answer_digest, record_file
from ..model.state import CODE
from ..model.workspace import Change
from ..needs import check_row
from ..plan_order import is_human
from ..ready import check_ready, designs_built, files_of
from ..reopening import story_items
from ..requests import delta_req_hashes
from ..rows import roadmap_part, rows_to_sign
from ..sizing import sprint_capacity, stopped_work
from ..specs import check_removals
from ..spikes import check_answer, experiment_files
from ..util import Report, read
from .common import Ask, Prepared
from .design import approve_design, design_evidence, design_part
from .summary import gate_changes, show_design


def _sprint_part(c: Change, n: int, s: dict, b: Backlog, covers: list[str], reads: list[str]) -> dict:
    """What a statement says about a sprint."""
    hashes = delta_req_hashes(c)
    return {"n": n, "run": s["run"], "began": s["began"], "stories": s["stories"], "deviations": sprint_deviations(c, n),
            "code_read": reads,
            "requirements": {r: hashes[r] for r in sorted({sc.rsplit(".", 1)[0] for sc in covers}
                                                          | {x for sid in s["stories"] if sid in b.stories for x in b.stories[sid].removes})
                             if r in hashes},
            "scenarios": outcomes(c, n, covers, "scenarios"), "checks": outcomes(c, n, regression_due(c, b, n), "checks"),
            "answer": answer_digest(read(record_file(c))) if c.kind == "spike" else None, "departures": departures(c, n), "early": s["early"],
            "items": {sid: story_items(c, b.stories[sid]) for sid in s["stories"] if sid in b.stories}}


def prepare_sprint(c: Change, ask: Ask, repo: Repo) -> Prepared:
    n = ask.sprint or 0
    s = c.state["sprints"].get(str(n))
    if c.phase != "sprint" or not s or s["status"] != "active":
        rep = Report()
        rep.err("sprint", f"sprint {n} is not active")
        return Prepared(what=f"sprint {n} of {c.id}", report=rep)
    b = check_backlog(c)[1] or Backlog()
    code = sprint_code(c, repo, s)
    rep = check_sprint(c, n, repo, code)
    rep.extend(check_ready(c, repo, files=code))
    if empty := empty_sprint_fields(c, n):
        rep.err(c.rel(c.sprint_file(n)), f"still empty: {', '.join(empty)}; write `none` where there is nothing to say")
    covers = sorted({sc for sid in s["stories"] if sid in b.stories for sc in b.stories[sid].covers})
    _check_scope(c, n, s, b, covers, rep)
    findings = _check_accepted(c, n, ask, repo, b, s, code, covers, rep)
    if c.kind == "spike":
        _check_spike(c, ask, repo, s, code, rep)
    open_departures = departures(c, n)
    trace = write_trace(c, n, covers) if rep.ok else ""
    lite = c.track == "lite"
    before = [x.sprint for _, x in approved(c) if x.sprint]
    reads = stories_to_read(c, b, n, deviated_files(c, n, b, code))
    part = _sprint_part(c, n, s, b, covers, [label for label, _ in reads])
    parts: dict = {"sprint": part, "code": kept(repo, code), "start": point_of(next_start(repo, start_of(s["began"])))}
    show = _shown(c, ask, repo, s, b, code, findings, open_departures)
    files, weaker = _evidence(c, n), dict[str, str]()
    show += gate_changes(c, gate_lines(c)) if not lite else []
    parts["roadmap"] = roadmap_part(c) if lite else None
    if c.kind == "spike":
        show = [*_shown_answer(c), *(f"accepted as weaker: {x} - {why}" for x, why in ask.names("weaker").items()), *show]
        files += [c.rel(f) for f in experiment_files(c)]
    if lite:
        rep.extend(check_lite(c))
        a = c.state["approval"]
        design = design_part(c, a["early"], ["design", "plan", "appetite"] if not before else ["sprint"])
        design["reviewed"] = list(dict.fromkeys([*(x.version for x in agreements(c)), *design["reviewed"]]))
        parts["design"] = design
        weaker = agreed_weaker(c)
        signed = any(s.design and "design" in s.design.changed and not s.design.wording_only and
                     s.design.amendments == len(c.state["amendments"]) for _, s in approved(c))
        show = [f"agreed in chat on {a['at'][:10]}, and nobody signed it yet. The words that were written down ({a['source']}): {words_of(c, a['source'])}" if a["status"] == "agreed" else
                "the design was approved before" if signed else "the design was agreed in chat, and only changes to it were signed since",
                *show_design(c, {**design, "changed": ["design", "plan", "appetite"]}, weaker), *show]
        files += design_evidence(c)
    show = [seen(c.ws), *show] if c.ws.linked else show
    return Prepared(
        what=f"sprint {n} of {c.id}" + (", and with it the design" if lite else ""), report=rep, show=show, parts=parts, accepted=weaker,
        files=sorted({*files, *([trace] if trace else [])}), to_read=reads, wrong=("code", "design"),
        carry_out=lambda st, name: _sign_sprint(c, st, name),
        rejected=lambda st, _name: [f"sprint {n} stays active: " + (
            "correct the code, run `gates` and the verifier again, then ask again" if st.wrong == "code" else
            f"`amend {c.id} --reason \"...\"` corrects the design; this decision allows it once")])


def _shown(c: Change, ask: Ask, repo: Repo, s: dict, b: Backlog, code: Code, findings: dict[str, str], open_departures: list[dict]) -> list[str]:
    """What the person sees of the build: its size, and everything that isn't as planned."""
    return [f"stories: {', '.join(s['stories'])}", f"changed files: {len(code)}", *(f"your own task, ticked as done: {t[0]} {t[2]}" for sid in s["stories"] if sid in b.stories for t in b.stories[sid].tasks if is_human(t[2])),
            *(f"new in {f}: {ln}" for f, lines in dependency_lines(repo, s, code).items() for ln in lines), *(f"deviation from the plan: {x}" for x in sprint_deviations(c, ask.sprint or 0)),
            *(f"changed, and in no task of the plan: {f}" for f in outside_tasks(s["stories"], b, code)),
            *(f"{kind} ({lid}): {text}" for lid, kind, text in stops(c, s["stories"])),
            *(f"accepted without a passing test: {x} - {why}" for x, why in ask.names("gap").items()),
            *(f"accepted finding: {findings.get(x, x)} - {why}" for x, why in ask.names("finding").items()),
            *(f"accepted, although no file of the story changed: {x} - {why}" for x, why in ask.names("unchanged").items()),
            *(f"differs from the design: {d['page']} {d['key']}: {d['text']}" for d in open_departures),
            *(f"code that was there before this sprint: {f}{'' if x else ' (deleted)'}" for f, x in s["early"].items()),
            *(f"accepted for security: {x} - {why}" for x, why in ask.names("security").items()), *other_lines(c, repo, s, code)]


def outside_tasks(stories: list[str], b: Backlog, code: Code) -> list[str]:
    tasks = [x for sid in stories if sid in b.stories for x in task_paths(b.stories[sid])]
    return [f for f in sorted(code) if not path_named(f, tasks)]


def outcomes(c: Change, n: int, names: list[str], of: str) -> dict[str, str]:
    said = (read_gates(c, n) or {}).get(of, {})
    return {x: said.get(x, "missing") for x in names}


def _check_spike(c: Change, ask: Ask, repo: Repo, sprint: dict, code: Code, rep: Report) -> None:
    """The answer is there, the rows it changes are reviewed, and no product code changed (design 4.5)."""
    if found := sorted({*code, *uncommitted(repo), *design_edits(c, repo, start_of(sprint["began"]))}):
        rep.err("code", f"a spike changes no product code and no page of the design: revert {', '.join(found[:20])}, or commit them after the spike")
    rep.extend(check_answer(c))
    check_links(c.ws, c.id, load_record(c), rep)
    rep.extend(check_row(c))
    if rows_to_sign(c).keys() - {c.feature}:
        rep.extend(check_reviews(c, accepted=tuple(ask.names("weaker"))))
    elif ask.names("weaker"):
        rep.err("--accept", "the answer changes no row of another feature, so nothing is weaker")


def _shown_answer(c: Change) -> list[str]:
    said, evidence = answer(load_record(c))
    return [f"the answer: {said}", *(f"  {ln}" for ln in evidence.splitlines()[:20] if ln.strip())]


def _check_scope(c: Change, n: int, s: dict, b: Backlog, covers: list[str], rep: Report) -> None:
    if b.plan.get(n, []) != s["stories"]:
        rep.err("backlog.md", f"sprint {n} started with {', '.join(s['stories'])}, and the plan now says "
                f"{', '.join(b.plan.get(n, [])) or 'nothing'}: `sprint-start {c.id} {n}` again")
    # never accepted as a gap: leftover tests of removed behaviour are wrong, not missing
    mine = {x for sid in s["stories"] if sid in b.stories for x in b.stories[sid].removes} | {sc.rsplit(".", 1)[0] for sc in covers}
    rep.extend(check_removals(c, only_reqs=mine))
    text = read(c.p("backlog.md")) if c.p("backlog.md").is_file() else ""
    cap = sprint_capacity(c, text)[0]
    if sprint_load(b, n) > cap:
        rep.err("backlog.md", f"sprint {n} holds {sprint_load(b, n)} points, and its capacity is {cap}: "
                f"move the stories added since it started to a later sprint")
    for target, why in stopped_work(s):
        rep.err(target, f"stopped ({why}) and not resumed: the user decides first (`attempt {c.id} {target} --resume \"...\"`)")


def _check_accepted(c: Change, n: int, ask: Ask, repo: Repo, b: Backlog, s: dict, code: Code, covers: list[str], rep: Report) -> dict[str, str]:
    """What a person must accept by name: scenarios without a passing test, open Majors, stories without a change.
    Returns the open Majors by ID."""
    gaps, failed = test_gaps(c, n, covers)
    if c.kind in CODE:
        more, broken = test_gaps(c, n, regression_due(c, b, n), "checks")
        gaps, failed = {**more, **gaps}, [*failed, *(x for x in broken if x not in failed)]
    for sc in failed:
        rep.err("tests", f"{sc} has a failing test; that can't be accepted")
    vf = c.verification_file(n)
    majors = {t.split()[0]: t for t in verifier_findings(read(vf), "major")} if vf.is_file() else {}
    untouched = {}
    for sid in set(s["stories"]) - _signed_before(s) if c.kind in CODE else ():
        paths = task_paths(b.stories[sid]) if sid in b.stories else []
        if not any(path_named(f, paths) for f in code):
            untouched[sid] = "none of its files changed"
        elif left := sorted(x for x, mine in files_of(c, b, sid).items() if x in designs_built(c) and not any(path_named(f, mine) for f in code)):
            untouched[sid] = f"it builds the design of {' and '.join(left)}, and no file there changed"
    for kind, there, say in (("gap", {k: f"its test is {v}" if v == "missing" else "its test was skipped" for k, v in gaps.items()}, "tests"),
                             ("finding", majors, c.rel(vf)), ("unchanged", untouched, "backlog.md"),
                             ("security", security_gaps(c, repo, s, code, rep), "security")):
        given = ask.names(kind)
        for name, why in there.items():
            if name not in given:
                rep.err(say, f"{name}: {why}. Correct it, or the user accepts it: --accept {shlex.quote(f'{kind}:{name}')} \"<reason>\"")
        for name in given.keys() - there.keys():
            rep.err("--accept", f"{kind}:{name} is nothing that is open")
    if ask.names("weaker") and c.kind != "spike":
        rep.err("--accept", "a weaker requirement is accepted when the design is agreed or approved")
    return majors


def _signed_before(sprint: dict) -> set[str]:
    """Stories that were built and signed in an earlier run: they needn't change again. A run that was only
    interrupted, or was taken back, proves nothing."""
    out: set[str] = set()
    for run in sprint["history"]:
        out = set() if run["status"] == "rewound" else out | set(run["stories"]) if run["status"] in ("signed-off", "reopened") else out
    return out


def _evidence(c: Change, n: int) -> list[str]:
    """The sprint file, the gate record, and every verifier report of all its runs with its instructions."""
    out = [c.sprint_file(n), gates_file(c, n)]
    out += sorted(c.p("reviews").glob(f"sprint-{n:02d}-*verification*.md")) + sorted(c.p(FOLDER).glob(f"sprint-{n:02d}-*verification*.md"))
    return [c.rel(f) for f in out if f.is_file()]


def _sign_sprint(c: Change, s: Statement, name: str) -> list[str]:
    assert s.sprint and s.start and s.code is not None
    out = approve_design(c, s, name, with_sprint=True) if s.design else []
    sprint = c.state["sprints"][str(s.sprint.n)]
    sprint.update(status="signed-off", by=s.name, at=s.at, statement=name, carried=[])
    c.state["point"] = s.start.model_dump()
    code = s.model_dump()["code"]
    return [*out, f"sprint {s.sprint.n} is signed: {len(code)} file(s), code {fingerprint_of(code)}"]


def fingerprint_of(code: dict) -> str:
    return fingerprint({f: content(x) for f, x in code.items()})

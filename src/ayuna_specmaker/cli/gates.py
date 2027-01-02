"""Command: gates, which proves a sprint and hands it to the verifier (design 11.3)."""

from __future__ import annotations

import argparse
import json
import re

from ..approvals.statement import not_committed
from ..checks.sprint import check_sprint, check_verifier, code_mark, for_verifier
from ..checks.verifier import code_line, verification_verdict, verifier_findings
from ..evidence.code import all_code, fingerprint, open_repo, sprint_code
from ..evidence.gates import gate_key, gate_plan, gates_file, named_checks, run_gate, test_gaps
from ..evidence.results import check_outcomes, not_ignored, read_results, scenario_outcomes, stamp
from ..evidence.trace import write_trace
from ..forms import empty_sprint_fields
from ..git.compare import Code
from ..git.states import Files, NoComparison, Repo
from ..instructions import prompt, write_instructions
from ..model.parts import is_scenario
from ..model.seen import remember, taken_back
from ..model.workspace import Change, Workspace, append_ledger
from ..ready import check_ready
from ..sizing import MAX_ATTEMPTS, pause_finished, stop_message
from ..specs import delta_scenarios
from ..spikes import spike_mark
from ..steps import plan
from ..util import die, now, read, write_text
from .attempt import count_verifier, finished_stories, note_stop, refuse_if_stopped


def cmd_gates(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    remember(c)
    s = c.state["sprints"].get(str(a.n))
    if not s or s["status"] != "active":
        die(f"sprint {a.n} is not active: `sprint-start {c.id} {a.n}`")
    if waiting := not_committed(c):
        die(f"commit the last decision first: {', '.join(waiting)}")
    todo, notes, _ = gate_plan(c, a.n)
    for note in notes:
        print(f"note: {note}")
    if not todo and c.kind != "spike":
        die("no gates apply: add '## Quality Gates' entries to project.md like: - test: `npm test -- ...` -> `build/results.xml`, "
            "and those of a component under '### <component>' there")
    if gone := taken_back(c, f"{c.run_name(a.n)}-verification"):
        die("; ".join(gone), code=1)
    refuse_if_stopped(c, s, "gates")
    pause_finished(s, finished_stories(c))
    repo = open_repo(ws)
    try:
        disk = repo.files_on_disk()
        own = sprint_code(c, repo, s, disk)
    except NoComparison as e:
        die(f"Git can't tell what this sprint changed: {e}")
    count_verifier(c, s, a.n, code_mark(c, own))
    c.save()                            # the gates can take long, and may be interrupted
    s = c.state["sprints"][str(a.n)]
    rec = _run(c, a.n, repo, disk, fingerprint(own), todo, notes, a.timeout)
    c.log("gates", f"sprint {a.n}: {'PASS' if rec['passed'] else 'FAIL'}")
    stop = note_gate_streaks(c, s, rec["results"])
    c.save()
    failed = _show(rec)
    print(f"{'PASS' if rec['passed'] else 'FAIL'} - recorded in {c.rel(gates_file(c, a.n))}")
    print(f"Code: {rec['own']}")
    if stop:
        print(stop_message(c.id, "gates", stop))
        return 1
    if failed or not rec["passed"]:
        print("correct this and run `gates` again; the verifier comes after a run that passes")
        return 1
    return _hand_over(c, a.n, s, repo, own)


def _run(c: Change, n: int, repo: Repo, disk: Files, own: str, todo: list[dict], notes: list[str], timeout: int) -> dict:
    """Run every gate, and keep what came out of it."""
    results, cases = [], []
    for g in todo:
        r, found = run_one(c.ws, g, timeout)
        results.append(r)
        cases += found
    names = named_checks(c)
    checks = {**scenario_outcomes([x for x in names if is_scenario(x)], cases), **check_outcomes([x for x in names if not is_scenario(x)], cases)}
    rec = {"at": now(), "sprint": n, "run": c.state["sprints"][str(n)]["run"], "commit": repo.commit("HEAD"), "code": fingerprint(all_code(repo, disk)),
           "own": spike_mark(c) if c.kind == "spike" else own, "passed": all(r["exit"] == 0 and not r["problems"] for r in results), "notes": notes,
           "results": results, "scenarios": scenario_outcomes(delta_scenarios(c), cases), "checks": checks}
    gf = gates_file(c, n)
    gf.parent.mkdir(parents=True, exist_ok=True)
    write_text(gf, json.dumps(rec, indent=2) + "\n")
    if fingerprint(all_code(repo, repo.files_on_disk())) != rec["code"]:
        print("note: a gate changed code files, so this run doesn't count for them: look at the changes and run `gates` again")
    return rec


def _show(rec: dict) -> bool:
    """Print the tests that didn't pass. Whether one failed."""
    for sc, outcome in rec["scenarios"].items():
        if outcome == "failed":
            print(f"    {sc}: a test with this ID failed")
    for name, outcome in rec["checks"].items():
        if outcome != "passed":
            print(f"    must keep working, and its test is {outcome}: {name}")
    return "failed" in (*rec["scenarios"].values(), *rec["checks"].values())


def _hand_over(c: Change, n: int, sprint: dict, repo: Repo, code: Code) -> int:
    """The trace, the check of the sprint and the instructions of the verifier."""
    refuse_if_stopped(c, sprint, "verifier")
    b = plan(c)
    covers = sorted({sc for sid in sprint["stories"] if sid in b.stories for sc in b.stories[sid].covers})
    print(f"trace: {write_trace(c, n, covers)}")
    rep = check_sprint(c, n, repo, code, verifier=False)
    rep.extend(check_ready(c, repo, files=code))
    print(rep.render(f"sprint {n}"))
    if not rep.ok:
        print("correct this first, so that the verifier doesn't spend its time on it; then run `gates` again")
        return 1
    for sc, why in test_gaps(c, n, covers)[0].items():
        print(f"gap: {sc}: its test is {why}; write it, or the user accepts it when the sprint is asked (--accept gap:{sc} \"<reason>\")")
    if empty := empty_sprint_fields(c, n):
        print(f"still empty in {c.rel(c.sprint_file(n))}: {', '.join(empty)}; `ask` refuses them empty")
    vf, mark = c.verification_file(n), code_mark(c, code)
    if vf.is_file() and code_line(text := read(vf)) == mark:
        if bad := check_verifier(c, n, code).errors:
            print(f"the last report, {c.rel(vf)}, is about this code, but can't be signed. A new round helps once this is corrected:")
            print("\n".join(f"  {x}" for x in bad))
        elif major := verifier_findings(text, "major"):
            print(f"the last report, {c.rel(vf)}, is about this code, and has a Major: {'; '.join(major)}. If it is corrected without a change of "
                  f"code, a new round confirms it. If the user accepts it instead, `ask` says how, and no new round is needed.")
        else:
            print(f"verifier: {c.rel(vf)} is about this code already ({verification_verdict(text)}); no new round")
            return 0
    if vf.is_file():
        m = re.search(r"-r(\d+)$", vf.stem)
        vf = vf.with_name(f"{c.run_name(n)}-verification-r{int(m[1]) + 1 if m else 2}.md")
    path = write_instructions(c, vf.stem, for_verifier(c, n, vf.name, mark))
    print(f"verifier: one new reviewer -> {c.rel(vf)}, with exactly this prompt:\n  {prompt(c, path)}")
    return 0


def run_one(ws: Workspace, g: dict, timeout: int) -> tuple[dict, list]:
    """(what the record keeps of one gate, the test cases it reported)."""
    folder = ws.project / g["cwd"]
    print(f"--> {gate_key(g)}: {g['cmd']}" + ("" if g["cwd"] == "." else f" (in {g['cwd']})"), flush=True)
    before = stamp(folder, g["results"]) if g["results"] else {}
    code, out = run_gate(g["cmd"], folder, timeout)
    problems, old, cases = [], [], []
    if g["results"]:
        got = read_results(folder, g["results"], before)
        cases, old, problems = got.cases, got.old, [*got.problems, *not_ignored(ws, folder, g["results"])]
    tail = "\n".join(out.strip().splitlines()[-40:])
    print(("    PASS" if code == 0 and not problems else f"    FAIL (exit {code})") + ("\n" + tail if code else ""), flush=True)
    for x in problems:
        print(f"    results: {x}")
    if old:
        print(f"    ignored, older than this run: {', '.join(old[:5])}{' ...' if len(old) > 5 else ''}")
    return {**g, "exit": code, "tail": tail, "problems": problems, "old": old}, cases


def note_gate_streaks(c: Change, sprint: dict, results: list[dict]) -> str | None:
    """Count how often each gate failed in a row. The same gate failing again and again is a repeated failure."""
    work = sprint["work"].setdefault("gates", {})
    was = work.get("stopped")
    for r in results:
        if r["exit"] or r["problems"]:
            append_ledger(c, "attempt", f"gate '{gate_key(r)}' failed (exit {r['exit']})", "gates")
    streaks = work.setdefault("in_a_row", {})
    for r in results:
        key = gate_key(r)
        streaks[key] = 0 if r["exit"] == 0 and not r["problems"] else streaks.get(key, 0) + 1
    worst = max(streaks, key=lambda k: streaks[k], default=None)
    if worst and streaks[worst] >= MAX_ATTEMPTS:
        work["stopped"] = f"gate '{worst}' failed {streaks[worst]} times in a row"
    note_stop(c, "gates", was, work.get("stopped"))
    return work.get("stopped")

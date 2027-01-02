"""Quality gates: which gates a sprint runs, running them, and their evidence."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from ..checks.backlog import regression_due
from ..git.compare import differ
from ..git.states import NoComparison, Repo
from ..model.backlog import Backlog, parse_backlog
from ..model.workspace import Change
from ..spikes import spike_mark
from ..system.charter import SECURITY, Gate, quality_gates
from ..system.contracts import contract_users, contracts_in
from ..system.delta import effective_system
from ..system.map import KIND_PATH, Place, SystemMap, path_problem, place_of, system_dependents
from ..util import Report, read
from .code import all_code, fingerprint, sprint_code
from .results import GAPS


def gate_lines(c: Change) -> list[str]:
    """Every gate as one line, for the statement: whoever signs sees when the bar was moved."""
    m, _ = effective_system(c)
    of = [("project.md", g) for g in quality_gates(c.ws)]
    of += [(p.name, Gate(*g)) for p in _places(m) for g in p.gates] if m else []
    return [f"{where}/{g.name}{' (always)' if g.always else ''}: `{g.cmd}`" + (f" -> `{g.results}`" if g.results else "")
            + (f" ignores `{g.ignores}`" if g.ignores else "") for where, g in of]


def _places(m: SystemMap, names: list[str] | None = None) -> list[Place]:
    """The implementations of these components, or all, by name."""
    return sorted((p for p in m.all_places() if names is None or p.covers.keys() & set(names)), key=lambda p: p.name)


def _runs_in(c: Change, m: SystemMap, p: Place) -> str | None:
    """Where the gates of an implementation run: in its folder; for a file, or with several folders, in the project's root. None: nothing of it is there yet."""
    there = [x for x in p.folders if not path_problem(x) and (c.ws.project / x).exists()]
    if p.named:
        return None if not there else p.folders[0] if len(p.folders) == 1 and (c.ws.project / p.folders[0]).is_dir() else "."
    if KIND_PATH.get(m.comps[p.name].kind) != "folder":
        return "." if p.folders and not path_problem(p.folders[0]) else None
    return p.folders[0] if there and (c.ws.project / p.folders[0]).is_dir() else None


def gate_plan(c: Change, n: int) -> tuple[list[dict], list[str], list[str]]:
    """(the gates sprint n must pass, notes saying why, components in scope that no gate covers).
    Without components, or with one that has no gates of its own: the gates of the project. Otherwise: the gates of every component the sprint's
    changed files touch (and the users of contracts they change), of the components that depend on
    them, and of the tools and scripts that support them. A folder component's gates run inside its folder; a script's, and those of an
    implementation with several folders, from the project root. The project.md gates run as well when a shared path or a file outside every component
    changes, or a component in scope has no gates; those named '<name> (always)' run in every sprint.
    When the scope is unknown (no comparison, or component changes that do not fit the map), every gate runs."""
    gates = quality_gates(c.ws)
    project = [_entry(None, g, ".") for g in gates]
    always = [_entry(None, g, ".") for g in gates if g.always]
    if c.kind == "spike":
        return [], ["a spike changes no product code, so no gate runs"], []
    m, rep = effective_system(c)
    if m is None or len(m.comps) == 1 and not any(p.gates for p in m.all_places()):
        return project, [], []
    scope, notes, why = _scope(m, _changed(c, n) if rep.ok else None, rep.ok)
    plan, bare, skipped = _component_gates(c, m, scope)
    if skipped:
        notes.append(f"skipped (path invalid or not a folder yet): {', '.join(skipped)}")
    if bare:
        why.append(f"no gates of their own: {', '.join(bare)}")
    if why and project:
        notes.append("project.md gates run too: " + "; ".join(why))
        plan = project + plan
    elif always:
        notes.append(f"project.md gates marked (always) run too: {', '.join(g['name'] for g in always)}")
        plan = always + plan
    if named_checks(c):
        every = project + [_entry(p.name, Gate(*g), cwd) for p in _places(m) if (cwd := _runs_in(c, m, p)) for g in p.gates]
        if more := [g for g in every if g["results"] and g not in plan and (c.ws.project / g["cwd"]).is_dir()]:
            notes.append(f"section 2 names what must keep working, so every gate with results runs: {', '.join(map(gate_key, more))}")
            plan = plan + more
    uncovered = [] if any(g["name"] != SECURITY for g in project) else bare
    if uncovered:
        notes.append(f"no gate covers: {', '.join(uncovered)} (project.md lists no other Quality Gate than {SECURITY})")
    return plan, notes, uncovered


def _scope(m: SystemMap, changed: list[str] | None, fits: bool) -> tuple[list[str], list[str], list[str]]:
    """(components whose gates run, notes, why the gates of project.md run too)."""
    if changed is None:
        said = "Git can't tell what this sprint changed" if fits else "the system map does not merge with this change"
        return sorted(m.comps), [f"scope unknown ({said}): running every gate"], ["scope unknown"]
    touched: set = set()
    whole: list[str] = []
    for f in changed:
        p = place_of(f, m)
        if p is None:
            whole.append(f)
        else:
            touched |= p.covers.keys() & m.comps.keys()
    for key in contracts_in(changed, m):
        touched |= set(contract_users(m, key))
    deps, sup = system_dependents(m, touched)
    scope, why = sorted(touched | set(deps) | set(sup)), []
    if whole:
        why.append(f"{whole[0]} is shared or in no component" + (f" (+{len(whole) - 1} more)" if len(whole) > 1 else ""))
    if not scope and not whole:
        why.append("no component changed")
    return scope, [f"components in scope: {', '.join(scope) or 'none'}"], why


def _component_gates(c: Change, m: SystemMap, scope: list[str]) -> tuple[list[dict], list[str], list[str]]:
    """(the gates of these components, those without any, those that can't be run yet)."""
    plan: list[dict] = []
    bare: list[str] = []
    skipped: list[str] = []
    for p in _places(m, scope):
        cwd = _runs_in(c, m, p)
        if cwd is None:
            skipped.append(p.name)
            continue
        plan += [_entry(p.name, Gate(*g), cwd) for g in p.gates]
        if not p.gates:
            bare.append(p.name)
    return plan, bare, skipped


def named_checks(c: Change) -> list[str]:
    """Everything that section 2, or a story that repairs something, names as a check."""
    f = c.p("backlog.md")
    b = parse_backlog(read(f))[0] if f.is_file() else Backlog()
    return regression_due(c, b, max(b.plan, default=0))


def _entry(component: str | None, g: Gate, cwd: str) -> dict:
    return {"component": component, "name": g.name, "cmd": g.cmd, "results": g.results, "cwd": cwd}


def gate_key(g: dict) -> str:
    return f"{g['component']}/{g['name']}" if g.get("component") else g["name"]


def _changed(c: Change, n: int) -> list[str] | None:
    """What the sprint changed: its own files, and everything since it started, which also shows what it undid."""
    sprint = c.state["sprints"].get(str(n))
    if not sprint:
        return None
    try:
        repo = Repo(c.ws)
        disk = repo.files_on_disk()
        return sorted({*sprint_code(c, repo, sprint, disk), *differ(repo, disk, repo.files(sprint["base_sha"]))})
    except NoComparison:
        return None


def gates_file(c: Change, n: int) -> Path:
    return c.p(f"reviews/{c.run_name(n)}-gates.json")


def read_gates(c: Change, n: int) -> dict | None:
    """The gate record of the sprint's current run, or None when there is none that can be read."""
    f = gates_file(c, n)
    try:
        rec = json.loads(read(f)) if f.is_file() else None
    except (ValueError, OSError):
        return None
    needs = {"code": str, "own": str, "passed": bool, "results": list, "scenarios": dict, "checks": dict}
    return rec if isinstance(rec, dict) and all(isinstance(rec.get(k), t) for k, t in needs.items()) else None


def test_gaps(c: Change, n: int, ids: list[str], of: str = "scenarios") -> tuple[dict[str, str], list[str]]:
    """(scenarios or, `of` checks, names whose tests are missing or were skipped, those that failed). Only the first
    can be accepted."""
    said = (read_gates(c, n) or {}).get(of, {})
    return ({i: said.get(i, "missing") for i in ids if said.get(i, "missing") in GAPS},
            [i for i in ids if said.get(i) == "failed"])


def check_gates_evidence(c: Change, n: int, repo: Repo) -> Report:
    rep = Report()
    if c.kind == "spike":
        if (read_gates(c, n) or {}).get("own") != spike_mark(c):
            rep.err("gates", f"the record, the answer or the experiment changed since, or `gates {c.id} {n}` never ran: run it, then the verifier")
        return rep
    plan, _, uncovered = gate_plan(c, n)
    again = f"run `specmaker gates {c.id} {n}`"
    if uncovered:
        rep.warn("gates", f"no gate covers {', '.join(uncovered)}: give them gates under '### <component>' or '### <implementation>', "
                 f"or add '## Quality Gates' to project.md")
    if not plan:
        rep.warn("gates", "no gates apply (project.md lists no '## Quality Gates' and the components in scope "
                 "have none); sign-off has no machine evidence")
        return rep
    rec = read_gates(c, n)
    if not rec:
        rep.err("gates", f"no gate run that can be read is recorded in {gates_file(c, n).name}; {again}")
        return rep
    if not rec["passed"]:
        failed = [gate_key(g) for g in rec["results"] if g.get("exit") != 0 or g.get("problems")]
        rep.err("gates", "last gate run failed: " + ", ".join(failed))
    if rec["code"] != fingerprint(all_code(repo, repo.files_on_disk())):
        rep.err("gates", f"the code changed since the gates ran; {again} on the code being signed")
    ran = {(g.get("component"), g.get("name")): (g.get("cmd"), g.get("results")) for g in rec["results"]}
    for g in plan:
        key, want = (g["component"], g["name"]), (g["cmd"], g["results"])
        if key not in ran:
            rep.err("gates", f"gate '{gate_key(g)}' was not run")
        elif ran[key] != want:
            rep.err("gates", f"gate '{gate_key(g)}' ran `{ran[key][0]}` but is now `{g['cmd']}`, or its results file changed; {again}")
    return rep


def run_gate(cmd: str, cwd: Path, timeout: int) -> tuple[int, str]:
    if not cwd.is_dir():
        return 127, f"folder {cwd} does not exist"
    proc = subprocess.Popen(cmd, shell=True, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors="replace", start_new_session=(os.name == "posix"))
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            import signal
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
        else:
            proc.kill()
        partial, _ = proc.communicate()
        return 124, f"timed out after {timeout}s\n" + (partial or "")

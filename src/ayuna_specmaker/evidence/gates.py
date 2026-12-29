"""Quality gates: which gates a sprint runs, running them, and their evidence."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import NamedTuple

from ..checks.backlog import regression_due
from ..git.compare import differ
from ..git.states import NoComparison, Repo
from ..markdown import OPEN_BLOCK, sections, unclosed
from ..model.backlog import Backlog, parse_backlog
from ..model.workspace import Change, Workspace
from ..spikes import spike_mark
from ..system.contracts import contract_users, contracts_in
from ..system.delta import effective_system
from ..system.map import KIND_PATH, SystemMap, owner_of, path_problem, system_dependents
from ..util import Report, die, find_section, read
from .code import all_code, fingerprint, sprint_code
from .results import GAPS, gate_command

PROJECT_GATE_RE = re.compile(r"^\s*[-*]\s+\**([A-Za-z][\w .-]*?)\**(\s*\(always\))?\s*:\s*(`.*`)\s*$", re.IGNORECASE)


class Gate(NamedTuple):
    name: str
    cmd: str
    results: str        # its JUnit XML results, a path or glob inside the folder where it runs; "" for none
    always: bool = False
    ignores: str = ""   # the scanner's own file with the weaknesses that are tolerated


SECURITY = "security"
IGNORES_RE = re.compile(r"(`.*`)\s+ignores\s+`([^`]+)`$", re.IGNORECASE)


def quality_gates(ws: Workspace) -> list[Gate]:
    """The Quality Gates of project.md. A gate named '<name> (always)' runs in every
    sprint even with a system map: a whole-repo check such as a dependency guard."""
    pm = ws.root / "project.md"
    if not pm.is_file():
        return []
    text = read(pm)
    if never := unclosed(text):
        die(f"project.md line {never}: {OPEN_BLOCK}, so a Quality Gate could be missed; repair it first")
    out = []
    for ln in (find_section(sections(text, 2), "quality gates") or "").splitlines():
        if m := PROJECT_GATE_RE.match(ln):
            name, tail = m.group(1).strip(), IGNORES_RE.fullmatch(m.group(3).strip())
            ignores, secure = tail[2].strip().removeprefix("./") if tail else "", name.lower() == SECURITY
            if ignores and (not secure or path_problem(ignores)):
                die(f"project.md: '{ln.strip()[:80]}': " + (path_problem(ignores) if secure else "only the gate `security` names an ignore file"))
            if not (g := gate_command(tail[1] if tail else m.group(3))):
                die(f"project.md: can't read the gate '{ln.strip()[:80]}'; write - name: `command` -> `results.xml`, "
                    f"or without the arrow")
            out.append(Gate(name, *g, bool(m.group(2)) or secure, ignores))
    return out


def security_gate(ws: Workspace) -> Gate | None:
    return next((g for g in quality_gates(ws) if g.name.lower() == SECURITY), None)


def gate_lines(c: Change) -> list[str]:
    """Every gate as one line, for the statement: whoever signs sees when the bar was moved."""
    m, _ = effective_system(c)
    of = [("project.md", g) for g in quality_gates(c.ws)]
    of += [(name, Gate(*g)) for name, comp in sorted(m.comps.items()) for g in comp.gates] if m else []
    return [f"{where}/{g.name}{' (always)' if g.always else ''}: `{g.cmd}`" + (f" -> `{g.results}`" if g.results else "")
            + (f" ignores `{g.ignores}`" if g.ignores else "") for where, g in of]


def gate_plan(c: Change, n: int) -> tuple[list[dict], list[str], list[str]]:
    """(the gates sprint n must pass, notes saying why, components in scope that no gate covers).
    Without a system map: the project.md gates. With one: the gates of every component the sprint's
    changed files touch (and the users of contracts they change), of the components that depend on
    them, and of the tools and scripts that support them. A folder component's gates run inside its folder; a script's from the project
    root. The project.md gates run as well when a shared path or a file outside every component
    changes, or a component in scope has no gates; those named '<name> (always)' run in every sprint.
    When the scope is unknown (no comparison, or component changes that do not fit the map), every gate runs."""
    gates = quality_gates(c.ws)
    project = [_entry(None, g, ".") for g in gates]
    always = [_entry(None, g, ".") for g in gates if g.always]
    if c.kind == "spike":
        return [], ["a spike changes no product code, so no gate runs"], []
    m, rep = effective_system(c)
    if m is None:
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
        every = project + [_entry(name, Gate(*g), comp.path if KIND_PATH.get(comp.kind) == "folder" else ".")
                           for name, comp in sorted(m.comps.items()) if not path_problem(comp.path) for g in comp.gates]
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
        o = owner_of(f, m)
        if o is None or o == "shared":
            whole.append(f)
        else:
            touched.add(o)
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
    for name in scope:
        comp = m.comps[name]
        folder = KIND_PATH.get(comp.kind) == "folder"
        if path_problem(comp.path) or (folder and not (c.ws.project / comp.path).is_dir()):
            skipped.append(name)
            continue
        plan += [_entry(name, Gate(*g), comp.path if folder else ".") for g in comp.gates]
        if not comp.gates:
            bare.append(name)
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
        rep.warn("gates", f"no gate covers {', '.join(uncovered)}: give them '- Gates:' in the system map, "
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

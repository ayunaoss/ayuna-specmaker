"""Quality gates: which gates a sprint runs, running them, and their evidence."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from .files import changed_files, guarded, skip_path
from .markdown import OPEN_BLOCK, sections, unclosed
from .system.contracts import contract_users, contracts_in
from .system.delta import effective_system
from .system.map import KIND_PATH, owner_of, path_problem, system_dependents
from .util import Report, die, find_section, read
from .workspace import Change, Workspace, git, git_z

PROJECT_GATE_RE = re.compile(r"^\s*[-*]\s+\**([A-Za-z][\w .-]*?)\**(\s*\(always\))?\s*:\s*`([^`]+)`\s*$", re.IGNORECASE)


def quality_gates(ws: Workspace) -> list[tuple[str, str, bool]]:
    """project.md Quality Gates as (name, command, always). A gate named '<name> (always)' runs in every
    sprint even with a system map: a whole-repo check such as a dependency guard."""
    pm = ws.root / "project.md"
    if not pm.is_file():
        return []
    text = read(pm)
    if never := unclosed(text):
        die(f"project.md line {never}: {OPEN_BLOCK}, so a Quality Gate could be missed; repair it first")
    body = find_section(sections(text, 2), "quality gates") or ""
    return [(m.group(1).strip(), m.group(3).strip(), bool(m.group(2)))
            for ln in body.splitlines() if (m := PROJECT_GATE_RE.match(ln))]


def gate_plan(c: Change, n: int) -> tuple[list[dict], list[str], list[str]]:
    """(the gates sprint n must pass, notes saying why, components in scope that no gate covers).
    Without a system map: the project.md gates. With one: the gates of every component the sprint's
    changed files touch (and the users of contracts they change), of the components that depend on
    them, and of the tools and scripts that support them. A folder component's gates run inside its folder; a script's from the project
    root. The project.md gates run as well when a shared path or a file outside every component
    changes, or a component in scope has no gates; those named '<name> (always)' run in every sprint.
    When the scope is unknown (no git base, or component changes that do not fit the map), every gate runs."""
    gates = quality_gates(c.ws)
    project = [{"component": None, "name": g, "cmd": cmd, "cwd": "."} for g, cmd, _ in gates]
    always = [{"component": None, "name": g, "cmd": cmd, "cwd": "."} for g, cmd, every in gates if every]
    m, rep = effective_system(c)
    if m is None:
        return project, [], []
    base = c.state.get("sprints", {}).get(str(n), {}).get("base_sha")
    changed = changed_files(c.ws, base, guarded(c)) if base and rep.ok else None
    why: list[str] = []
    if changed is None:
        scope = sorted(m.comps)
        notes = ["scope unknown (" + ("the system map does not merge with this change" if not rep.ok
                 else "no git base for this sprint") + "): running every gate"]
        why.append("scope unknown")
    else:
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
        scope = sorted(touched | set(deps) | set(sup))
        notes = [f"components in scope: {', '.join(scope) or 'none'}"]
        if whole:
            why.append(f"{whole[0]} is shared or in no component"
                       + (f" (+{len(whole) - 1} more)" if len(whole) > 1 else ""))
        if not scope and not whole:
            why.append("no component changed")
    plan: list[dict] = []
    bare: list[str] = []
    skipped: list[str] = []
    for name in scope:
        comp = m.comps[name]
        folder = KIND_PATH.get(comp.kind) == "folder"
        if path_problem(comp.path) or (folder and not (c.ws.project / comp.path).is_dir()):
            skipped.append(name)
            continue
        plan += [{"component": name, "name": g, "cmd": cmd, "cwd": comp.path if folder else "."}
                 for g, cmd in comp.gates]
        if not comp.gates:
            bare.append(name)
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
    uncovered = [] if project else bare
    if uncovered:
        notes.append(f"no gate covers: {', '.join(uncovered)} (project.md lists no Quality Gates)")
    return plan, notes, uncovered


def gate_key(g: dict) -> str:
    return f"{g['component']}/{g['name']}" if g.get("component") else g["name"]


def gates_file(c: Change, n: int) -> Path:
    return c.p(f"reviews/sprint-{n:02d}-gates.json")


def check_gates_evidence(c: Change, n: int) -> Report:
    rep = Report()
    plan, _, uncovered = gate_plan(c, n)
    if uncovered:
        rep.warn("gates", f"no gate covers {', '.join(uncovered)}: give them '- Gates:' in the system map, "
                 f"or add '## Quality Gates' to project.md")
    if not plan:
        rep.warn("gates", "no gates apply (project.md lists no '## Quality Gates' and the components in scope "
                 "have none); sign-off has no machine evidence")
        return rep
    gf = gates_file(c, n)
    if not gf.is_file():
        rep.err("gates", f"no gate run recorded; run `specmaker gates {c.id} {n}`")
        return rep
    try:
        rec = json.loads(read(gf))
        if not isinstance(rec, dict):
            raise TypeError("not an object")
    except (TypeError, ValueError, OSError) as e:
        rep.err("gates", f"the gate record {gf.name} is unreadable ({e}); run `specmaker gates {c.id} {n}` again")
        return rep
    run = c.state.get("sprints", {}).get(str(n), {}).get("run")
    if run and rec.get("run") != run:
        rep.err("gates", f"the recorded gate run predates this sprint's (re)start; run `specmaker gates {c.id} {n}` again")
    if not rec.get("passed"):
        failed = [gate_key(g) for g in rec.get("results", []) if g.get("exit") != 0]
        rep.err("gates", "last gate run failed: " + ", ".join(failed))
    renames = ["--no-renames"] if guarded(c) else []
    head = git(c.ws, "rev-parse", "HEAD")
    if head and not rec.get("sha"):
        rep.err("gates", "the recorded gate run has no commit (it ran before the first commit); run gates again")
    elif head and rec.get("sha") != head:
        between = git_z(c.ws, "diff", "--name-only", *renames, "-z", "--relative", rec["sha"], "HEAD")
        code_changes = [f for f in (between or ["?"]) if not skip_path(f, c.ws, guarded(c))]
        if code_changes:
            rep.err("gates", f"gates ran at {str(rec.get('sha'))[:10]} but code changed since "
                    f"({', '.join(code_changes[:5])}); re-run gates on the code being signed off")
    if rec.get("dirty"):
        rep.warn("gates", "gates ran on a working tree with uncommitted changes; commit before sign-off for a reproducible record")
    if head:
        uncommitted = [f for f in (git_z(c.ws, "diff", "--name-only", *renames, "-z", "--relative", "HEAD") or [])
                       + (git_z(c.ws, "ls-files", "--others", "--exclude-standard", "-z") or [])
                       if not skip_path(f, c.ws, guarded(c))]
        if uncommitted:
            rep.err("gates", f"code has uncommitted changes the gates never saw ({', '.join(sorted(set(uncommitted))[:5])}); "
                    f"commit, then run gates again")
    ran = {(g.get("component"), g["name"]): g.get("cmd") for g in rec.get("results", [])}
    for g in plan:
        key = (g["component"], g["name"])
        if key not in ran:
            rep.err("gates", f"gate '{gate_key(g)}' was not run")
        elif ran[key] != g["cmd"]:
            rep.err("gates", f"gate '{gate_key(g)}' ran `{ran[key]}` but is now `{g['cmd']}`; run gates again")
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

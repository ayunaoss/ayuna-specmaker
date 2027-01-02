"""Installation, workspace and reviewer isolation checks, and the instruction-file block."""

from __future__ import annotations

import shutil
import sys

from ..approvals.keys import on_hardware
from ..approvals.mode import project_mode
from ..approvals.signers import (
    MIN_OPENSSH,
    has_no_passphrase,
    openssh_version,
    parse_signers,
    signers_file,
    signing_key,
    writable_by_me,
)
from ..checks.master import check_master, unknown_records
from ..linked.current import check_current, seen
from ..linked.trust import check_copy
from ..markdown import OPEN_BLOCK, unclosed
from ..model.master import load_master
from ..model.oldrecords import check_old, never_built
from ..model.roadmap import ROADMAP_FILE, check_roadmap, living_roadmap, roadmap_progress
from ..model.shown import on_disk
from ..model.workspace import Workspace, git
from ..system.charter import component_gates, quality_gates, security_gate
from ..system.check import check_living_system
from ..system.order import components
from ..system.page import has_components, living_system
from ..system.places import read_places
from ..system.repositories import own_problem, own_repository
from ..util import DEFAULT_ROOT, VERSION, read
from .copies import old_copies
from .files import plan_files
from .hosts import CONVENTION
from .isolation import isolation_rows
from .line import LINE, NAMES, OLDER, number, older_workspace, recorded_line, recorded_tools, wrong_line
from .link import link_problem
from .site import site_problem

Row = tuple[str, str, str]          # status (PASS, WARN or FAIL), area, message


def doctor_checks(ws: Workspace) -> list[Row]:
    rows = _programs(ws) + _copies(ws)
    if not (ws.root / "project.md").is_file():
        return [*rows, ("WARN", "workspace", f"no {DEFAULT_ROOT}/project.md here: a person runs `specmaker init --tools ...` in the project root"), *isolation_rows(ws)]
    rows.append(("PASS", "workspace", f"{ws.root.relative_to(ws.project)}/"))
    if never := unclosed(read(ws.root / "project.md")):
        rows.append(("FAIL", "project", f"project.md line {never}: {OPEN_BLOCK}; `gates` stops until it is repaired"))
    for part in (_setup, _approvals, _design, _roadmap, _gates, isolation_rows):
        rows += part(ws)
    return rows


def _programs(ws: Workspace) -> list[Row]:
    rows: list[Row] = []
    add = rows.append
    add(("PASS", "python", f"{sys.version.split()[0]}"))
    v = openssh_version()
    if v and v >= MIN_OPENSSH:
        add(("PASS", "openssh", ".".join(map(str, v))))
    else:
        add(("FAIL", "openssh", (f"{'.'.join(map(str, v)) if v else 'not found'}: need {MIN_OPENSSH[0]}.{MIN_OPENSSH[1]}+ "
             f"(openssh-client on Linux/WSL2)")))
    add(("FAIL", "git", "not found: specmaker needs it to tell what changed") if not shutil.which("git") else
        ("PASS", "git", "found") if git(ws, "rev-parse", "--show-toplevel") else
        ("FAIL", "git", "this folder is in no Git repository, and specmaker needs one to tell what changed: `git init`"))
    add(("PASS", "command", f"specmaker {VERSION}, from the package ayuna-specmaker. `uvx specmaker` would run another project"))
    return rows


def _setup(ws: Workspace) -> list[Row]:
    """The version line, and what `init` and `update` write for the tools."""
    rows: list[Row] = []
    line, tools = recorded_line(ws), recorded_tools(ws)
    why = OLDER if older_workspace(ws) else wrong_line(ws) or link_problem(ws)
    rows.append(("FAIL", "version line", why) if why else ("PASS", "version line", f"{line}, and this is specmaker {VERSION}"))
    if line == LINE:
        rows.append(("FAIL", "repository", why) if (why := own_problem(ws)) else ("PASS", "repository", own_repository(ws)))
    if line and number(line) > number(LINE):
        return rows                 # only the newer program knows what its files must look like
    if not tools:
        return [*rows, ("WARN", "tools", "project.md names none, so no skill, block or command rule is set up: `specmaker init --tools ...`")]
    plan = plan_files(ws, tools, project_mode(ws))
    for e in plan.edits:
        name = e.path.relative_to(ws.project).as_posix()
        said = "differs from what this version writes" if e.theirs or e.path.exists() else "is missing"
        rows.append(("WARN", "tools", f"{name} ({e.what}) {said}: a person runs `specmaker update`"))
    rows += [("WARN", "tools", x) for x in plan.notes if x.startswith((".", "AGENTS", "CLAUDE", "opencode"))]
    if not any(x[1] == "tools" for x in rows):
        rows.append(("PASS", "tools", "the skill, the blocks and the command rules are up to date for " + ", ".join(NAMES[t] for t in tools)))
    if "antigravity" in tools:
        rows.append(("WARN", "tools", "Antigravity keeps its command rules in your own settings, which can't be checked here: `specmaker init` prints them"))
    return rows


def _copies(ws: Workspace) -> list[Row]:
    return [("WARN", "copies", f"{x}: an old copy, which an agent may load instead; remove it") for x in old_copies(ws.project)]


def _approvals(ws: Workspace) -> list[Row]:
    rows: list[Row] = []
    add = rows.append
    mode = project_mode(ws)
    if mode == "signed":
        sf = signers_file()
        principals = parse_signers(sf) if sf and sf.is_file() else []
        if not principals:
            add(("FAIL", "approvals", "decisions are signed, but no approver is registered: `approvers add`"))
        else:
            if nameless := [x.id for x in principals if not x.name]:
                add(("WARN", "approvals", f"no display name: {', '.join(nameless)}; they can't sign before `approvers add --name` gives one"))
            key = signing_key()
            if key and not on_hardware(key) and has_no_passphrase(key):
                add(("WARN", "approvals", f"{key} has no passphrase: whatever runs as you can sign with it, an agent too"))
            if len({x.id for x in principals}) > 1:
                add(("WARN", "team", f"several approvers: {CONVENTION}"))
            w = writable_by_me(sf)  # type: ignore[arg-type]
            add(("WARN" if w else "PASS", "approvals", f"signed; {len(principals)} approver(s) in {sf}"
                 + (" (user-writable: an agent running as you could add a key; `approvers check`)" if w else "")))
    else:
        add(("WARN", "approvals", "decisions are unsigned: for trials only, because nothing proves who took them"))
    return rows


def _design(ws: Workspace) -> list[Row]:
    rows: list[Row] = []
    add = rows.append
    if ws.linked:
        return _linked(ws)
    drep = check_master(ws)
    drep.extend(check_old(ws))
    drep.extend(unknown_records(ws))
    add(("PASS", "design", "docs/design/ is in order") if drep.ok else
        ("FAIL", "design", f"docs/design/: {len(drep.errors)} error(s), first: {drep.errors[0]} (`design --lint`)"))
    rows += [("WARN", "website", x) for x in site_problem(ws, load_master(ws).pages)]
    if left := never_built(ws):
        said = f"old record(s) never built: {', '.join(left)}; drop each (`archive <id> --dropped \"<reason>\"`) "
        add(("WARN", "design", said + "or start it again (`new <id> --again`)"))
    if has_components(load_master(ws).pages):
        srep = check_living_system(ws)
        n = len(living_system(ws)[0].comps)  # type: ignore[union-attr]
        add(("PASS", "system", f"{n} component(s)") if srep.ok else
            ("FAIL", "system", f"{len(srep.errors)} error(s), first: {srep.errors[0].split(": ", 1)[-1]} (`design --lint`)"))
        for w in srep.warnings[:3]:
            add(("WARN", "system", w))
    else:
        add(("PASS", "system", "no component is described yet (`guide system-map`)"))
    return rows


def _linked(ws: Workspace) -> list[Row]:
    """The copy of a design in another repository, and whether it is current."""
    rep = check_copy(ws)
    rows: list[Row] = [("PASS", "design", f"the copy of the design of '{ws.design_project}' is in order") if rep.ok else
                       ("FAIL", "design", f"{len(rep.errors)} error(s), first: {rep.errors[0]}")]
    rows += [("WARN", "design", w) for w in rep.warnings[:3]]
    if rep.ok:
        now = check_current(ws)
        rows.append(("PASS", "design", seen(ws)) if now.ok else ("WARN", "design", now.errors[0].split(": ", 1)[-1]))
    return rows


def _roadmap(ws: Workspace) -> list[Row]:
    rows: list[Row] = []
    add = rows.append
    if (ws.design / ROADMAP_FILE).is_file():
        rrep = check_roadmap(ws)
        cur = next((p["name"] for p in roadmap_progress(ws, living_roadmap(ws)[0]) if p["current"]), "none")
        add(("PASS", "roadmap", f"{ROADMAP_FILE}: current milestone {cur}") if rrep.ok else
            ("FAIL", "roadmap", (f"{ROADMAP_FILE}: {len(rrep.errors)} error(s), first: "
             f"{rrep.errors[0].split(': ', 1)[-1]} (`roadmap --lint`)")))
        for w in rrep.warnings[:3]:
            add(("WARN", "roadmap", w))
    return rows


def _gates(ws: Workspace) -> list[Row]:
    rows: list[Row] = []
    add = rows.append
    pm = read(ws.root / "project.md")
    pages = on_disk(ws).pages
    names, places = components(pages), read_places(pages)
    if names and all((at := [p.project for p in places if x in p.covers]) and ws.name not in at for x in names):
        return [("PASS", "quality gates", "none needed here: every component is built in another project")]
    if "replace with your test command" in pm:
        add(("WARN", "quality gates", "project.md still has the placeholder test command"))
    gates = [] if unclosed(pm) else [g.results for g in quality_gates(ws)]
    gates += [] if unclosed(pm) else [g.results for of in component_gates(ws).values() for g in of]
    if not any(gates):
        add(("WARN", "quality gates", ("no gate names a results file (- test: `command` -> `results.xml`), so no scenario is proven "
             "and each one needs a person's --accept")))
    secure = None if unclosed(pm) else security_gate(ws)
    if not secure or not secure.ignores:
        add(("WARN", "security gate", "project.md names no gate `security`, so each sprint needs a person's --accept: add - security: `command` ignores `file`"
             if not secure else "the gate `security` names no ignore file, so nobody sees what it tolerates: add ignores `file`"))
    return rows

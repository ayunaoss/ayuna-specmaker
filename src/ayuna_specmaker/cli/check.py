"""Command: check."""

from __future__ import annotations

import argparse
import json

from ..checks.backlog import check_backlog, stories_to_read
from ..checks.record import check_record
from ..checks.sprint import check_sprint, deviated_files
from ..documents import check_boundary_paths
from ..evidence.code import sprint_code
from ..git.compare import Code
from ..git.states import NoComparison, Repo
from ..model.backlog import parse_backlog
from ..model.blocks import kind_of
from ..model.building import load_record
from ..model.master import load_master
from ..model.workspace import Change, Workspace
from ..phases import design_report
from ..rework import signed_works
from ..system.check import check_system
from ..system.page import has_components
from ..targets import check_targets
from ..unknowns import check_unknowns
from ..util import PHASES, Report, die, read
from .review import prepare_review


def cmd_check(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    if a.prepare_review:
        if a.what not in ([], ["design"]):
            die(f"--prepare-review goes with `check {c.id}` alone")
        return prepare_review(c, a.wording_only, [x.strip() for x in (a.lenses or "").split(",") if x.strip()], a.one_more)
    if a.one_more is not None:
        die("--one-more goes with --prepare-review")
    if a.lenses:
        die("--lenses goes with --prepare-review")
    if a.wording_only:
        die("--wording-only goes with --prepare-review")
    total = Report()
    runs: list[tuple[str, Report]] = []
    for w in _wanted(c, a.what or ["all"]):
        r = _run(c, w)
        runs.append((w, r))
        total.extend(r)
    if a.json:
        print(json.dumps({w: {"ok": r.ok, "errors": r.errors, "warnings": r.warnings} for w, r in runs}, indent=2))
    else:
        for w, r in runs:
            print(r.render(w))
            if w.startswith("sprint:") and c.p("backlog.md").is_file():
                b, n = parse_backlog(read(c.p("backlog.md")))[0], int(w.split(":", 1)[1])
                for label, cmd in stories_to_read(c, b, n, deviated_files(c, n, b, _own_code(c, n))):
                    print(f"a person reads this code before signing, {label}: {cmd}")
    return 0 if total.ok else 1


def _own_code(c: Change, n: int) -> Code | None:
    """What an active sprint changed, if Git can tell."""
    sprint = c.state["sprints"].get(str(n))
    if not sprint or sprint["status"] != "active":
        return None
    try:
        repo = Repo(c.ws)
        return sprint_code(c, repo, sprint, repo.files_on_disk())
    except NoComparison:
        return None


def _wanted(c: Change, what: list[str]) -> list[str]:
    if "all" not in what:
        return what
    out = ["record"]
    if c.phase != "ideate" and (has_components(load_master(c.ws).pages) or c.p("contracts").is_dir() or any(kind_of(p) == "component" for p, _ in load_record(c).changes)):
        out.append("system")
    if c.p("backlog.md").is_file() or PHASES.index(c.phase) >= PHASES.index("sprint"):
        out.append("backlog")
    return out + [f"sprint:{n}" for n in sorted(c.state["sprints"], key=int)]


def _run(c: Change, what: str) -> Report:
    if what == "record":
        r = check_record(c)
        r.extend(check_targets(c, signed_works(c.ws)) if c.kind == "build" else check_unknowns(c, strict=False))
        r.extend(check_boundary_paths(c))
        return r
    if what == "system":
        return check_system(c)
    if what == "design":
        return design_report(c)
    if what == "backlog":
        return check_backlog(c)[0]
    if what.startswith("sprint:"):
        if not what.split(":", 1)[1].isdigit():
            die(f"'{what}': use sprint:<number>, e.g. sprint:2")
        return check_sprint(c, int(what.split(":", 1)[1]))
    die(f"unknown check '{what}' (record, system, design, backlog, sprint:N, all)")

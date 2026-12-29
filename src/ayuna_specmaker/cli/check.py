"""Command: check, and what is prepared for the reviewers."""

from __future__ import annotations

import argparse
import json

from ..checks.accreditation import open_majors as open_findings
from ..checks.backlog import check_backlog, stories_to_read
from ..checks.record import check_record
from ..checks.reviews import (
    complete,
    dropped_by_user,
    findings,
    instructions_name,
    lenses_of,
    needed_lenses,
    report_name,
    weaker_items,
)
from ..checks.sprint import check_sprint, deviated_files
from ..documents import check_boundary_paths
from ..evidence.code import sprint_code
from ..git.compare import Code
from ..git.states import NoComparison, Repo
from ..guides import GUIDES
from ..instructions import FOLDER, for_design, prompt, write_instructions
from ..model.backlog import parse_backlog
from ..model.blocks import COMPONENTS
from ..model.design_files import lock_drift
from ..model.master import load_master
from ..model.versions import Version, changes_file, keep_version, of_this_count, stage_of, versions
from ..model.workspace import Change, Workspace
from ..phases import design_report, review_report
from ..system.check import check_system
from ..unknowns import check_unknowns
from ..util import PHASES, Report, die, read


def prepare_review(c: Change, wording_only: bool, lenses: list[str]) -> int:
    """Keep the design as it is for this round, list what changed, and write the instructions of its reviewers (design 5.1)."""
    if wording_only and not (c.state["approval"] and lock_drift(c)):
        die("--wording-only is for an approved design whose text was edited")
    if c.state["approval"] and not wording_only and stage_of(c) != "answer":
        die("the design is approved: `amend` before it is changed, or --wording-only for a pure wording fix")
    known = sorted(f.stem.removeprefix("lens-") for f in (GUIDES / "reviewers").glob("lens-*.md"))
    if lenses and (stage_of(c) != "ideate" or not set(lenses) <= set(known)):
        die(f"--lenses is for ideate, and takes {', '.join(known)}")
    rep = review_report(c)
    print(rep.render("design"))
    if not rep.ok:
        print("correct this first, so that the reviewers don't spend their time on it")
        return 1
    v, new = keep_version(c, wording_only)
    count = of_this_count(c, versions(c))
    print(f"round {v.round}{'' if new else ' (the design is unchanged)'}, version {v.fingerprint}: {len(v.changed)} item(s) to mark")
    print(f"list: {changes_file(c, v.round).relative_to(c.ws.project)}")
    open_reports = _instruct(c, v, needed_lenses(c, count), lenses)
    if len(count) > 3:
        print("two re-review rounds are over: the reviewers report only the marks and defects that the last edit caused; "
              "the user decides on anything else")
    if stage_of(c) == "ideate":
        print("the challenger argues against what sections 1 to 5 ask for; a finding is a Major at most, and the user decides")
    if not wording_only and "security" in lenses_of(c):
        print("security takes part, because of the preset, or of what section 6 says")
    if not new:
        _outcome(c, v, count, open_reports)
    return 0


def _instruct(c: Change, v: Version, needed: list[str], extra: list[str]) -> list[str]:
    """Write and name the instruction files. Returns the reviewers whose report is still missing or unfinished."""
    waiting, first = [], ""
    for name, who, report in (*((instructions_name(v.round, x), x, report_name(v.round, x)) for x in needed),
                              *((f"ideate-r{v.round}-{x}", f"lens-{x}", f"ideate-r{v.round}-{x}.md") for x in extra)):
        path = write_instructions(c, name, for_design(c, who, v.round, v.fingerprint, f"reviews/{report}", v.stage))
        f = c.p(f"reviews/{report}")
        done = f.is_file() and complete(read(f))
        waiting += [] if done else [who]
        first = first or path
        print(f"  reviewer {who} -> reviews/{report}" + (" (its report is there)" if done else ""))
    if waiting:
        print(f"each gets exactly this prompt, with the name of its own file in {FOLDER}/:\n  {prompt(c, first)}")
    return waiting


def _outcome(c: Change, v: Version, count: list[Version], waiting: list[str]) -> None:
    """What the reports of an unchanged design leave to do: the findings, what isn't settled, and whether another round is due."""
    texts = [read(f) for f in sorted(c.p("reviews").glob(f"accredit-r{v.round}-*.md"))]
    if not texts:
        return
    print(f"findings of round {v.round}: " + ", ".join(f"{sum(len(findings(t, x.lower())) for t in texts)} {x}" for x in ("Blocker", "Major", "Nit")))
    still = [row.strip("| ").replace(" | **open**", "").replace(" | ", ": ") for row in open_findings(c)]
    weak = [x for x in weaker_items(c, versions(c)) if x not in dropped_by_user(c)]
    for row in still:
        print(f"  not settled: {row}")
    for x in weak:
        print(f"  marked weaker: {x}; restore it, or the user accepts it by name at the approval: --accept \"weaker:{x}\" \"<reason>\"")
    if waiting:
        print(f"still to come: {', '.join(waiting)}")
    elif still:
        print("another round is due once one of these is fixed; what the user settles without an edit goes into the ledger")
    else:
        print("no other round is due" + (", unless a weaker item is restored" if weak else "") + "; any edit of the design needs one")


def cmd_check(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    c = ws.change(a.id)
    if a.prepare_review:
        if a.what not in ([], ["design"]):
            die(f"--prepare-review goes with `check {c.id}` alone")
        return prepare_review(c, a.wording_only, [x.strip() for x in (a.lenses or "").split(",") if x.strip()])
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
    if c.phase != "ideate" and COMPONENTS in load_master(c.ws).pages:
        out.append("system")
    if c.p("backlog.md").is_file() or PHASES.index(c.phase) >= PHASES.index("sprint"):
        out.append("backlog")
    return out + [f"sprint:{n}" for n in sorted(c.state["sprints"], key=int)]


def _run(c: Change, what: str) -> Report:
    if what == "record":
        r = check_record(c)
        r.extend(check_unknowns(c, strict=False))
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

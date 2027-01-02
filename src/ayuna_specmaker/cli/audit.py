"""Command: audit, which checks every decision and what follows from it, for people, CI and outside auditors (design 10)."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from ..approvals.marks import stale
from ..approvals.moved import check_moved
from ..approvals.signers import require_openssh, signers_file
from ..audit.merged import OnMain, check_lost, check_merged, on_main_lines
from ..audit.others import check_linked, check_reports, check_with, component_lines, not_checked, reported_lines
from ..audit.project import Project, check_files, check_kinds, check_text, open_project
from ..audit.pull_request import check_pull_request
from ..audit.report import LIMITS, NOT_COVERED, describe, render
from ..audit.rules import check_change
from ..audit.statements import check_statements
from ..checks.master import check_master, unknown_records
from ..git.states import NoComparison, Repo
from ..linked.projects import other_projects
from ..model.master import load_master
from ..model.oldrecords import check_old, load_old
from ..model.workspace import Change, Workspace
from ..setup.files import SKILL, SKILL_AT
from ..setup.line import LINE, recorded_line, wrong_line
from ..setup.site import site_problem
from ..system.repositories import check_repositories, own_problem
from ..util import VERSION, Report, die, write_text


def cmd_audit(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    if a.allowed_signers:
        if not Path(a.allowed_signers).is_file():
            die(f"{a.allowed_signers}: there is no such list of approvers", code=1)
        os.environ["SPECMAKER_ALLOWED_SIGNERS"] = str(Path(a.allowed_signers).resolve())
    out_file = ws.output(a.out) if a.out else None
    if a.id and a.others:
        die("--with looks at whole projects: leave out the change")
    if a.id and a.base:
        die("--base looks at the whole pull request: leave out the change")
    require_openssh()
    try:
        out = _audit(ws, Repo(ws), a)
    except NoComparison as e:
        die(f"Git can't tell what changed: {e}", code=1)
    text = json.dumps(out, indent=2, ensure_ascii=False) + "\n" if a.json else render(out)
    if out_file:
        write_text(out_file, text.encode("utf-8", "backslashreplace").decode())
        print(f"{out['verdict']}\nreport: {a.out}")
        print("\n".join(f"  ERROR   {x}" for x in out["problems"]))
    else:
        print(text, end="")
    return 1 if out["problems"] else 0


def _audit(ws: Workspace, repo: Repo, a: argparse.Namespace) -> dict:
    rep, merged, gone = Report(), OnMain(), 0
    base = repo.commit(a.base) if a.base else ""
    check_text(ws, rep)
    p = open_project(ws, repo, rep, base) if rep.ok else Project(ws, repo, [], "", (), {})
    readable, elsewhere = rep.ok, list[str]()
    shown = [c for c in p.changes if a.id in (None, c.id, c.dir.name)]
    if a.id and not shown and readable:
        die(f"no active or archived change '{a.id}'", code=1)
    if readable:                # the rest reads all changes, and would stop at one that is broken
        check_files(ws, repo, rep, strict=bool(base))
        check_setup(ws, rep, bool(base))
        check_kinds(ws, repo, rep)
        _check_each(p, shown, a, rep, bool(base))
        if not a.id:
            if ws.linked:
                check_linked(ws, a.others or [], rep, a.require_hardware, a.allow_unsigned, bool(base))
                rep.extend(check_master(ws))
            else:
                _check_design(ws, rep, a.require_hardware)
                check_reports(p, rep, a.require_hardware, a.allow_unsigned)
                elsewhere = check_with(p, a.others or [], rep, a.require_hardware, a.allow_unsigned)
        if base:
            shown = check_pull_request(p, base, rep)
        else:
            one = shown[0] if a.id else None
            gone = check_lost(p, rep, one.id if one else None)
            merged = check_merged(p, rep, one)
    return {
        "verdict": _verdict(rep, merged, p.changes if not a.id else shown, readable, gone), "ok": rep.ok, "release": VERSION, "commit": repo.commit("HEAD"),
        "base": a.base or "", "approvers": str(signers_file() or ""), "problems": list(dict.fromkeys(rep.errors)), "listed": list(dict.fromkeys(rep.warnings)),
        "on_main": [*(on_main_lines(merged) if readable and not a.id and not base else []), *elsewhere], "changed_since_signed": list(merged.changed),
        "never_signed": list(merged.never), "older_code": merged.older, "changes": [describe(p, c) for c in shown] if readable else [],
        "components": component_lines(ws) if readable and not a.id else [], "reported": reported_lines(ws) if readable and not a.id else [],
        "not_covered": [*NOT_COVERED, *(not_checked(ws, a.others or []) if readable else [])], "limits": list(LIMITS)}


def check_setup(ws: Workspace, rep: Report, base: bool) -> None:
    """The version line, and whether the skill in the project is the one of this line. The skill is a text for the agent and
    decides nothing, so a difference is listed; on another line, a pull request can't be checked."""
    if why := wrong_line(ws):
        (rep.err if base else rep.warn)("project.md", why)
        if recorded_line(ws):
            return              # the skill belongs to that line, and this program doesn't hold its text
    if recorded_line(ws) == LINE and (why := own_problem(ws)):
        rep.err("project.md", why.removeprefix("project.md "))
    f = ws.project / SKILL_AT
    if not f.is_file():
        rep.warn(SKILL_AT, "is missing, so an agent isn't told to work with specmaker")
    elif f.read_bytes() != SKILL.read_bytes():
        rep.warn(SKILL_AT, f"differs from the text of line {LINE}: `specmaker update` shows the difference")


def _check_each(p: Project, changes: list[Change], a: argparse.Namespace, rep: Report, base: bool) -> None:
    for c in changes:
        one = check_change(p, c, a.require_hardware)
        rep.errors += [f"{c.id}: {x}" for x in one.errors]
        rep.warnings += [f"{c.id}: {x}" for x in one.warnings]
        check_statements(p, c, rep, a.allow_unsigned, base)


def _check_design(ws: Workspace, rep: Report, hardware: bool) -> None:
    rep.extend(check_master(ws))
    rep.extend(check_old(ws))
    rep.extend(unknown_records(ws))
    rep.extend(check_moved(ws, hardware))
    rep.extend(check_repositories(ws, other_projects(ws)))
    if old_lines := stale(ws) if not load_master(ws).odd else []:
        rep.warn("docs/design", f"{', '.join(old_lines)}: the lines about what is built are out of date, for example after a merge. `specmaker update` writes them again")
    for x in site_problem(ws, load_master(ws).pages):
        rep.warn("website", x)
    if old := load_old(ws):
        rep.warn("old records", f"{len(old)} record(s) of a former workspace: their approvals can't be checked here, and Git history may still "
                 f"hold them ({', '.join(old)})")


def _verdict(rep: Report, m: OnMain, changes: list[Change], readable: bool, gone: int) -> str:
    if not readable:
        return f"FAIL - {len(rep.errors)} problem(s), and nothing else was checked, because they come first"
    holds = f"every decision that is there holds, but {gone} that main once had are gone or replaced" if gone else "every decision holds"
    out = f"PASS - {len(changes)} change(s), {holds}" if rep.ok else f"FAIL - {len(set(rep.errors))} problem(s)"
    if n := sum(" is unsigned, so nothing proves" in x for x in rep.warnings):
        out += f"; {n} decision(s) are unsigned, so nothing proves who took them"
    if x := next((x for x in rep.warnings if "file(s) changed without a change" in x), ""):
        out += f"; {x.split(': ', 1)[1].split(':')[0]}"
    if m.changed or m.never:
        out += f"; on main, {len(m.changed)} file(s) changed since they were signed and {len(m.never)} changed without ever being signed"
    return out

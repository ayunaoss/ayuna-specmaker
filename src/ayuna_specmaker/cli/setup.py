"""Command: init. A person runs it, because it writes the files that tell an agent what it may do (design 11.4)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from ..approvals.keys import is_registered
from ..approvals.mode import project_mode
from ..approvals.signers import MIN_OPENSSH, openssh_version
from ..git.states import NoComparison, Repo
from ..linked.copy import FILE
from ..linked.current import DESIGN_AT
from ..model.archived import archived_changes
from ..model.blocks import INDEX, write_page
from ..model.layout10 import is_old
from ..model.master import new_index
from ..model.oldrecords import OLD_FILE, list_old, never_built, save_old
from ..model.record import record_ids, record_path
from ..model.workspace import Workspace
from ..setup.copies import old_copies
from ..setup.edits import Plan, endings, name_of, raw, usable
from ..setup.files import plan_files
from ..setup.foreign import foreign_files
from ..setup.hosts import ci_lines
from ..setup.line import OLDER, TOOLS, older_workspace, record, recorded_line, recorded_tools, wrong_line
from ..setup.link import asked_link, asked_repository, charter, link_problem
from ..setup.rules import sandbox_lines
from ..setup.site import plan_site, website_note
from ..system.repositories import url_problem
from ..util import DEFAULT_ROOT, die, read, today, write_text
from .approvers import add, at_terminal, yes
from .carry import carry_out, edited

ATTRIBUTES = "# Signatures cover the exact bytes, so Git must not change line endings here.\n* -text\n"


def cmd_init(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root, must_exist=False) if a.root else Workspace(Path.cwd().resolve() / DEFAULT_ROOT)
    asked = [x.strip().lower() for x in (a.tools or "").split(",") if x.strip()]
    if unknown := [x for x in asked if x not in TOOLS]:
        die(f"--tools: {', '.join(unknown)} is unknown; choose from {', '.join(TOOLS)}")
    if older_workspace(ws):
        die(OLDER)
    pm = ws.root / "project.md"
    if pm.is_file() and recorded_line(ws) and (why := wrong_line(ws)):
        die(why)                # without a line it is one that a person prepared, and `init` completes it
    if a.design_project and a.project and not a.design_repository and not ws.linked and at_terminal():
        a.design_repository = _ask_repository(a.design_project)
    adds_link = asked_link(ws, a.design_project, a.project, a.design_repository)
    if not adds_link and pm.is_file() and (why := link_problem(ws)):
        die(why)
    url = asked_repository(ws, a.repository, input if at_terminal() else None)
    if is_old(ws):
        die("docs/design/ is laid out as in 1.0" + (": a person runs `specmaker update`, which moves it" if pm.is_file() else
            ", and there is no workspace: restore specmaker/ from Git, then a person runs `specmaker update`, which moves both") + "; nothing was created")
    if foreign := [] if ws.linked else foreign_files(ws):
        die("docs/design/ holds files that are not in specmaker's format:\n  " + "\n  ".join(foreign)
            + "\nmove them to another folder, or name them to the agent so that a change brings them into the master; "
              "nothing was created")
    # a list that an interrupted run didn't write is written now
    tools = [t for t in TOOLS if t in asked or t in recorded_tools(ws)]
    _can_begin(ws, tools)
    again = not ws.linked and bool(record_ids(ws)) and not (ws.root / OLD_FILE).exists() and not ws.change_ids() and not archived_changes(ws)
    if again:
        check_on_main(ws)
    _workspace(ws, again, a.design_repository if adds_link else "", url)
    _set_up(ws, tools)
    if not ws.linked:
        _website(ws)
    before = read(pm)
    if (after := record(before, tools)) != before:
        was = endings(raw(pm))
        write_text(pm.resolve(), after)
        print(f"updated {name_of(ws, pm)}: the version line and the tools" + (f"; line endings: {was} -> {now}" if (now := endings(raw(pm))) != was else ""))
    _what_next(ws, tools)
    print(f"workspace ready at {ws.root}")
    if ws.linked and not (ws.copy / FILE).is_file():
        print(f"next: take in the design of '{ws.design_project}', from a checkout of it on this machine: `specmaker design --from <its folder>`. "
              f"Set {DESIGN_AT} to the same folder, so that later commands see when the design moves on")
    _own_key(ws)
    return 0


def _ask_repository(design: str) -> str:
    while why := url_problem(url := input(f"URL of the repository of '{design}', from which people and CI fetch the design: ").strip()):
        print(why)
    return url


def _website(ws: Workspace) -> None:
    """New files are written. Of a page or a configuration that is there, a person sees the lines that are added, and agrees."""
    site = plan_site(ws)
    new = [e for e in site.edits if not e.settings]
    carry_out(ws, new, asked=False)
    for e in site.edits:
        if e.settings:
            carry_out(ws, [e])
    for x in [*site.notes, *([website_note()] if new else [])]:
        print(x)


def _own_key(ws: Workspace) -> None:
    """Last, because the workspace is complete without it."""
    if project_mode(ws) != "signed" or is_registered(today()):
        return
    now = False
    if at_terminal() and (openssh_version() or (0, 0)) >= MIN_OPENSSH:
        try:
            now = yes("\nYour decisions are signed. Set up your signing key now?")
        except KeyboardInterrupt:
            print()
    if now:
        add(argparse.Namespace(principal=None, name=None, key=None, file=None))
    else:
        print("next: each approver sets up their signing key once, in a terminal of their own: `specmaker approvers add`")


def _can_begin(ws: Workspace, tools: list[str]) -> None:
    """Whatever stands in the way of the workspace is named before anything is written."""
    plan, pm = Plan([], [], []), ws.root / "project.md"
    for f in (ws.root / ".gitattributes", ws.changes / ".gitkeep", ws.archive / ".gitkeep", *([] if ws.linked else [ws.design / INDEX])):
        if not os.path.isfile(f):
            usable(plan, ws, f)
    if not pm.is_file() or record(read(pm), tools) != read(pm):
        usable(plan, ws, pm)
    if plan.stuck:
        die("the workspace can't be created here:\n  " + "\n  ".join(plan.stuck) + "\nnothing was created")


def _workspace(ws: Workspace, again: bool, design_url: str, url: str) -> None:
    """Create what is missing of the workspace and the master. Nothing that is there changes."""
    for d in (ws.changes, ws.archive):
        d.mkdir(parents=True, exist_ok=True)
        if not any(d.iterdir()):
            (d / ".gitkeep").touch()
    kept_as = ws.root / ".gitattributes"
    if not kept_as.exists():
        kept_as.write_text(ATTRIBUTES, encoding="utf-8")
    if again:
        start_again(ws)
    pm = ws.root / "project.md"
    if pm.exists() and (after := charter(ws, before := read(pm), design_url, url)) != before:
        write_text(pm.resolve(), after)
        print(f"updated {pm.relative_to(ws.project)}: where the repository is" + (", and the project with its design" if design_url else ""))
    for f, text in ((pm, charter(ws, None, design_url, url)), *([] if ws.linked else [(ws.design / INDEX, None)])):
        if f.exists():
            print(f"kept    {f.relative_to(ws.project)} (already exists)")
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text or write_page(INDEX, new_index(ws)), encoding="utf-8")
        print(f"created {f.relative_to(ws.project)}")
    if again:
        print("next: fill in project.md again (stack, rules, gates), with the master as the starting proposal")


def _set_up(ws: Workspace, tools: list[str]) -> None:
    """The files of the tools: new ones are written, and a person is asked about settings and edited ones."""
    if not tools:
        print("no tool is set up. Say which you use: `specmaker init --tools " + ",".join(TOOLS) + "`")
        return
    plan = plan_files(ws, tools, project_mode(ws))
    carry_out(ws, [e for e in plan.edits if not (e.settings or e.theirs)], asked=False)
    carry_out(ws, [e for e in plan.edits if e.settings and not e.theirs])
    edited(ws, [e for e in plan.edits if e.theirs], "replace")
    for x in plan.notes:
        print(x)


def _what_next(ws: Workspace, tools: list[str]) -> None:
    for ln in sandbox_lines(tools):
        print(ln)
    if copies := old_copies(ws.project):
        print("old copies of specmaker, which an agent may load instead; remove them:\n" + "\n".join(f"  {x}" for x in copies))
    if project_mode(ws) == "signed" and (openssh_version() or (0, 0)) < MIN_OPENSSH:
        print("WARNING: human gates are 'signed' and need OpenSSH 8.1+ (ssh-keygen -Y); install openssh-client")
    for ln in ci_lines(ws):
        print(ln)


def check_on_main(ws: Workspace) -> None:
    """Records count as history only when main has them, just as they are here."""
    try:
        repo = Repo(ws)
        main, now = repo.files(repo.main()), repo.files_on_disk()
    except NoComparison as e:
        die(f"docs/design/ has records of a former workspace, and they can't be compared with main: {e}")
    paths = [record_path(ws, cid).relative_to(ws.project).as_posix() for cid in record_ids(ws)]
    if new := [p for p in paths if main.get(p) != now.get(p)]:
        die("these records are not on main as they are here, so they can't be taken as history:\n  " + "\n  ".join(new)
            + "\nbring them to main first, or remove them; nothing was created")


def start_again(ws: Workspace) -> None:
    """The former workspace is gone, and with it the proof. The records that are there become the list of old ones."""
    entries = list_old(ws)
    save_old(ws, entries)
    print(f"created {(ws.root / OLD_FILE).relative_to(ws.project)}: {len(entries)} record(s) of a former workspace. Their "
          f"approvals can't be checked here; Git history may still hold them")
    for cid in never_built(ws):
        print(f"never built: {cid} ({entries[cid]['status']}). Ask the user: drop it (`archive {cid} --dropped \"<reason>\"`) "
              f"or start it again (`new {cid} --again`)")

"""Commands: init, update, uninstall. People run them: they write the files that tell an agent what it may do (design 11.4)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from ..approvals.keys import is_registered
from ..approvals.mode import project_mode
from ..approvals.signers import MIN_OPENSSH, openssh_version
from ..git.states import NoComparison, Repo
from ..model.attempts import archived_changes
from ..model.blocks import README, read_page, write_page
from ..model.header import read_head
from ..model.master import new_readme, page_files
from ..model.oldrecords import OLD_FILE, list_old, never_built, save_old
from ..model.record import record_ids, record_path
from ..model.workspace import Workspace
from ..setup.copies import old_copies
from ..setup.edits import Edit, Plan, endings, like, name_of, raw, show, usable, write
from ..setup.files import plan_files, plan_removal
from ..setup.hosts import workflow_lines
from ..setup.line import LINE, OLDER, TOOLS, number, older_workspace, record, recorded_line, recorded_tools, wrong_line
from ..setup.move import open_work
from ..setup.rules import sandbox_lines
from ..setup.site import plan_site
from ..util import DEFAULT_ROOT, TEMPLATES, VERSION, die, read, today, write_text
from .approvers import add, at_terminal, yes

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
    if foreign := foreign_files(ws):
        die("docs/design/ holds files that are not in specmaker's format:\n  " + "\n  ".join(foreign)
            + "\nmove them to another folder, or name them to the agent so that a change brings them into the master; "
              "nothing was created")
    # a list that an interrupted run didn't write is written now
    tools = [t for t in TOOLS if t in asked or t in recorded_tools(ws)]
    _can_begin(ws, tools)
    again = bool(record_ids(ws)) and not (ws.root / OLD_FILE).exists() and not ws.change_ids() and not archived_changes(ws)
    if again:
        check_on_main(ws)
    _workspace(ws, again)
    _set_up(ws, tools)
    if a.site:
        site = plan_site(ws)
        _carry_out(ws, site.edits, asked=False)
        for x in site.notes:
            print(x)
    before = read(pm)
    if (after := record(before, tools)) != before:
        was = endings(raw(pm))
        write_text(pm.resolve(), after)
        print(f"updated {name_of(ws, pm)}: the version line and the tools" + (f"; line endings: {was} -> {now}" if (now := endings(raw(pm))) != was else ""))
    _what_next(ws, tools)
    print(f"workspace ready at {ws.root}")
    _own_key(ws)
    return 0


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
    for f in (ws.root / ".gitattributes", ws.changes / ".gitkeep", ws.archive / ".gitkeep", ws.design / README):
        if not os.path.isfile(f):
            usable(plan, ws, f)
    if not pm.is_file() or record(read(pm), tools) != read(pm):
        usable(plan, ws, pm)
    if plan.stuck:
        die("the workspace can't be created here:\n  " + "\n  ".join(plan.stuck) + "\nnothing was created")


def _workspace(ws: Workspace, again: bool) -> None:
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
    for f, text in ((ws.root / "project.md", read(TEMPLATES / "project.md")), (ws.design / README, None)):
        if f.exists():
            print(f"kept    {f.relative_to(ws.project)} (already exists)")
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text or write_page(README, new_readme(ws)), encoding="utf-8")
        print(f"created {f.relative_to(ws.project)}")
    if again:
        print("next: fill in project.md again (stack, rules, gates), with the master as the starting proposal")


def _set_up(ws: Workspace, tools: list[str]) -> None:
    """The files of the tools: new ones are written, and a person is asked about settings and edited ones."""
    if not tools:
        print("no tool is set up. Say which you use: `specmaker init --tools " + ",".join(TOOLS) + "`")
        return
    plan = plan_files(ws, tools, project_mode(ws))
    _carry_out(ws, [e for e in plan.edits if not (e.settings or e.theirs)], asked=False)
    _carry_out(ws, [e for e in plan.edits if e.settings and not e.theirs])
    _edited(ws, [e for e in plan.edits if e.theirs], "replace")
    for x in plan.notes:
        print(x)


def _what_next(ws: Workspace, tools: list[str]) -> None:
    for ln in sandbox_lines(tools):
        print(ln)
    if copies := old_copies(ws.project):
        print("old copies of specmaker, which an agent may load instead; remove them:\n" + "\n".join(f"  {x}" for x in copies))
    if project_mode(ws) == "signed" and (openssh_version() or (0, 0)) < MIN_OPENSSH:
        print("WARNING: human gates are 'signed' and need OpenSSH 8.1+ (ssh-keygen -Y); install openssh-client")
    for ln in workflow_lines(ws):
        print(ln)


def cmd_update(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    pm = ws.root / "project.md"
    if older_workspace(ws):
        die(OLDER)
    if not pm.is_file():
        die("there is no project.md: `specmaker init` creates the workspace")
    line = recorded_line(ws)
    if line and number(line) > number(LINE):
        die(wrong_line(ws))
    tools, before = recorded_tools(ws), read(pm)
    moves = line is not None and line != LINE
    if moves and (why := open_work(ws)):
        die(f"the project can't move from line {line} to {LINE} now:\n  " + "\n  ".join(why) + "\nfinish that first; nothing was changed")
    plan = plan_files(ws, tools, project_mode(ws))
    after = record(before, tools)
    if after != before and usable(plan, ws, pm):
        plan.edits.append(Edit(pm, like(after, raw(pm)), "the version line and the tools"))
    if not tools:
        print("project.md records no tools, so there is no skill, block or rule to update: `specmaker init --tools ...` sets them up")
    if moves and plan.stuck:
        die("the files and the line move together, and these can't:\n  " + "\n  ".join(plan.stuck) + "\nnothing was changed")
    if moves and not (_shown(ws, plan.edits) and yes(f"Move this project from line {line} to {LINE}, with all these changes?")):
        print("nothing was changed")
        return 1
    # files and line move together, or nothing does: a move has one question for all
    done = _carry_out(ws, [e for e in plan.edits if moves or not e.theirs], asked=not moves)
    _edited(ws, [e for e in plan.edits if e.theirs and not moves], "replace")
    for x in plan.notes:
        print(x)
    if not plan.edits:
        print(f"up to date: specmaker {VERSION}, line {LINE}")
    elif done:
        print("these files count as code: bring them to main with a pull request of their own")
    print("the program itself: `uv tool upgrade ayuna-specmaker`")
    return 0


def cmd_uninstall(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    plan = plan_removal(ws, recorded_tools(ws))
    _carry_out(ws, [e for e in plan.edits if not e.theirs])
    _edited(ws, [e for e in plan.edits if e.theirs], "remove")
    for x in plan.notes:
        print(x)
    if not plan.edits:
        print("no skill, block or rule of specmaker is in this project")
    here = ws.root.relative_to(ws.project).as_posix()
    print(f"{here}/ and docs/design/ stay: they are the project's record. So does zensical.toml, because the website shows the design.\n"
          f"To delete the record too: `git rm -r {here} docs/design`\n"
          "the program itself, on each machine: `uv tool uninstall ayuna-specmaker`")
    return 0


def _shown(ws: Workspace, edits: list[Edit]) -> bool:
    for e in edits:
        print(show(ws, e))
    return True


def _carry_out(ws: Workspace, edits: list[Edit], asked: bool = True) -> bool:
    """Show these changes and, once a person agrees, make them."""
    if not edits:
        return False
    if asked and not (_shown(ws, edits) and yes(f"Make {'this change' if len(edits) == 1 else f'these {len(edits)} changes'}?")):
        print("not changed: " + ", ".join(e.path.relative_to(ws.project).as_posix() for e in edits))
        return False
    for e in edits:
        print(write(ws, e))
    return True


def _edited(ws: Workspace, edits: list[Edit], verb: str) -> None:
    """What someone edited: one question for each, and it is kept unless they agree."""
    for e in edits:
        print(show(ws, e))
        name = e.path.relative_to(ws.project).as_posix()
        print(write(ws, e) if yes(f"{name} was edited here. {verb.capitalize()} {e.what} all the same?") else f"kept as it is: {name}")


def foreign_files(ws: Workspace) -> list[str]:
    """Files in docs/design/ that specmaker can't read. Hidden files don't count."""
    pages, out = page_files(ws), []
    for f in sorted(ws.design.rglob("*")):
        rel = f.relative_to(ws.design)
        if f.is_dir() or any(part.startswith(".") for part in rel.parts):
            continue
        path = rel.as_posix()
        try:
            read(f)
        except UnicodeDecodeError:
            out.append(f"{f.relative_to(ws.project).as_posix()}: is not UTF-8 text")
            continue
        if path in pages:
            odd = read_page(path, read(f))[1]
        elif path.startswith("decisions/") and f.stem in record_ids(ws) and f == record_path(ws, f.stem):
            odd = [] if read_head(read(f))[1] else [(1, "its header is not as the script writes it")]
        else:
            odd = [(0, "no page or record of the master design")]
        if odd:
            out.append(f"{f.relative_to(ws.project).as_posix()}" + (f" line {odd[0][0]}" if odd[0][0] else "") + f": {odd[0][1]}")
    return out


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

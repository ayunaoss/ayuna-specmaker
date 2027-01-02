"""Commands: update, uninstall. People run them, as they do `init` (design 11.4)."""

from __future__ import annotations

import argparse

from ..approvals.marks import renewed
from ..approvals.mode import project_mode
from ..model.layout10 import is_old
from ..model.master import load_master
from ..model.workspace import Workspace
from ..setup.edits import Edit, like, name_of, raw, usable
from ..setup.files import plan_files, plan_removal
from ..setup.line import LINE, OLDER, number, older_workspace, record, recorded_line, recorded_tools, wrong_line
from ..setup.link import asked_repository, charter
from ..setup.move import open_work
from ..setup.relocate import plan_move, sign_move, signer_of_move
from ..setup.site import site_edits
from ..system.repositories import own_repository
from ..util import VERSION, die, read, write_text
from .approvers import at_terminal, yes
from .carry import carry_out, edited, shown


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
    url = asked_repository(ws, a.repository, input if at_terminal() else None)
    plan, move, signer = plan_files(ws, tools, project_mode(ws)), None, None
    if moves and is_old(ws):
        signer = signer_of_move(ws, at_terminal())
        try:
            move = plan_move(ws, plan, before, input)
        except (EOFError, KeyboardInterrupt):
            print("\nstopped; nothing was changed")
            return 1
    elif not is_old(ws) and not ws.linked:
        plan.edits.extend(site_edits(ws, load_master(ws).pages))
        plan.edits.extend(Edit(ws.design / p, text, "how far it is built") for p, text in renewed(ws).items() if text is not None and not load_master(ws).odd)
    after = charter(ws, record(move.charter if move else before, tools), "", url)
    if after != before and usable(plan, ws, pm):
        plan.edits.append(Edit(pm, like(after, raw(pm)), "the version line and the tools" + (", and where the repository is" if url != own_repository(ws) else "") + (", with the shared paths and gates of the components" if move and move.charter != before else "")))
    if not tools:
        print("project.md records no tools, so there is no skill, block or rule to update: `specmaker init --tools ...` sets them up")
    if moves and plan.stuck:
        die("the files and the line move together, and these can't:\n  " + "\n  ".join(plan.stuck) + "\nnothing was changed")
    if moves and not (shown(ws, plan.edits) and yes(f"Move this project from line {line} to {LINE}, with all these changes?" + (" You sign for them." if signer else ""))):
        print("nothing was changed")
        return 1
    signed = {}
    if move:
        try:
            signed = sign_move(ws, move, line or "", signer, "" if signer else input("Your name, for the record: ").strip())
        except (EOFError, KeyboardInterrupt):
            print("\nstopped; nothing was changed")
            return 1
    # files and line move together, or nothing does: a move has one question for all
    done = carry_out(ws, [e for e in plan.edits if moves or not e.theirs], asked=not moves)
    for f, text in signed.items():
        f.parent.mkdir(exist_ok=True)
        write_text(f, text)
        print(f"created {name_of(ws, f)}")
    edited(ws, [e for e in plan.edits if e.theirs and not moves], "replace")
    for x in plan.notes:
        print(x)
    if not plan.edits:
        print(f"up to date: specmaker {VERSION}, line {LINE}")
    elif done:
        print("bring this to main with a pull request of its own" if move else "these files count as code: bring them to main with a pull request of their own")
    print("the program itself: `uv tool upgrade ayuna-specmaker`")
    return 0


def cmd_uninstall(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    plan = plan_removal(ws, recorded_tools(ws))
    carry_out(ws, [e for e in plan.edits if not e.theirs])
    edited(ws, [e for e in plan.edits if e.theirs], "remove")
    for x in plan.notes:
        print(x)
    if not plan.edits:
        print("no skill, block or rule of specmaker is in this project")
    here = ws.root.relative_to(ws.project).as_posix()
    if ws.linked:
        print(f"{here}/ stays: it is the project's record, with its copy of the design. To delete it too: `git rm -r {here}`\n"
              "the program itself, on each machine: `uv tool uninstall ayuna-specmaker`")
        return 0
    print(f"{here}/ and docs/design/ stay: they are the project's record. So do docs/index.md and\n"
          "zensical.toml, because the website shows the design; the specmaker marks in them can go.\n"
          f"To delete the record too: `git rm -r {here} docs/design`\n"
          "the program itself, on each machine: `uv tool uninstall ayuna-specmaker`")
    return 0

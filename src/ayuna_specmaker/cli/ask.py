"""Command: ask, which checks a question and leaves it for a person to sign (design 6.1)."""

from __future__ import annotations

import argparse
from collections.abc import Callable

from pydantic import ValidationError

from ..approvals.mode import mode_of
from ..approvals.statement import not_committed
from ..asks.common import Ask, Prepared, odd_names, pending_file, read_accepts, write_pending
from ..asks.decisions import prepare_amend, prepare_baseline, prepare_mode, prepare_request
from ..asks.design import prepare_design
from ..asks.drop import prepare_drop
from ..asks.rewind import prepare_rewind
from ..asks.sprint import prepare_sprint
from ..evidence.code import open_repo, uncommitted
from ..git.states import NoComparison, Repo
from ..model.seen import remember
from ..model.state import first_problem
from ..model.workspace import Change, Workspace
from ..system.repositories import not_shared
from ..util import die, now

KINDS: dict[str, Callable[[Change, Ask, Repo], Prepared]] = {
    "design": prepare_design, "sprint": prepare_sprint, "request": prepare_request, "rewind": prepare_rewind,
    "amend": prepare_amend, "mode": prepare_mode, "baseline": prepare_baseline, "drop": prepare_drop}


def prepare(c: Change, ask: Ask) -> tuple[Prepared, Repo]:
    """Every check of a question. `ask` and `sign` both run it, so nothing is taken on trust in between."""
    if c.phase == "archived":
        die(f"{c.id} is archived")
    repo = open_repo(c.ws)
    try:
        p = KINDS[ask.action](c, ask, repo)
        if odd := odd_names(repo):
            p.report.err("files", f"a statement can't hold the name of {', '.join(odd[:3])}, because it isn't text: rename it")
        if waiting := not_committed(c):
            p.report.err("approvals", f"the last decision isn't committed yet ({', '.join(waiting)}): commit it first")
    except NoComparison as e:
        die(f"Git can't tell what changed: {e}")
    return p, repo


def cmd_ask(a: argparse.Namespace) -> int:
    c = Workspace.locate(a.root).change(a.id)
    remember(c)
    given = {k: v for k, v in vars(a).items() if k in Ask.model_fields and v is not None}
    given |= {"accept": read_accepts(getattr(a, "accept", None), a.action), "reason": " ".join((a.reason or "").split()),
              "at": now(), "requests": [x.strip().upper() for x in getattr(a, "requests", None) or [] if x.strip()]}
    try:
        ask = Ask.model_validate(given)
    except ValidationError as e:
        die(first_problem(e))
    p, repo = prepare(c, ask)
    print(p.report.render(f"ask {a.action}"))
    if p.needs_commit and (open_files := uncommitted(repo)):
        print(f"note: only committed code is looked at and signed; not committed: {', '.join(open_files[:5])}")
    if not p.report.ok:
        return 1
    show(c.ws, p)
    write_pending(c, ask)
    print(f"waiting in {pending_file(c).relative_to(c.ws.project)}: a person runs `specmaker sign {c.id}`"
          + ("" if mode_of(c) == "signed" else ", or, because this change is unsigned, answers in chat"))
    return 0


def show(ws: Workspace, p: Prepared) -> None:
    print(f"\nTo decide: {p.what}")
    for line in (*p.show, *filter(None, [not_shared(ws)])):
        print(f"  {line}")
    for label, cmd in p.to_read:
        print(f"  a person reads the code of {label}: {cmd}")

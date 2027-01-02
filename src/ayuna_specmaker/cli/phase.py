"""Command: phase, which moves a change to its next phase."""

from __future__ import annotations

import argparse

from ..asks.agreed import agree
from ..checks.closing import check_unsigned, note_accepted
from ..evidence.code import open_repo
from ..git.states import NoComparison
from ..model.seen import remember
from ..model.workspace import Change, Workspace, append_ledger
from ..phases import gate
from ..retro import write_retro
from ..spikes import fixed_backlog
from ..steps import next_step
from ..util import die, write_text
from .settings import save_with_head


def cmd_phase(a: argparse.Namespace) -> int:
    c = Workspace.locate(a.root).change(a.id)
    remember(c)
    if a.back is not None:
        return _send_back(c, a.target, " ".join(a.back.split()))
    lines: list[str] = []
    accepted: dict = {}
    if a.agreed is not None:
        if a.target != "sprint" or c.phase != "scrum":
            die(f"--agreed goes with `phase {c.id} sprint`, from scrum (the change is in {c.phase})")
        try:
            rep, lines = agree(c, " ".join(a.agreed.split()), a.accept, open_repo(c.ws))
        except NoComparison as e:
            die(f"Git can't tell what changed: {e}")
        if rep.ok:
            rep.extend(gate(c, a.target))
    else:
        rep = gate(c, a.target)
        if a.target == "retro" and rep.ok:
            unsigned, accepted = check_unsigned(c, a.accept, f"phase {c.id} retro")
            rep.extend(unsigned)
        elif a.accept:
            die("--accept goes with --agreed, or with retro")
    print(rep.render(f"gate {c.phase} -> {a.target}"))
    if not rep.ok:
        return 1
    note_accepted(c, accepted)
    if a.target == "scrum" and c.kind == "spike":
        write_text(c.p("backlog.md"), fixed_backlog(c))
        lines.append("backlog.md has the one fixed story of a spike")
    if a.target == "retro":
        lines.append(write_retro(c))
    prev = c.phase
    c.state["phase"] = a.target
    if prev == "ideate":
        c.state.update(ideate_done=True, ideate_first=False)
    c.log("phase", f"{prev} -> {a.target}")
    save_with_head(c)
    print("\n".join([*lines, f"{c.id}: phase {prev} -> {a.target}", f"next: {next_step(c)}"]))
    return 0


def _send_back(c: Change, target: str, words: str) -> int:
    """The approach doesn't hold, so the user wants it worked out again. Its reviews start a new count after that."""
    if target not in ("ideate", "propose") or c.phase not in ("accredit", "scrum") or c.state["approval"]:
        die("--back goes to propose or ideate, from accredit or scrum, as long as nobody approved the design; after that it is `amend`")
    if target == "ideate" and (c.track == "lite" or c.kind == "build"):
        die(f"a {c.kind if c.kind == 'build' else 'lite'} change begins in propose")
    if not words:
        die("--back needs the user's words")
    lid = append_ledger(c, "restart", words, target)
    c.log("phase", f"{c.phase} -> {target} (sent back, {lid})")
    c.state.update(phase=target, **({"ideate_done": False} if target == "ideate" else {}))
    save_with_head(c)
    print(f"{c.id}: back in {target} ({lid}); the next review starts a new count\nnext: {next_step(c)}")
    return 0

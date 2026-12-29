"""Command: phase, which moves a change to its next phase."""

from __future__ import annotations

import argparse

from ..asks.agreed import agree
from ..checks.closing import check_unsigned, note_accepted
from ..evidence.code import open_repo
from ..git.states import NoComparison
from ..model.workspace import Workspace
from ..phases import gate
from ..retro import write_retro
from ..spikes import fixed_backlog
from ..steps import next_step
from ..util import die, write_text
from .settings import save_with_head


def cmd_phase(a: argparse.Namespace) -> int:
    c = Workspace.locate(a.root).change(a.id)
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

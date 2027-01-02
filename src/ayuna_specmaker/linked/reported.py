"""What the statements of a finished change say, read from the statements alone: a completion record holds nothing else."""

from __future__ import annotations

from pathlib import Path

from ..approvals.statement import chain_in
from ..model.master import Known


def departures_of(folder: Path) -> list[Known]:
    """The accepted differences that were still open at the last sprint that stands."""
    out = dict[int, list[Known]]()
    for s in (x.said for x in chain_in(folder) if x.said and x.said.verdict == "approved"):
        if s.sprint:
            out[s.sprint.n] = [Known(d.page, d.key, d.text) for d in s.sprint.departures]
        elif s.rewind and s.rewind.sprint:
            out = {n: x for n, x in out.items() if n < s.rewind.sprint}
    return out[max(out)] if out else []


def in_order(folders: list[Path]) -> list[Path]:
    """By their last signature, so that taking them in and checking that gives the same pages."""
    def when(d: Path) -> tuple[str, str]:
        return max((x.said.at for x in chain_in(d) if x.said), default=""), d.name
    return sorted(folders, key=when)

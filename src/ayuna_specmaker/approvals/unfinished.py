"""What a `sign` left behind that was cut off, by a closed terminal for example (design 6.1)."""

from __future__ import annotations

import re
from pathlib import Path

from ..model.workspace import Change, git
from .signature import sig_file


def interrupted(c: Change) -> list[Path]:
    """The files of a last statement that was never carried out, because `sign` was cut off: Git doesn't have it, and the
    change doesn't know of it."""
    last = _last_file(c)
    return [last, sig_file(last)] if last and not recorded(c, last) and _only_here(c, last) else []


def _last_file(c: Change) -> Path | None:
    return max((f for f in c.p("approvals").glob("*.json") if re.fullmatch(r"\d{3,}-[a-z]+\.json", f.name)), default=None)


def recorded(c: Change, f: Path) -> bool:
    """`sign` notes each statement in the change once it has carried it out."""
    return any(h["detail"].endswith(f"({c.rel(f)})") for h in c.state["history"])


def _only_here(c: Change, f: Path) -> bool:
    """No commit holds it, so nobody else can have made it. In the middle of a merge it may be a teammate's."""
    if any(git(c.ws, "rev-parse", "--verify", "--quiet", x) for x in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "REBASE_HEAD")):
        return False
    blob = (git(c.ws, "hash-object", "--", str(f)) or "").strip()
    return bool(blob and git(c.ws, "status", "--porcelain", "--untracked-files=all", "--", str(f))
                and not git(c.ws, "log", "--all", "-1", "--format=%H", f"--find-object={blob}", "--", str(f)))


def cut_off_after(c: Change) -> str:
    """The last statement, if it is carried out but not committed: `sign` has nothing left to do for it."""
    last = _last_file(c)
    return c.rel(last) if last and recorded(c, last) and git(c.ws, "status", "--porcelain", "--untracked-files=all", "--", str(last)) else ""

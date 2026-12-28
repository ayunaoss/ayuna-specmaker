"""Delivery limits: story sizes and their points, sprint capacity, a change's appetite, and the stop rule.

A change created by this version records `sizing: true` and an appetite in change.json. Only such a change is held
to these limits; older changes keep points, and the checks they started with."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from .util import now, strip_comments
from .workspace import Change, project_setting, Workspace

FLAG = "sizing"
# Size is the human effort to review and verify a story. Points are the same thing for trackers and capacity sums.
SIZE_POINTS = {"XS": 1, "S": 2, "M": 3, "L": 5, "XL": 8}
POINTS_SIZE = {1: "XS", 2: "S", 3: "M", 5: "L", 8: "XL", 13: "XL"}
DEFAULT_APPETITE = {"full": 3, "lite": 1}   # sprints
DEFAULT_CAPACITY = 8                        # points per sprint: one L and one M
MAX_ATTEMPTS = 3
MAX_HOURS = 6
READ_CODE = ("M", "L")   # at sign-off a person has read the diff of these; for smaller stories the evidence is enough


def sized(c: Change) -> bool:
    return bool(c.state.get(FLAG))


def whole_number(text: Optional[str]) -> Optional[int]:
    """The number a setting starts with ('8 points (a guess)'), or None if it is not a positive whole number."""
    m = re.match(r"\s*(\d{1,4})(?![\d.,/-])", text or "")
    return int(m.group(1)) if m and int(m.group(1)) > 0 else None


def limit(ws: Workspace, label: str, default: int) -> int:
    """A limit from project.md. Missing or unreadable: the default, never 'no limit'."""
    return whole_number(project_setting(ws, label)) or default


def max_attempts(ws: Workspace) -> int:
    return limit(ws, "Max failed attempts", MAX_ATTEMPTS)


def max_hours(ws: Workspace) -> int:
    return limit(ws, "Max hours per story", MAX_HOURS)


def sprint_capacity(c: Change, backlog_text: str) -> Tuple[int, str]:
    """(points one sprint may hold, problem or ""). backlog.md may state less than project.md, never more."""
    project = limit(c.ws, "Sprint capacity", DEFAULT_CAPACITY)
    m = re.search(r"(?im)^[ \t]*[-*][ \t]*\**Capacity per sprint\**[ \t]*:[ \t]*\**[ \t]*(\S.*)$", strip_comments(backlog_text))
    if not m:
        return project, ""
    own = whole_number(m.group(1))
    if own is None:
        return project, f"cannot read 'Capacity per sprint: {m.group(1)[:40]}'; write a number of points"
    if own > project:
        return project, (f"'Capacity per sprint: {own}' is above the project's {project} points "
                         f"(project.md, 'Sprint capacity'); plan within it, or ask the user to raise it there")
    return own, ""


def smallest_plausible_size(files: int, contracts: int) -> str:
    """A rough floor from what a story touches; used only to warn about a size that looks too small."""
    size = "XS" if files <= 3 else "S" if files <= 6 else "M" if files <= 12 else "L"
    return "M" if contracts and size in ("XS", "S") else size


# ---- the stop rule: repeated failure ends in a question, not in another try

def hours_since(at: str) -> float:
    try:
        t = datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - t).total_seconds() / 3600


def hours_waited(work: dict) -> float:
    """Hours spent waiting for a person, with the wait that is still going on."""
    past, wait = work.get("waited"), work.get("waiting")
    return (past if isinstance(past, (int, float)) else 0.0) + \
        (hours_since(str(wait.get("at"))) if isinstance(wait, dict) else 0.0)


def hours_worked(work: dict) -> float:
    return hours_since(str(work.get("started"))) - hours_waited(work)


def start_wait(work: dict, what: str) -> None:
    """Stop the clock. A second wait replaces the reason and keeps the time the first one began."""
    wait = work.get("waiting")
    work["waiting"] = {"at": wait.get("at") if isinstance(wait, dict) else now(), "what": what}


def end_wait(work: dict) -> None:
    """Work on the story goes on: the wait no longer counts, and the clock runs again."""
    if "waiting" in work:
        work["waited"] = round(hours_waited(work), 3)
        del work["waiting"]


def pause_finished(sprint: dict, finished: List[str]) -> None:
    """A finished story's clock stops, so that verification, sign-off and later stories do not count as its hours."""
    work = sprint.get("work")
    for k in finished:
        w = work.get(k) if isinstance(work, dict) else None
        if isinstance(w, dict) and w.get("started") and not w.get("stopped") and not w.get("waiting"):
            start_wait(w, "finished")


def sizes_at_start(sprint: dict) -> dict:
    sizes = sprint.get("sizes")
    return {k: v for k, v in sizes.items() if isinstance(v, str)} if isinstance(sizes, dict) else {}


def larger_size(a: str, b: str) -> str:
    return max(a, b, key=lambda s: SIZE_POINTS.get(s, 0))


def note_failure(ws: Workspace, work: dict, what: str, timed: bool) -> Optional[str]:
    """Record a failed attempt. Returns the reason to stop, if a limit is reached."""
    work.setdefault("failed", []).append({"at": now(), "what": what})
    if len(work["failed"]) >= max_attempts(ws):
        work["stopped"] = f"{len(work['failed'])} failed attempts"
    return work.get("stopped") or (note_time(ws, work) if timed else None)


def note_time(ws: Workspace, work: dict) -> Optional[str]:
    if not work.get("stopped") and work.get("started") and hours_worked(work) >= max_hours(ws):
        work["stopped"] = f"{max_hours(ws)} hours without finishing"
    return work.get("stopped")


def overdue(ws: Workspace, sprint: dict, unfinished: List[str]) -> List[Tuple[str, str]]:
    """Stories begun, not finished and over the hours limit that no `attempt` has reported yet."""
    work = sprint.get("work")
    return [(k, f"{max_hours(ws)} hours without finishing") for k in unfinished
            if isinstance(work, dict) and isinstance(work.get(k), dict) and not work[k].get("stopped")
            and work[k].get("started") and hours_worked(work[k]) >= max_hours(ws)]


def waiting_work(sprint: dict) -> List[Tuple[str, str]]:
    """[(story, what it waits for)]: the clock of these stories is stopped."""
    work = sprint.get("work")
    return [(k, str(w["waiting"].get("what", "a person"))) for k, w in sorted(work.items())
            if isinstance(w, dict) and isinstance(w.get("waiting"), dict) and not w.get("stopped")] if isinstance(work, dict) else []


def stopped_work(sprint: dict) -> List[Tuple[str, str]]:
    """[(story, 'gates' or 'verifier', reason)] waiting for a person."""
    work = sprint.get("work")
    return [(k, str(w["stopped"])) for k, w in sorted(work.items())
            if isinstance(w, dict) and w.get("stopped")] if isinstance(work, dict) else []


def stop_message(cid: str, target: str, reason: str) -> str:
    return (f"STOP: {target} has reached its limit ({reason}). Do not try again. Tell the user what was tried, what "
            f"still fails and the options, and end your turn. After they answer: "
            f"`attempt {cid} {target} --resume \"<what they decided>\"`")

"""Command: attempt, which counts failures and hours, so that repeated failure ends in a question."""

from __future__ import annotations

import argparse

from ..checks.verifier import code_line, verification_verdict, verifier_findings
from ..model.backlog import parse_backlog
from ..model.workspace import Change, Workspace, active_sprint, append_ledger
from ..sizing import (
    MAX_ATTEMPTS,
    end_wait,
    note_failure,
    note_time,
    pause_finished,
    start_wait,
    stop_message,
    stopped_work,
)
from ..spikes import story_hours
from ..util import die, now, read


def note_stop(c: Change, target: str, was: str | None, why: str | None) -> None:
    """Every stop is a ledger entry, so a signature covers it."""
    if why and why != was:
        append_ledger(c, "stop", f"{target}: {why}", target)


def refuse_if_stopped(c: Change, sprint: dict, target: str) -> None:
    for k, why in stopped_work(sprint):
        if k == target:
            die(stop_message(c.id, k, why), code=1)


def count_verifier(c: Change, sprint: dict, n: int, mark: str) -> None:
    """A report with a Blocker or a Major, and code that changed after it: that was a failed attempt. Each report counts once.
    A Major that the user accepts ends in the signature of the sprint, so one that is still here wasn't accepted."""
    f = c.verification_file(n)
    text = read(f) if f.is_file() else ""
    w = sprint["work"].setdefault("verifier", {})
    found = [*verifier_findings(text, "blocker"), *verifier_findings(text, "major")]
    if not (found or verification_verdict(text) == "FAIL") or code_line(text) in ("", mark) or f.name in (w.get("counted") or []):
        return
    was, what = w.get("stopped"), f"{f.name}: {'; '.join(found) or 'FAIL'}"
    w["counted"] = [*(w.get("counted") or []), f.name]
    note_failure(w, what, None)
    append_ledger(c, "attempt", f"verifier failed, and the code changed after it: {what}", "verifier")
    note_stop(c, "verifier", was, w.get("stopped"))


def finished_stories(c: Change) -> list[str]:
    f = c.p("backlog.md")
    return [k for k, st in parse_backlog(read(f))[0].stories.items() if st.done] if f.is_file() else []


def cmd_attempt(a: argparse.Namespace) -> int:
    """The stop rule: after 3 failed attempts, or 6 hours of work, on one story the agent asks instead of trying again."""
    c = Workspace.locate(a.root).change(a.id)
    n = active_sprint(c)
    if not n:
        die("no sprint is active; attempts are counted while a sprint is being built")
    s = c.state["sprints"][n]
    was = (s["work"].get(a.target) or {}).get("stopped")
    story = a.target not in ("gates", "verifier")
    # a stopped story may have left the sprint since (split or moved): it can still be resumed
    if story and a.target not in s["stories"] and a.target not in s["work"]:
        die(f"'{a.target}' is not a story of sprint {n} ({', '.join(s['stories'])}), 'gates' or 'verifier'")
    all_work = s["work"]
    w = all_work.setdefault(a.target, {})
    note = " ".join((a.failed or a.resume or a.wait or "").split())
    if a.wait is not None:
        if not story:
            die("only a story has a clock to stop; `gates` and `verifier` count failures")
        if not note:
            die("--wait needs what you are waiting for, and from whom")
    if a.resume is not None:
        if not note:
            die("--resume needs what the user decided")
        all_work[a.target] = {"started": now(), "resumed": (w.get("resumed") or 0) + 1, "counted": w.get("counted") or []}
        lid = append_ledger(c, "resumed", f"{a.target} resumed after {w.get('stopped') or 'a pause'}: {note}", a.target)
        c.save()
        print(f"{a.target}: counts start again ({lid})")
        return 0
    if not w.get("stopped"):
        finished = finished_stories(c)
        pause_finished(s, [k for k in finished if k != a.target])
        if a.target in finished:   # finished, and worked on again: the failures still count, the hours start anew
            w["started"] = now()
            w.update(waited=None, waiting=None)
        w["started"] = w.get("started") or now()
        if a.failed is not None:
            if not note:
                die("--failed needs what was tried and what still fails")
            note_failure(w, note, story_hours(c) if story else None)
            if a.target == "verifier" and (f := c.verification_file(int(n))).is_file():      # `gates` doesn't count it again
                w["counted"] = [*(w.get("counted") or []), f.name]
        elif story:
            note_time(w, story_hours(c))
        if a.wait is None:
            end_wait(w)
        elif not w.get("stopped"):
            start_wait(w, note)
    if a.failed is not None and note:
        append_ledger(c, "attempt", f"{a.target} failed: {note}", a.target)
    note_stop(c, a.target, was, w.get("stopped"))
    c.save()
    if w.get("stopped"):
        print(stop_message(c.id, a.target, w["stopped"]))
        return 1
    if a.wait is not None:
        print(f"{a.target}: the clock is stopped, waiting for: {note}. Run `attempt {c.id} {a.target}` "
              f"when work goes on")
        return 0
    print(f"{a.target}: {len(w.get('failed', []))} of {MAX_ATTEMPTS} failed attempts, started {w['started']}")
    return 0

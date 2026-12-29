"""The order of stories and tasks: what needs what is written down, and the script works out the rest (design 4.4).
`b` is a backlog.Backlog and `s` one of its stories."""

from __future__ import annotations

import heapq
import re

from .files import path_named, task_paths
from .util import Report, find_cycle

NEEDS_RE = re.compile(r"\bneeds\s*:\s*(.*?)(?=\s+[\u2014-]\s+(?:files?|owner)\s*:|$)", re.IGNORECASE)
HUMAN_RE = re.compile(r"\bowner\s*:\s*`?human\b", re.IGNORECASE)
RANK = {"must": 0, "should": 1, "could": 2}


def wont(s) -> bool:
    return s.fields.get("priority", "").lower() in ("won't", "wont")


def check_order(b, planned: dict[str, int]) -> Report:
    rep = Report()
    for s in b.stories.values():
        where = f"backlog.md:{s.line} {s.id}"
        if not s.fields.get("depends"):
            rep.err(where, "has no '- **Depends**: ...' line: name the stories it needs, or write 'none'")
        elif not s.depends and not re.match(r"\W*(?:none\b|-\s*$)", s.fields["depends"], re.IGNORECASE):
            rep.err(where, f"'Depends: {s.fields['depends'][:40]}' names no story; write S1, S2..., or 'none'")
        for d in s.depends:
            if d not in b.stories:
                rep.err(where, f"depends on unknown story {d}")
            elif d == s.id:
                rep.err(where, "depends on itself")
            elif wont(b.stories[d]) and not wont(s):
                rep.err(where, f"depends on {d}, which won't be built")
            elif s.id in planned and d in planned and planned[d] > planned[s.id]:
                rep.err("backlog.md", f"{s.id} (sprint {planned[s.id]}) depends on {d} (sprint {planned[d]})")
        _check_tasks(s, rep)
    if ring := find_cycle({sid: s.depends for sid, s in b.stories.items()}):
        rep.err("backlog.md", "dependency cycle: " + " -> ".join(ring))
    else:
        _warn_shared(b, rep)
    return rep


def _check_tasks(s, rep: Report) -> None:
    before: list[str] = []
    for tid, _, text, line in s.tasks:
        where, m = f"backlog.md:{line} {tid}", NEEDS_RE.search(text)
        said = m[1].strip(" .") if m else ""
        if not said:
            rep.err(where, "task has no 'needs:': name the earlier tasks of this story that it needs, or write 'needs: none'")
        needs = re.findall(r"\bT\d+\.\d+\b", said)
        if said and not needs and not re.match(r"none\b", said, re.IGNORECASE):
            rep.err(where, f"'needs: {said[:40]}' names no task; write T{s.id[1:]}.<n>, or 'none'")
        for x in needs:
            if x not in before:
                rep.err(where, f"needs {x}, which " + ("is no earlier task of this story" if x.startswith(f"T{s.id[1:]}.") else
                        "belongs to another story: write that under **Depends**"))
        before.append(tid)


def _warn_shared(b, rep: Report) -> None:
    """Two stories that change the same file, and neither comes after the other."""
    live = [s for s in b.stories.values() if not wont(s)]
    after = {s.id: _all_needs(b, s.id) for s in live}
    for k, one in enumerate(live):
        for other in live[k + 1:]:
            if other.id in after[one.id] or one.id in after[other.id]:
                continue
            mine, theirs = task_paths(one), task_paths(other)
            if both := sorted({x for x in mine if path_named(x, theirs)} | {x for x in theirs if path_named(x, mine)}):
                rep.warn("backlog.md", f"{one.id} and {other.id} both change {', '.join(both[:3])}: say under **Depends** which one goes first")


def _all_needs(b, sid: str) -> set[str]:
    out, todo = set[str](), list(b.stories[sid].depends)
    while todo:
        if (x := todo.pop()) in b.stories and x not in out:
            out.add(x)
            todo += b.stories[x].depends
    return out


def story_order(b, n: int) -> list[str]:
    """How the stories of a sprint are built: needs first, then priority, then position in the Sprint Plan."""
    ids = [x for x in b.plan.get(n, []) if x in b.stories]
    waits = {x: _all_needs(b, x) & set(ids) - {x} for x in ids}
    rank = {x: (RANK.get(b.stories[x].fields.get("priority", "").lower(), len(RANK)), k) for k, x in enumerate(ids)}
    ready, out = [(rank[x], x) for x in ids if not waits[x]], list[str]()
    heapq.heapify(ready)
    while ready:
        out.append(heapq.heappop(ready)[1])
        for y in ids:
            if out[-1] in waits[y]:
                waits[y].discard(out[-1])
                if not waits[y]:
                    heapq.heappush(ready, (rank[y], y))
    return out + [x for x in ids if x not in out]


def is_human(task: str) -> bool:
    """A task that a person does; the agent neither does nor ticks it."""
    return bool(HUMAN_RE.search(task))


def left_to_do(s) -> list[str]:
    """The open tasks of the agent."""
    return [t[0] for t in s.tasks if not t[1] and not is_human(t[2])]


def current_story(b, n: int):
    """The story to build now: the first in order with an open task for the agent. None when all are built."""
    return next((b.stories[x] for x in story_order(b, n) if left_to_do(b.stories[x])), None)

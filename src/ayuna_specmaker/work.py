"""Building a sprint: the work packet of the current story, and ticking what is finished (design 11.3)."""

from __future__ import annotations

import re

from .checks.sprint import outside_files, parse_deviations, sprint_deviations
from .evidence.code import open_repo, sprint_code
from .files import path_named, task_paths
from .forms import log_progress
from .git.compare import Code
from .git.states import NoComparison
from .markdown import scan, text_lines
from .model.backlog import Backlog, Story
from .model.named import find_part
from .model.workspace import Change, active_sprint
from .plan_order import current_story, is_human, left_to_do, story_order
from .sizing import end_wait, hours_worked, start_wait, stop_message
from .spikes import story_hours
from .steps import plan
from .util import die, now, read, write_text

RULES = """\
- One test for each scenario, written first, with the ID in its name. Then exactly what the design says, and nothing else.
- Another file, or anything the design leaves open and others can observe: ask the user first, then record it under Deviations.
- `next {id} --done <tasks>` ticks what is finished and passing. `attempt {id} {story} --failed "<what>"` after each fix that didn't work.
- This is a start, not a limit: read more of the design when you need it."""


def packet(c: Change) -> str:
    """Everything the current story needs, in one text; "" when no story is open."""
    n = int(active_sprint(c) or 0)
    b = plan(c)
    s = current_story(b, n) if n else None
    if not s:
        return ""
    sprint = c.state["sprints"][str(n)]
    said = ", ".join(f"{label} {', '.join(x)}" for label, x in (("covers", s.covers), ("repairs", s.repairs), ("removes", s.removes), ("needs", s.depends)) if x)
    out = [f"## Work packet: {s.id} - {s.title}", "",
           f"Sprint {n}, run {sprint['run']}, size {s.size or '?'}{'; ' + said if said else ''}. The sprint began at commit {sprint['base_sha'][:12]}.", "",
           "### Tasks", "", *(f"- [{'x' if done else ' '}] {tid} {text}" + (" (only the user does and ticks this one)" if is_human(text) else "")
                              for tid, done, text, _ in s.tasks), ""]
    named = [x.strip() for x in s.design]
    for rid in dict.fromkeys(x.rsplit(".", 1)[0] for x in (*s.covers, *s.repairs)):
        if rid not in named and (part := find_part(c, rid)):
            out += [f"### Scenarios of {part.title}", "", _only(part.text, [*s.covers, *s.repairs]), ""]
    for name in [*named, *(x for x in s.removes if x not in named)]:
        part = find_part(c, name)
        out += [f"### Design: {part.title if part else name}", "", part.text if part else "not found: read the record", ""]
    files = sorted({p for x in _allowed(b, n, s, sprint) for p in task_paths(x)})
    out += ["### Files you may change", "", *(f"- {f}" for f in files), *(f"- recorded deviation: {x}" for x in sprint_deviations(c, n)), "",
            "### Rules", "", RULES.format(id=c.id, story=s.id)]
    return "\n".join(out)


def _only(text: str, scenarios: list[str]) -> str:
    """A requirement with just these scenarios of it."""
    out, shown = list[str](), True
    for x in scan(text):
        if x.shape.level == 4 and x.shape.title.startswith("Scenario:"):
            shown = any(f"[{sc}]" in x.shape.title for sc in scenarios)
        out += [x.text] if shown else []
    return "\n".join(out).strip()


def _allowed(b: Backlog, n: int, s: Story, sprint: dict) -> list[Story]:
    """The current story and those built before it. In a rerun all: their code is there already."""
    every = [b.stories[x] for x in story_order(b, n)]
    return every if sprint["run"] > 1 else [x for x in every if x.id == s.id or not left_to_do(x)]


def mark_done(c: Change, wanted: list[str]) -> list[str]:
    """Tick these tasks of the current story, log them, and move the clock on. Returns what to print."""
    n = int(active_sprint(c) or 0)
    if not n:
        die(f"no sprint of '{c.id}' is active: tasks are ticked while one is built")
    b, sprint = plan(c), c.state["sprints"][str(n)]
    s = current_story(b, n)
    if not s:
        die(f"every story of sprint {n} is built; open tasks of the user are ticked by the user")
    if not c.sprint_file(n).is_file():
        die(f"{c.rel(c.sprint_file(n))} is missing: restore it from Git, or `sprint-start {c.id} {n}` writes a new one")
    tasks = list(dict.fromkeys(x.strip(" ,").upper() for x in wanted))
    _check_tasks(s, n, tasks)
    left = [x for x in left_to_do(s) if x not in tasks]
    work = sprint["work"].setdefault(s.id, {})
    if work.get("stopped"):
        die(stop_message(c.id, s.id, work["stopped"]), code=1)
    if left and work.get("started") and hours_worked(work) >= story_hours(c):
        die(f"{s.id} is over its {story_hours(c):g} hours: `attempt {c.id} {s.id}` records the stop, then ask the user", code=1)
    code = _check_files(c, n, b, s, sprint)
    _tick(c, tasks)
    touched = [f for f in sorted(code) if path_named(f, task_paths(s))]
    log_progress(c, n, f"{s.id}: {', '.join(tasks)} done" + (f"; files of the story changed so far: {', '.join(touched)}" if touched else ""),
                 closed="" if left else s.id)
    end_wait(work)
    out = [f"{', '.join(tasks)} done, noted in {c.rel(c.sprint_file(n))}"]
    if left:
        c.save()
        return [*out, f"{s.id} still has: {', '.join(left)}"]
    b = plan(c)
    mine = [t[0] for t in b.stories[s.id].tasks if not t[1]]
    if work.get("started"):
        start_wait(work, f"the user's own task {', '.join(mine)}" if mine else "finished")
    out.append(f"{s.id} is built" + (f"; {', '.join(mine)} is for the user" if mine else ""))
    if follows := current_story(b, n):
        start_clock(sprint, follows.id)
        out.append(f"{follows.id} is next, and its clock runs")
    c.log("story", f"{s.id} built")
    c.save()
    return out


def start_clock(sprint: dict, story: str) -> None:
    work = sprint["work"].setdefault(story, {})
    work["started"] = work.get("started") or now()
    end_wait(work)


def _check_tasks(s: Story, n: int, tasks: list[str]) -> None:
    there = {t[0]: t for t in s.tasks}
    for x in tasks:
        if x not in there:
            die(f"{x} is no task of {s.id}, the story that is being built ({', '.join(there)}); sprint {n} goes on in order")
        if is_human(there[x][2]):
            die(f"{x} is a task of the user, who ticks it themself")
        if there[x][1]:
            die(f"{x} is ticked already")


def _check_files(c: Change, n: int, b: Backlog, s: Story, sprint: dict) -> Code:
    """The sprint's code so far, also what isn't committed. Every file belongs to a story that is or was built, or is
    a recorded deviation."""
    if parse_deviations(c, n)[2]:
        die(f"{c.rel(c.sprint_file(n))} has an open question under Deviations ('- [ ]'): settle it with the user first")
    repo = open_repo(c.ws)
    try:
        code = sprint_code(c, repo, sprint, repo.files_on_disk())
    except NoComparison as e:
        die(f"Git can't tell what this sprint changed: {e}")
    if other := outside_files(c, n, _allowed(b, n, s, sprint), code):
        die(f"changed, and in no task of {s.id} or of a story built before it: {', '.join(other[:10])}. Revert, or ask the user and record "
            f"it under Deviations in {c.rel(c.sprint_file(n))}")
    return code


def _tick(c: Change, tasks: list[str]) -> None:
    f = c.p("backlog.md")
    lines = text_lines(read(f))
    at = {t[0]: t[3] for s in plan(c).stories.values() for t in s.tasks}
    for x in tasks:
        k = at[x] - 1
        lines[k] = re.sub(r"\[[ ~]\]", "[x]", lines[k], count=1)
    write_text(f, "".join(lines))

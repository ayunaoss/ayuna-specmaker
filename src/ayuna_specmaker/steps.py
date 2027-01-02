"""The next step of a change, and the guides for it."""

from __future__ import annotations

import re
from typing import NamedTuple

from .approvals.statement import last_statement, not_committed
from .checks.impact import confirmations
from .checks.reviews import check_reviews, needed_lenses
from .model.backlog import Backlog, parse_backlog
from .model.reports import complete, report_text
from .model.roadmap import ROADMAP_FILE
from .model.state import DESIGNS, NO_PLAN
from .model.versions import fingerprint, of_this_count, stage_of, versions
from .model.workspace import Change, active_sprint
from .needs import edited_after, unapproved
from .phases import next_sprint
from .plan_order import current_story, is_human
from .ready import why_waiting
from .sizing import overdue, stopped_work
from .spikes import story_hours
from .util import Report, read


class Step(NamedTuple):
    text: str                       # <id> stands for the change
    guides: tuple[str, ...] = ()


def quoted(text: str) -> str:
    """In double quotes, so that a shell takes it as it is."""
    return '"' + re.sub(r'([\\"$`])', r"\\\1", text) + '"'


def next_step(c: Change) -> str:
    return step(c).text.replace("<id>", c.id)


def step(c: Change) -> Step:
    s = _step(c)
    return s._replace(guides=(*s.guides, "spikes")) if c.kind == "spike" and s.guides[:1] == (c.phase,) else s


def _step(c: Change) -> Step:
    if c.p("pending.json").is_file():
        return Step("A person runs `sign <id>`: a question waits for their decision.", ("deciding",))
    if not_committed(c):
        return Step("Commit the last decision (approvals/) before more work.", ("deciding",))
    if why := edited_after(c):
        return Step(f"{ROADMAP_FILE} {why}.", ("roadmap",))
    asked, reqs = unapproved(c), c.state["requests"]
    if blockers := sorted(k for k, r in reqs.items() if r["status"] == "parked" and r["blocker"]):
        return Step(f"Triage blocker request(s) {', '.join(blockers)} now: `impact <id>`, then `ask <id> request`.", ("requests",))
    if c.phase in ("ideate", "propose", "accredit", "scrum"):
        return _design(c, asked)
    if to_apply := ",".join(sorted(k for k, r in reqs.items() if r["status"] == "amend")):
        return Step(f"Apply {to_apply}: if needed `ask <id> rewind`, then `amend <id> --cr {to_apply} --to ideate|propose --reason \"<why>\"`.", ("amending",))
    parked = sorted(k for k, r in reqs.items() if r["status"] == "parked")
    if c.phase == "sprint":
        return _sprint(c, parked, asked)
    if c.phase == "retro":
        if parked:
            return Step(f"Decide the parked requests {', '.join(parked)} together (`cr list`, `ask <id> request`) before the archive.", ("requests",))
        if why := why_waiting(c):
            return _wait("this change can be archived", why)
        return Step("Complete retro.md, review `archive <id> --dry-run` with the user, then `archive <id>`.", ("retro",))
    return Step(f"Finishing <id> was cut off before its folder moved: restore `{c.dir.relative_to(c.ws.project).as_posix()}` and `docs/design` from Git, and remove the new files that `git status` shows there, but keep a copy of a retro.md that wasn't committed. Then run it again.")


def _design(c: Change, asked: Report) -> Step:
    ph, review = c.phase, "`check <id> --prepare-review`"
    if ph in ("ideate", "propose") and c.kind != "build" and not confirmations(c) and not (c.kind == "roadmap" and asked.ok):
        return Step("Settle the impact (section 2) with the user first: `impact <id>`, then `impact <id> --confirm \"<their words>\"`.", (ph, "impact"))
    if c.kind == "roadmap":
        return Step("The rows are signed: `archive <id>`." if asked.ok else f"Settle sections 1 to 5 and {ROADMAP_FILE} with the user, "
                    f"have the challenger review them ({review}), then `ask <id> design`.", ("ideate", "roadmap"))
    if ph == "ideate":
        return Step("Settle sections 1 to 5 of the record with the user" + (f", have the challenger review them ({review})" if c.kind in DESIGNS else "")
                    + ", then `phase <id> propose`.", (ph,))
    if ph == "propose" and c.kind == "build":
        return Step("Complete build.md: the rows of Components, then Build. It decides nothing. Then `phase <id> accredit`.", (ph, "building"))
    if ph == "propose":
        return Step(f"Complete the record{' up to Experiment' if c.kind == 'spike' else ', sections 6 to 8 last'}, then `phase <id> accredit`.", (ph,))
    if ph == "accredit":
        if c.kind in NO_PLAN:
            return Step("`phase <id> retro`." if asked.ok else "", (ph,)) if asked.ok else _reviewing(c, "show the user the corrections (`check <id> --prepare-review` prints them), then `ask <id> design`")
        return _reviewing(c, "show the user the corrections (`check <id> --prepare-review` prints them), then `phase <id> scrum`")
    if asked.ok:
        return Step("The design and the plan are approved: `phase <id> sprint`.", (ph,))
    if c.kind == "spike":
        return Step("The plan is written. Ask the user, and `phase <id> sprint --agreed \"<their words>\"`.", (ph,))
    return Step("Build backlog.md with the sprint plan, then " + (
        "`ask <id> design`." if c.track == "full" else "ask the user, and `phase <id> sprint --agreed \"<their words>\"`."), (ph,))


def _reviewing(c: Change, then: str) -> Step:
    """Where a review stands, so that an agent that comes back needn't guess."""
    found = versions(c)
    if not found or found[-1].stage != stage_of(c) or found[-1].fingerprint != fingerprint(c):
        return Step("Have the design reviewed: once in a session `doctor --isolation start`, then `check <id> --prepare-review`, and start the reviewers that it names.", ("accredit", "reviewing"))
    last = found[-1]
    if missing := [x for x in needed_lenses(c, of_this_count(c, found)) if not complete(report_text(c, last.round, x))]:
        return Step(f"Round {last.round} waits for the reports of {', '.join(missing)}: start a fresh reviewer for each that isn't running (`guide reviewing`).", ("accredit", "reviewing"))
    if wrong := check_reviews(c, at_ask=False).errors:
        return Step(f"Round {last.round} is complete, and {len(wrong)} point(s) are open: settle them with the user (`guide converging`), then `check <id> --prepare-review`. First: {wrong[0].split(': ', 1)[-1]}", ("accredit", "converging"))
    return Step(f"The reviews are settled: {then}.", ("accredit",))


def _sprint(c: Change, parked: list[str], asked: Report) -> Step:
    if not asked.ok:
        return Step("The design or the plan changed after it was approved: put it back, `amend`, or `ask <id> design`.", ("amending",))
    if n := active_sprint(c):
        if at := stopped(c, n):
            return Step(f"Stop: {at[0]} has reached its limit ({at[1]}). Tell the user what was tried, what still fails and the options. After they "
                        f"answer: `attempt <id> {at[0]} --resume \"<what they decided>\"`.", ("sizing",))
        last = last_statement(c)
        if last and (last.action, last.verdict, last.wrong) == ("sprint", "rejected", "design"):
            return Step(f"Sprint {n} was rejected because the design is wrong: `amend <id> --reason {quoted(last.reason)}`, then correct it.", ("amending",))
        return _build(c, int(n))
    if parked:
        return Step(f"Sprint boundary: decide the parked requests {', '.join(parked)} together (`cr list`, `ask <id> request`) before the next sprint.",
                    ("requests",))
    if n := next_sprint(c):
        if why := why_waiting(c, start=True):
            return _wait(f"sprint {n} can start", why)
        st = c.state["sprints"].get(str(n), {}).get("status")
        return Step(f"Start sprint {n}{f' (it was {st})' if st else ''}: `sprint-start <id> {n}`.", ("sprint",))
    return Step("All sprints are signed: `phase <id> retro`.", ("verify",))


def _wait(until: str, why: list[str]) -> Step:
    return Step(f"Before {until}: " + "; ".join(x.split(": ", 1)[-1] for x in why) + ".", ("amending",) if any(x.startswith("out of date") for x in why) else ("roadmap",))


def _build(c: Change, n: int) -> Step:
    """What an active sprint waits for: a story, a person's task, or its proof."""
    b = plan(c)
    if s := current_story(b, n):
        return Step(f"Build {s.id} of sprint {n}; `next <id> --done <tasks>` ticks what is finished.", ("sprint",))
    if mine := human_tasks(b, n):
        return Step(f"Sprint {n} waits for the user's own tasks: {', '.join(mine)}. They tick them in backlog.md.", ("sprint",))
    if why := why_waiting(c):
        return _wait(f"sprint {n} can be signed", why)
    return Step(f"Verify sprint {n}: complete its file, `gates <id> {n}`, the verifier, then `ask <id> sprint {n}`.", ("verify",))


def stopped(c: Change, n: str) -> tuple[str, str] | None:
    """What the active sprint can't go on with until the user decides: its current story, or else its gates or verifier."""
    sprint, s = c.state["sprints"][n], current_story(plan(c), int(n))
    targets = (s.id,) if s else ("gates", "verifier")
    return next((x for x in (*stopped_work(sprint), *(overdue(sprint, [s.id], story_hours(c)) if s else [])) if x[0] in targets), None)


def plan(c: Change) -> Backlog:
    f = c.p("backlog.md")
    return parse_backlog(read(f))[0] if f.is_file() else Backlog()


def human_tasks(b: Backlog, n: int) -> list[str]:
    """Open tasks of a sprint that only a person can do."""
    return [t[0] for x in b.plan.get(n, []) if x in b.stories for t in b.stories[x].tasks if not t[1] and is_human(t[2])]

"""Is the plan whole, within its limits, and only about what the design names?"""

from __future__ import annotations

import re
import shlex

from ..documents import outside_boundary
from ..files import skip_path, task_paths
from ..model.backlog import Backlog, Story, parse_backlog
from ..model.building import before, load_record
from ..model.named import FORMS, find_part
from ..model.parts import regression_checks
from ..model.workspace import Change
from ..plan_order import check_order
from ..rows import own_row
from ..sizing import POINTS_SIZE, READ_CODE, SIZE_POINTS, larger_size, smallest_plausible_size, sprint_capacity
from ..specs import delta_scenarios, load_living, removed_reqs
from ..spikes import fixed_backlog
from ..system.contracts import breaking_users, contracts_in, undeclared_contracts
from ..system.delta import change_unowned, effective_system, living_before
from ..system.map import owners_of
from ..util import Report, read

FIB = {1, 2, 3, 5, 8, 13}
PRIORITIES = {"must", "should", "could", "won't", "wont"}


def check_size(rep: Report, where: str, s: Story, planned: bool) -> None:
    """`**Size**` (XS to L), or `**Points**` for teams that keep them. An XL story is split, not planned."""
    size, pts = s.fields.get("size", ""), s.fields.get("points", "")
    if not size and not pts:
        rep.err(where, "missing **Size** (XS, S, M or L)")
    if size and size.upper() not in SIZE_POINTS:
        rep.err(where, f"size '{size}' must be XS, S, M or L")
    elif pts and not (pts.isdigit() and int(pts) in FIB):
        rep.err(where, f"points '{pts}' must be one of 1,2,3,5,8,13")
    elif size and pts and POINTS_SIZE[int(pts)] != size.upper():
        rep.err(where, f"size {size.upper()} and {pts} points disagree ({pts} is {POINTS_SIZE[int(pts)]}); keep only **Size**")
    elif s.size == "XL" and planned:
        rep.err(where, f"XL ({s.points} points) is too large to review safely: split the story")


def sprint_load(b: Backlog, n: int) -> int:
    return sum(b.stories[x].points for x in b.plan.get(n, []) if x in b.stories)


def check_limits(change: Change, b: Backlog, text: str) -> Report:
    """The plan fits the sprint capacity and the change's agreed appetite."""
    rep = Report()
    cap, problem = sprint_capacity(change, text)
    if problem:
        rep.err("backlog.md", problem)
    sprints = change.state["sprints"]
    for n in sorted(b.plan):
        load = sprint_load(b, n)
        if load > cap and sprints.get(str(n), {}).get("status") != "signed-off":
            rep.err("backlog.md", f"sprint {n} holds {load} points, and its capacity is {cap}: move or split stories")
    appetite = change.state["appetite"]
    if len(b.plan) > appetite:
        rep.err("backlog.md", f"the plan has {len(b.plan)} sprints, and the agreed appetite is {appetite}: cut the plan, "
                f"or ask the user whether the change is worth more (`set {change.id} appetite {len(b.plan)}`)")
    row = own_row(change)
    if row and len(b.plan) > row.sprints:
        rep.err("backlog.md", f"the plan has {len(b.plan)} sprints, and this feature's row of the roadmap says {row.sprints}: cut the plan, or agree with "
                "the user to raise the row; `sign` shows the old and the new figure")
    for s in b.stories.values():
        files, contracts = footprint(change, s)
        least = smallest_plausible_size(files, contracts)
        if s.size and not s.wont and SIZE_POINTS[s.size] < SIZE_POINTS[least]:
            rep.err(f"backlog.md:{s.line} {s.id}", f"size {s.size} is too small for {files} file(s)"
                    + (f" and {contracts} contract(s)" if contracts else "") + f", which a person must be able to review: it is at least {least}, or split the story")
    return rep


def regression_due(c: Change, b: Backlog, n: int) -> list[str]:
    """What must work when sprint n is signed: the checks of section 2, and what is broken today from the sprint of the
    story that repairs it."""
    repaired: dict[str, int] = {}
    for k, ids in b.plan.items():
        for sc in (x for sid in ids if sid in b.stories for x in b.stories[sid].repairs):
            repaired[sc] = max(k, repaired.get(sc, 0))
    names = dict.fromkeys([*regression_checks(load_record(c))[0], *repaired])
    return [x for x in names if repaired.get(x, 0) <= n]


def footprint(change: Change, s: Story) -> tuple[int, int]:
    """(files, existing contracts) a story's tasks touch: how far its review reaches."""
    paths = sorted(set(task_paths(s)))
    return len(paths), len(contracts_in(paths, living_before(change)[0]))


def stories_to_read(c: Change, b: Backlog, n: int, deviated: list[str]) -> list[tuple[str, str]]:
    """[("S1 (M)", git command)]: the stories of sprint n whose code a person reads before signing it.

    The size counts as the larger of now and when the sprint started. The diff runs from before the change's first
    code: a rerun or a moved story must not hide code that nobody has read.
    `deviated`: files changed outside the tasks, shown with every story."""
    began, out = (c.state["sprints"].get(str(n)) or {}).get("sizes", {}), []
    for sid in b.plan.get(n, []):
        s = b.stories.get(sid)
        size = larger_size(s.size, began.get(sid, "")) if s else ""
        if s and size in READ_CODE:
            files = " ".join(shlex.quote(x) for x in sorted(set(task_paths(s) + deviated)))
            out.append((f"{sid} ({size})", f"git diff {c.state['first_commit'] or '<base>'} -- {files}"))
    return out


def check_backlog(change: Change) -> tuple[Report, Backlog | None]:
    rep = Report()
    f = change.p("backlog.md")
    if not f.is_file():
        rep.err("backlog.md", "missing")
        return rep, None
    text = read(f)
    b, prep = parse_backlog(text)
    for e in prep.errors:
        rep.err("backlog.md", e)
    if change.kind == "spike":
        if re.sub(r"\[[ xX~]\]", "[ ]", text) != fixed_backlog(change):
            rep.err("backlog.md", "a spike has one fixed story, and only its boxes are ticked: delete the file and run "
                    f"`phase {change.id} scrum` again, or restore it from Git")
        return rep, b
    _check_groups(b, rep)
    _check_coverage(change, b, rep)
    where_planned = _check_plan(b, rep)
    if b.plan:
        rep.extend(check_limits(change, b, text))
    rep.extend(check_order(b, where_planned))
    _check_files(change, b, rep)
    return rep, b


def _check_groups(b: Backlog, rep: Report) -> None:
    if not b.stories:
        rep.err("backlog.md", "no stories found ('#### S1 - <story>')")
    # the roadmap milestone is the epic and the change the feature; where a plan has its own, none may be empty
    for eid, title in b.epics.items():
        if not any(st.epic == eid for st in b.stories.values()):
            rep.err("backlog.md", f"epic {eid} ({title}) has no stories")
    for fid, (title, _) in b.features.items():
        if not any(st.feature == fid for st in b.stories.values()):
            rep.err("backlog.md", f"feature {fid} ({title}) has no stories")


def _check_story(change: Change, s: Story, rep: Report) -> None:
    """What can be said of one story without the others."""
    where = f"backlog.md:{s.line} {s.id}"
    check_size(rep, where, s, not s.wont)
    pri = s.fields.get("priority", "").lower()
    if pri not in PRIORITIES:
        rep.err(where, f"**Priority** is {f"'{pri}'" if pri else 'missing'}; write Must, Should, Could or Won't")
    if not s.covers and not s.removes and s.fields.get("type", "story").lower() not in ("enabler", "chore"):
        rep.err(where, "**Covers** lists no scenario IDs (mark **Type**: enabler|chore if it covers none, "
                "or list **Removes** for a story that deletes a requirement)")
    if not s.design and not s.wont:
        rep.err(where, f"missing **Design**, the parts of the design it builds: {FORMS}")
    for name in s.design:
        if not find_part(change, name):
            rep.err(where, f"**Design** names '{name}', which neither the record nor the master has; write {FORMS}")
    if not s.tasks:
        rep.err(where, "no tasks ('- [ ] T<story>.<n> <imperative> - files: <paths> - needs: none')")
    for tid, _, text, line in s.tasks:
        if not re.search(r"\bfiles?\s*:\s*[^\s-]", text, re.IGNORECASE):
            rep.err(f"backlog.md:{line} {tid}", "task has no 'files:' boundary")


def _check_coverage(change: Change, b: Backlog, rep: Report) -> None:
    """Every scenario and every removed requirement of the record has a story, and stories name nothing else."""
    scen, known = delta_scenarios(change), {sid for _, r in load_living(change.ws, before(change).pages).values() for sid, _, _ in r.scenarios}
    removed = removed_reqs(change)
    removing, covered = set[str](), set[str]()
    wont_only: dict[str, list[str]] = {}
    for s in b.stories.values():
        where = f"backlog.md:{s.line} {s.id}"
        _check_story(change, s, rep)
        for rid in s.removes:
            if rid not in removed:
                rep.err(where, f"**Removes** [{rid}], which section 8 of the record does not remove")
            elif not s.wont:
                removing.add(rid)
        for sc in s.covers:
            if sc not in scen:
                rep.err(where, f"covers unknown scenario {sc}")
            if s.wont:
                wont_only.setdefault(sc, []).append(s.id)
            else:
                covered.add(sc)
        for sc in s.repairs:
            if sc not in scen and sc not in known:
                rep.err(where, f"**Repairs** {sc}, which neither the master design nor section 8 of the record has")
    for sc, (rid, title) in sorted(scen.items()):
        if sc in covered:
            continue
        if sc in wont_only:
            rep.err("backlog.md", f"scenario {sc} of [{rid}] is covered only by Won't stories "
                    f"({', '.join(wont_only[sc])}): plan a story for it, or remove the scenario from the record "
                    f"(a design change: `amend`)")
        else:
            rep.err("backlog.md", f"scenario {sc} ({title}) of [{rid}] is not covered by any story")
    for rid, cap in sorted(removed.items()):
        if rid not in removing:
            rep.err("backlog.md", f"removed requirement [{rid}] ({cap}) has no story that deletes its code and tests: "
                    f"add one with '**Removes**: {rid}'")


def _check_plan(b: Backlog, rep: Report) -> dict[str, int]:
    """Story -> its sprint."""
    where_planned: dict[str, int] = {}
    if not b.plan:
        rep.err("backlog.md", "no '## Sprint Plan' table with rows '| 1 | <goal> | S1, S2 |'")
        return where_planned
    for n, ids in sorted(b.plan.items()):
        if not ids:
            rep.err("backlog.md", f"sprint {n} has no stories")
        for sid in ids:
            if sid not in b.stories:
                rep.err("backlog.md", f"sprint {n} lists unknown story {sid}")
            elif b.stories[sid].wont:
                rep.err("backlog.md", f"sprint {n} lists {sid}, which is marked Won't: take it out of the plan, or give it another priority")
            elif sid in where_planned:
                rep.err("backlog.md", f"{sid} planned in sprints {where_planned[sid]} and {n}")
            else:
                where_planned[sid] = n
    if sorted(b.plan) != list(range(1, len(b.plan) + 1)):
        rep.err("backlog.md", f"sprints must be numbered 1..{len(b.plan)} without gaps")
    for sid, s in b.stories.items():
        if sid not in where_planned and not s.wont:
            rep.err("backlog.md", f"{sid} is not in any sprint (or mark **Priority**: Won't)")
    return where_planned


def _check_files(change: Change, b: Backlog, rep: Report) -> None:
    """The files of the tasks: inside the File boundary, in a component, and with every contract declared."""
    files = {sid: [x for x in task_paths(s) if not skip_path(x, change.ws)] for sid, s in b.stories.items()}
    for sid, paths in files.items():
        for p in outside_boundary(change, paths) if not b.stories[sid].wont else ():
            rep.err("backlog.md", f"{sid}: '{p}' is not in the approved File boundary (section 7 of the record); plan only the "
                    f"files listed there, or change the design (`amend` once it is approved)")
    for sid, paths in files.items():
        stray = change_unowned(change, paths, False)
        if stray is None:
            rep.err("backlog.md", f"task files not checked against the system map: it does not merge with "
                    f"this change (`check {change.id} system`)")
            return
        for p in stray:
            rep.err("backlog.md", f"{sid}: '{p}' is in no component and no shared path; add the component "
                    f"to section 8 of {change.id}'s record, or list the path under '## Shared Paths' in project.md")
    for sid, paths in files.items():
        for key in undeclared_contracts(change, paths):
            rep.err("backlog.md", f"{sid} changes contract '{key}', which the record does not declare: `amend` "
                    f"the design with '- {key}: compatible' or 'breaking (D<n>)' under Contracts in section 7")
    broken = breaking_users(change)
    m = effective_system(change)[0] if broken else None
    tasked = owners_of([x for s in b.stories.values() for x in task_paths(s)], m)
    for key, users in sorted(broken.items()):
        for u in users:
            if u not in tasked:
                rep.err("backlog.md", f"'{u}' uses '{key}', which this change breaks, but no task changes "
                        f"'{u}': add a story that updates it in this change")

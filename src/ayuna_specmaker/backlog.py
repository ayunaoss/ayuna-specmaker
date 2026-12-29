"""Backlog parsing and checks, and the plan approval digest."""

from __future__ import annotations

import re
import shlex

from .documents import outside_boundary
from .files import SCENARIO_ID_RE, skip_path, task_paths
from .markdown import OPEN_BLOCK, scan, strip_comments, unclosed
from .model.parts import regression_checks
from .model.record import load_record
from .plan_order import check_order
from .rows import own_row
from .sizing import (
    POINTS_SIZE,
    READ_CODE,
    SIZE_POINTS,
    larger_size,
    smallest_plausible_size,
    sprint_capacity,
)
from .specs import delta_scenarios, load_living, removed_reqs
from .spikes import fixed_backlog
from .system.contracts import breaking_users, contracts_in, undeclared_contracts
from .system.delta import change_unowned, effective_system
from .system.map import living_system, owner_of
from .util import ID_RE, Report, read
from .workspace import Change

EPIC_RE = re.compile(r"^##\s+(E\d+)\s*[-:—–]\s*(.+?)\s*$")
FEAT_RE = re.compile(r"^###\s+(F\d+)\s*[-:—–]\s*(.+?)\s*$")
STORY_RE = re.compile(r"^####\s+(S\d+)\s*[-:—–]\s*(.+?)\s*$")
TASK_RE = re.compile(r"^\s*[-*]\s+\[([ xX~])\]\s+(T(\d+)\.(\d+))\b\s*(.*)$")
FIELD_RE = re.compile(r"^\s*[-*]\s+\*\*(Points|Priority|Depends|Covers|Removes|Type|Repairs|Size)\*\*\s*:\s*(.*)$", re.IGNORECASE)
H2_RE = re.compile(r"^##\s+")
FIB = {1, 2, 3, 5, 8, 13}
PRIORITIES = {"must", "should", "could", "won't", "wont"}


class Story:
    def __init__(self, sid: str, title: str, line: int, epic: str | None, feature: str | None) -> None:
        self.id = sid
        self.title = title
        self.line = line
        self.epic = epic
        self.feature = feature
        self.fields: dict[str, str] = {}
        self.tasks: list[tuple[str, bool, str, int]] = []  # (id, done, text, line)

    @property
    def covers(self) -> list[str]:
        return SCENARIO_ID_RE.findall(self.fields.get("covers", ""))

    @property
    def removes(self) -> list[str]:
        return re.findall(r"\b(" + ID_RE + r")\b(?!\.\d)", self.fields.get("removes", ""))

    @property
    def repairs(self) -> list[str]:
        """Scenarios that are broken today, and work from this story on."""
        return SCENARIO_ID_RE.findall(self.fields.get("repairs", ""))

    @property
    def size(self) -> str:
        """The stated size, or the one its points stand for."""
        size, pts = self.fields.get("size", "").upper(), self.fields.get("points", "")
        return size if size in SIZE_POINTS else POINTS_SIZE.get(int(pts), "") if pts.isdigit() else ""

    @property
    def points(self) -> int:
        """The stated points, or the ones its size stands for."""
        pts = self.fields.get("points", "")
        return int(pts) if pts.isdigit() else SIZE_POINTS.get(self.size, 0)

    @property
    def depends(self) -> list[str]:
        return re.findall(r"\bS\d+\b", self.fields.get("depends", ""))

    @property
    def done(self) -> bool:
        return bool(self.tasks) and all(t[1] for t in self.tasks)


class Backlog:
    def __init__(self) -> None:
        self.epics: dict[str, str] = {}
        self.features: dict[str, tuple[str, str | None]] = {}
        self.stories: dict[str, Story] = {}
        self.plan: dict[int, list[str]] = {}
        self.plan_goals: dict[int, str] = {}


def parse_backlog(text: str) -> tuple[Backlog, Report]:
    rep = Report()
    b = Backlog()
    epic = feat = None
    story: Story | None = None
    in_plan = False
    task_ids = set()
    for i, _, kind, _, line in scan(text):
        if kind:
            continue
        if re.match(r"^##\s+Sprint Plan\b", line, re.IGNORECASE):
            in_plan, story = True, None
            continue
        if in_plan:
            if H2_RE.match(line):
                in_plan = False
            else:
                cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else []
                if cells and re.fullmatch(r"\d+", cells[0]):
                    n = int(cells[0])
                    ids = []
                    for c in cells[1:]:
                        found = re.findall(r"\bS\d+\b", c)
                        if found:
                            ids = found
                    if n in b.plan:
                        rep.err(f"line {i}", f"sprint {n} listed twice in the Sprint Plan")
                    b.plan[n] = ids
                    b.plan_goals[n] = cells[1] if len(cells) > 1 else ""
                continue
        m = EPIC_RE.match(line)
        if m:
            epic, feat, story = m.group(1), None, None
            if epic in b.epics:
                rep.err(f"line {i}", f"duplicate epic {epic}")
            b.epics[epic] = m.group(2)
            continue
        m = FEAT_RE.match(line)
        if m:
            feat, story = m.group(1), None
            if feat in b.features:
                rep.err(f"line {i}", f"duplicate feature {feat}")
            b.features[feat] = (m.group(2), epic)
            continue
        m = STORY_RE.match(line)
        if m:
            sid = m.group(1)
            if sid in b.stories:
                rep.err(f"line {i}", f"duplicate story {sid}")
            story = Story(sid, m.group(2), i, epic, feat)
            b.stories[sid] = story
            continue
        if H2_RE.match(line) or re.match(r"^###\s", line):
            story = None
            continue
        if story is None:
            continue
        m = FIELD_RE.match(line)
        if m:
            story.fields[m.group(1).lower()] = strip_comments(m.group(2)).strip()
            continue
        m = TASK_RE.match(line)
        if m:
            tid = m.group(2)
            if tid in task_ids:
                rep.err(f"line {i}", f"duplicate task {tid}")
            task_ids.add(tid)
            if f"S{m.group(3)}" != story.id:
                rep.err(f"line {i}", f"task {tid} sits under story {story.id}; number it T{story.id[1:]}.n")
            story.tasks.append((tid, m.group(1).lower() == "x", strip_comments(m.group(5)).strip(), i))
    if never := unclosed(text):
        rep.err(f"line {never}", OPEN_BLOCK)
    return b, rep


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
        if s.size and SIZE_POINTS[s.size] < SIZE_POINTS[least]:
            rep.warn(f"backlog.md:{s.line} {s.id}", f"size {s.size} looks small for {files} file(s)"
                     + (f" and {contracts} contract(s)" if contracts else "") + f"; is it {least}?")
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
    return len(paths), len(contracts_in(paths, living_system(change.ws)[0]))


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
    b, prep = parse_backlog(read(f))
    for e in prep.errors:
        rep.err("backlog.md", e)
    if change.kind == "spike":
        if re.sub(r"\[[ xX~]\]", "[ ]", read(f)) != fixed_backlog(change):
            rep.err("backlog.md", "a spike has one fixed story, and only its boxes are ticked: delete the file and run "
                    f"`phase {change.id} scrum` again, or restore it from Git")
        return rep, b
    if not b.stories:
        rep.err("backlog.md", "no stories found ('#### S1 - <story>')")
    # the roadmap milestone is the epic and the change the feature; where a plan has its own, none may be empty
    for eid, title in b.epics.items():
        if not any(st.epic == eid for st in b.stories.values()):
            rep.err("backlog.md", f"epic {eid} ({title}) has no stories")
    for fid, (title, _) in b.features.items():
        if not any(st.feature == fid for st in b.stories.values()):
            rep.err("backlog.md", f"feature {fid} ({title}) has no stories")
    scen, known = delta_scenarios(change), {sid for _, r in load_living(change.ws).values() for sid, _, _ in r.scenarios}
    removed = removed_reqs(change)
    removing: dict[str, list[str]] = {}
    covered: dict[str, list[str]] = {}
    wont_only: dict[str, list[str]] = {}
    for s in b.stories.values():
        where = f"backlog.md:{s.line} {s.id}"
        check_size(rep, where, s, s.fields.get("priority", "").lower() not in ("won't", "wont"))
        pri = s.fields.get("priority", "").lower()
        if pri and pri not in PRIORITIES:
            rep.warn(where, f"priority '{pri}' is not MoSCoW (Must/Should/Could/Won't)")
        wont = s.fields.get("priority", "").lower() in ("won't", "wont")
        stype = s.fields.get("type", "story").lower()
        if not s.covers and not s.removes and stype not in ("enabler", "chore"):
            rep.err(where, "**Covers** lists no scenario IDs (mark **Type**: enabler|chore if it covers none, "
                    "or list **Removes** for a story that deletes a requirement)")
        for rid in s.removes:
            if rid not in removed:
                rep.err(where, f"**Removes** [{rid}], which section 8 of the record does not remove")
            elif not wont:
                removing.setdefault(rid, []).append(s.id)
        for sc in s.covers:
            if sc not in scen:
                rep.err(where, f"covers unknown scenario {sc}")
            if not wont:
                covered.setdefault(sc, []).append(s.id)
            else:
                wont_only.setdefault(sc, []).append(s.id)
        for sc in s.repairs:
            if sc not in scen and sc not in known:
                rep.err(where, f"**Repairs** {sc}, which neither the master design nor section 8 of the record has")
        if not s.tasks:
            rep.err(where, "no tasks ('- [ ] T<story>.<n> <imperative> - files: <paths> - needs: none')")
        for tid, _, text, line in s.tasks:
            if not re.search(r"\bfiles?\s*:\s*[^\s-]", text, re.IGNORECASE):
                rep.err(f"backlog.md:{line} {tid}", "task has no 'files:' boundary")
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
    where_planned: dict[str, int] = {}
    if not b.plan:
        rep.err("backlog.md", "no '## Sprint Plan' table with rows '| 1 | <goal> | S1, S2 |'")
    else:
        for n, ids in sorted(b.plan.items()):
            if not ids:
                rep.err("backlog.md", f"sprint {n} has no stories")
            for sid in ids:
                if sid not in b.stories:
                    rep.err("backlog.md", f"sprint {n} lists unknown story {sid}")
                elif sid in where_planned:
                    rep.err("backlog.md", f"{sid} planned in sprints {where_planned[sid]} and {n}")
                else:
                    where_planned[sid] = n
        expected = list(range(1, len(b.plan) + 1))
        if sorted(b.plan) != expected:
            rep.err("backlog.md", f"sprints must be numbered 1..{len(b.plan)} without gaps")
        for sid, s in b.stories.items():
            won = s.fields.get("priority", "").lower() in ("won't", "wont")
            if sid not in where_planned and not won:
                rep.err("backlog.md", f"{sid} is not in any sprint (or mark **Priority**: Won't)")
        rep.extend(check_limits(change, b, read(f)))
    rep.extend(check_order(b, where_planned))
    for s in b.stories.values():
        if s.fields.get("priority", "").lower() in ("won't", "wont"):
            continue
        for p in outside_boundary(change, [x for x in task_paths(s) if not skip_path(x, change.ws)]):
            rep.err("backlog.md", f"{s.id}: '{p}' is not in the approved File boundary (section 7 of the record); plan only the "
                    f"files listed there, or change the design (`amend` once it is approved)")
    merged = True
    for sid, s in b.stories.items():
        stray = change_unowned(change, [x for x in task_paths(s) if not skip_path(x, change.ws)], False)
        if stray is None:
            rep.err("backlog.md", f"task files not checked against the system map: it does not merge with "
                    f"this change (`check {change.id} system`)")
            merged = False
            break
        for p in stray:
            rep.err("backlog.md", f"{sid}: '{p}' is in no component and no shared path; add the component "
                    f"to section 8 of {change.id}'s record, or list the path under 'Shared paths' in components.md")
    if merged:
        for sid, s in b.stories.items():
            for key in undeclared_contracts(change, [x for x in task_paths(s) if not skip_path(x, change.ws)]):
                rep.err("backlog.md", f"{sid} changes contract '{key}', which the record does not declare: `amend` "
                        f"the design with '- {key}: compatible' or 'breaking (D<n>)' under Contracts in section 7")
    broken = breaking_users(change) if merged else {}
    if broken:
        m = effective_system(change)[0]
        tasked = {owner_of(re.split(r"[*?\[]", x)[0].rstrip("/") or ".", m)
                  for s in b.stories.values() for x in task_paths(s)} if m else set()
        for key, users in sorted(broken.items()):
            for u in users:
                if u not in tasked:
                    rep.err("backlog.md", f"'{u}' uses '{key}', which this change breaks, but no task changes "
                            f"'{u}': add a story that updates it in this change")
    return rep, b

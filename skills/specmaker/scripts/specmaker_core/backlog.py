"""Backlog parsing and checks, and the plan approval digest."""

from __future__ import annotations

import hashlib
import re
import shlex
from typing import Dict, List, Optional, Tuple

from .documents import outside_boundary
from .files import guarded, SCENARIO_ID_RE, skip_path, task_paths
from .sizing import (
    larger_size, POINTS_SIZE, READ_CODE, SIZE_POINTS, sized, sizes_at_start, smallest_plausible_size, sprint_capacity,
)
from .specs import delta_scenarios, H2_RE, removed_reqs
from .system.contracts import breaking_users, contracts_in, undeclared_contracts
from .system.delta import change_unowned, effective_system
from .system.map import living_system, owner_of
from .unknowns import design_unknowns, FLAG as UNKNOWNS_FLAG
from .util import ID_RE, read, Report, Skipper, strip_comments
from .workspace import Change, project_setting


EPIC_RE = re.compile(r"^##\s+(E\d+)\s*[-:—–]\s*(.+?)\s*$")
FEAT_RE = re.compile(r"^###\s+(F\d+)\s*[-:—–]\s*(.+?)\s*$")
STORY_RE = re.compile(r"^####\s+(S\d+)\s*[-:—–]\s*(.+?)\s*$")
TASK_RE = re.compile(r"^\s*[-*]\s+\[([ xX~])\]\s+(T(\d+)\.(\d+))\b\s*(.*)$")
FIELD_RE = re.compile(r"^\s*[-*]\s+\*\*(Points|Priority|Depends|Covers|Removes|Type|Resolves|Size)\*\*\s*:\s*(.*)$", re.I)
FIB = {1, 2, 3, 5, 8, 13}
PRIORITIES = {"must", "should", "could", "won't", "wont"}


class Story:
    def __init__(self, sid: str, title: str, line: int, epic: Optional[str], feature: Optional[str]) -> None:
        self.id = sid
        self.title = title
        self.line = line
        self.epic = epic
        self.feature = feature
        self.fields: Dict[str, str] = {}
        self.tasks: List[Tuple[str, bool, str, int]] = []  # (id, done, text, line)

    @property
    def covers(self) -> List[str]:
        return SCENARIO_ID_RE.findall(self.fields.get("covers", ""))

    @property
    def removes(self) -> List[str]:
        return re.findall(r"\b(" + ID_RE + r")\b(?!\.\d)", self.fields.get("removes", ""))

    @property
    def resolves(self) -> List[str]:
        return re.findall(r"\bU\d{1,3}\b", self.fields.get("resolves", ""))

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
    def depends(self) -> List[str]:
        return re.findall(r"\bS\d+\b", self.fields.get("depends", ""))

    @property
    def done(self) -> bool:
        return bool(self.tasks) and all(t[1] for t in self.tasks)


class Backlog:
    def __init__(self) -> None:
        self.epics: Dict[str, str] = {}
        self.features: Dict[str, Tuple[str, Optional[str]]] = {}
        self.stories: Dict[str, Story] = {}
        self.plan: Dict[int, List[str]] = {}
        self.plan_goals: Dict[int, str] = {}


def parse_backlog(text: str) -> Tuple[Backlog, Report]:
    rep = Report()
    b = Backlog()
    epic = feat = None
    story: Optional[Story] = None
    in_plan = False
    sk = Skipper()
    task_ids = set()
    for i, line in enumerate(text.splitlines(), 1):
        if sk.skip(line):
            continue
        if re.match(r"^##\s+Sprint Plan\b", line, re.I):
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
    sprints = change.state.get("sprints", {})
    for n in sorted(b.plan):
        load = sprint_load(b, n)
        if load > cap and sprints.get(str(n), {}).get("status") != "signed-off":
            rep.err("backlog.md", f"sprint {n} holds {load} points, and its capacity is {cap}: move or split stories")
    appetite = change.state.get("appetite")
    if isinstance(appetite, int) and len(b.plan) > appetite:
        rep.err("backlog.md", f"the plan has {len(b.plan)} sprints, and the agreed appetite is {appetite}: cut the plan, "
                f"or ask the user whether the change is worth more (a person runs `set {change.id} appetite {len(b.plan)}`)")
    for s in b.stories.values():
        files, contracts = footprint(change, s)
        least = smallest_plausible_size(files, contracts)
        if s.size and SIZE_POINTS[s.size] < SIZE_POINTS[least]:
            rep.warn(f"backlog.md:{s.line} {s.id}", f"size {s.size} looks small for {files} file(s)"
                     + (f" and {contracts} contract(s)" if contracts else "") + f"; is it {least}?")
    return rep


def footprint(change: Change, s: Story) -> Tuple[int, int]:
    """(files, existing contracts) a story's tasks touch: how far its review reaches."""
    paths = sorted(set(task_paths(s)))
    return len(paths), len(contracts_in(paths, living_system(change.ws)[0]))


def stories_to_read(c: Change, b: Backlog, n: int, deviated: List[str]) -> List[Tuple[str, str]]:
    """[("S1 (M)", git command)]: the stories of sprint n whose code a person reads before signing it off.

    The size counts as the larger of now and when the sprint started. The diff runs from before the change's first
    code: a rerun, a moved story or accepted prior code must not hide code that nobody has read.
    `deviated`: files changed outside the tasks, shown with every story. Tolerates hand-edited state."""
    if not sized(c):
        return []
    sprints = c.state.get("sprints", {})
    first = sprints.get("1", {})
    past, prior = first.get("history"), c.state.get("accepted_prior")
    first = next((h for h in past if isinstance(h, dict)), first) if isinstance(past, list) else first
    base = first.get("base_sha")
    for ap in prior if isinstance(prior, list) else []:
        if isinstance(ap, dict) and str(ap.get("at")) <= str(first.get("started")):
            base = ap.get("checkpoint") or base   # written before the first sprint, and accepted
            break
    began = sizes_at_start(sprints.get(str(n), {}))
    out = []
    for sid in b.plan.get(n, []):
        s = b.stories.get(sid)
        size = larger_size(s.size, began.get(sid, "")) if s else ""
        if size in READ_CODE:
            files = " ".join(shlex.quote(x) for x in sorted(set(task_paths(s) + deviated)))
            out.append((f"{sid} ({size})", f"git diff {base or '<base>'} -- {files}"))
    return out


def check_backlog(change: Change) -> Tuple[Report, Optional[Backlog]]:
    rep = Report()
    f = change.p("backlog.md")
    if not f.is_file():
        rep.err("backlog.md", "missing")
        return rep, None
    b, prep = parse_backlog(read(f))
    for e in prep.errors:
        rep.err("backlog.md", e)
    full = change.track == "full" and not sized(change)   # else the roadmap milestone is the epic, the change the feature
    if not b.stories:
        rep.err("backlog.md", "no stories found ('#### S1 - <story>')")
    if full:
        if not b.epics:
            rep.err("backlog.md", "full track needs at least one epic ('## E1 - <epic>')")
        for fid, (_, eid) in b.features.items():
            if not eid:
                rep.err("backlog.md", f"feature {fid} is not under an epic")
    # the tree must be complete: no empty epic or feature (on any track)
    for eid, title in b.epics.items():
        has_feature = any(e == eid for _, e in b.features.values())
        has_story = any(st.epic == eid for st in b.stories.values())
        if full and not has_feature:
            rep.err("backlog.md", f"epic {eid} ({title}) has no features")
        elif not has_story:
            rep.err("backlog.md", f"epic {eid} ({title}) has no stories")
    for fid, (title, _) in b.features.items():
        if not any(st.feature == fid for st in b.stories.values()):
            rep.err("backlog.md", f"feature {fid} ({title}) has no stories")
    scen = delta_scenarios(change)
    removed = removed_reqs(change)
    removing: Dict[str, List[str]] = {}
    covered: Dict[str, List[str]] = {}
    wont_only: Dict[str, List[str]] = {}
    for s in b.stories.values():
        where = f"backlog.md:{s.line} {s.id}"
        if full and not s.feature:
            rep.err(where, "story is not under a feature")
        pts = s.fields.get("points", "")
        if sized(change):
            check_size(rep, where, s, s.fields.get("priority", "").lower() not in ("won't", "wont"))
        elif not pts:
            rep.err(where, "missing **Points**")
        elif not (pts.isdigit() and int(pts) in FIB):
            rep.err(where, f"points '{pts}' must be one of 1,2,3,5,8,13")
        elif int(pts) == 13:
            rep.warn(where, "13 points: consider splitting the story")
        pri = s.fields.get("priority", "").lower()
        if pri and pri not in PRIORITIES:
            rep.warn(where, f"priority '{pri}' is not MoSCoW (Must/Should/Could/Won't)")
        wont = s.fields.get("priority", "").lower() in ("won't", "wont")
        stype = s.fields.get("type", "story").lower()
        if not s.covers and not s.removes and stype not in ("enabler", "spike", "chore"):
            rep.err(where, "**Covers** lists no scenario IDs (mark **Type**: enabler|spike|chore if it covers none, "
                    "or list **Removes** for a story that deletes a requirement)")
        for rid in s.removes:
            if rid not in removed:
                rep.err(where, f"**Removes** [{rid}], which no delta spec lists under REMOVED")
            elif not wont:
                removing.setdefault(rid, []).append(s.id)
        for sc in s.covers:
            if sc not in scen:
                rep.err(where, f"covers unknown scenario {sc}")
            if not wont:
                covered.setdefault(sc, []).append(s.id)
            else:
                wont_only.setdefault(sc, []).append(s.id)
        for d in s.depends:
            if d not in b.stories:
                rep.err(where, f"depends on unknown story {d}")
            if d == s.id:
                rep.err(where, "depends on itself")
        if not s.tasks:
            rep.err(where, "no tasks ('- [ ] T<story>.<n> <imperative> - files: <paths>')")
        for tid, _, text, line in s.tasks:
            if not re.search(r"\bfiles?\s*:\s*[^\s-]", text, re.I):
                rep.err(f"backlog.md:{line} {tid}", "task has no 'files:' boundary")
    for sc, (rid, title) in sorted(scen.items()):
        if sc in covered:
            continue
        if sc in wont_only:
            rep.err("backlog.md", f"scenario {sc} of [{rid}] is covered only by Won't stories "
                    f"({', '.join(wont_only[sc])}): plan a story for it, or remove the scenario from the delta spec "
                    f"(a design change: `amend`)")
        else:
            rep.err("backlog.md", f"scenario {sc} ({title}) of [{rid}] is not covered by any story")
    for rid, cap in sorted(removed.items()):
        if rid not in removing:
            rep.err("backlog.md", f"REMOVED [{rid}] ({cap}) has no story that deletes its code and tests: "
                    f"add one with '**Removes**: {rid}'")
    # dependency cycles
    state: Dict[str, int] = {}

    def visit(n: str, path: List[str]) -> None:
        state[n] = 1
        for d in b.stories[n].depends:
            if d not in b.stories:
                continue
            if state.get(d) == 1:
                rep.err("backlog.md", "dependency cycle: " + " -> ".join(path + [d]))
            elif not state.get(d):
                visit(d, path + [d])
        state[n] = 2

    for sid in b.stories:
        if not state.get(sid):
            visit(sid, [sid])
    # sprint plan
    if not b.plan:
        rep.err("backlog.md", "no '## Sprint Plan' table with rows '| 1 | <goal> | S1, S2 |'")
    else:
        where_planned: Dict[str, int] = {}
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
            for d in s.depends:
                if sid in where_planned and d in where_planned and where_planned[d] > where_planned[sid]:
                    rep.err("backlog.md", f"{sid} (sprint {where_planned[sid]}) depends on {d} (sprint {where_planned[d]})")
        rep.extend(check_spikes(change, b, where_planned))
        if sized(change):
            rep.extend(check_limits(change, b, read(f)))
    guard = guarded(change)
    if guard and change.p("lld.md").is_file():
        for s in b.stories.values():
            if s.fields.get("priority", "").lower() in ("won't", "wont"):
                continue
            for p in outside_boundary(change, [x for x in task_paths(s) if not skip_path(x, change.ws, guard)]):
                rep.err("backlog.md", f"{s.id}: '{p}' is not in the approved File Boundary (lld.md); plan only the "
                        f"files listed there, or change the design (`amend` once it is approved)")
    merged = True
    for sid, s in b.stories.items():
        stray = change_unowned(change, [x for x in task_paths(s) if not skip_path(x, change.ws, guard)], False)
        if stray is None:
            rep.err("backlog.md", f"task files not checked against the system map: it does not merge with "
                    f"this change (`check {change.id} system`)")
            merged = False
            break
        for p in stray:
            rep.err("backlog.md", f"{sid}: '{p}' is in no component and no shared path; add the component "
                    f"to {change.id}'s system.md delta, or list the path under 'shared' in specmaker/system.md")
    if merged:
        for sid, s in b.stories.items():
            for key in undeclared_contracts(change, [x for x in task_paths(s) if not skip_path(x, change.ws, guard)]):
                rep.err("backlog.md", f"{sid} changes contract '{key}', which lld.md does not declare: `amend` "
                        f"the design with '- {key}: compatible' or 'breaking (ADR NNNN)' under Interfaces")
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


def check_spikes(change: Change, b: Backlog, where_planned: Dict[str, int]) -> Report:
    """Unknowns of class spike are learned first: each has a spike story with **Resolves**, and the stories
    that build what it affects depend on that spike and run in a later sprint."""
    rep = Report()
    fail = rep.err if change.state.get(UNKNOWNS_FLAG) else rep.warn   # older changes only get warnings
    register = {u.id: u for u in design_unknowns(change)}
    resolved_by: Dict[str, List[str]] = {}
    # a story whose sprint is already signed off cannot be re-planned: it is history, not a plan
    sprints = change.state.get("sprints", {})
    done_sprints = {int(n) for n, s in sprints.items() if s.get("status") == "signed-off"}
    for s in b.stories.values():
        where = f"backlog.md:{s.line} {s.id}"
        wont = s.fields.get("priority", "").lower() in ("won't", "wont")
        for uid in s.resolves:
            u = register.get(uid)
            if s.fields.get("type", "story").lower() != "spike":
                fail(where, f"**Resolves** {uid}, but only a story of **Type**: spike resolves an unknown")
            if u is None:
                fail(where, f"**Resolves** {uid}, which the design's Unknowns register does not list")
            elif u.cls != "spike":
                fail(where, f"**Resolves** {uid}, whose class is '{u.cls}'; only class spike is left to a sprint "
                     f"(a probe or resolve unknown is answered before accreditation). A spike's row keeps class "
                     f"spike after it runs: write its outcome in the answer column")
            elif not wont:
                resolved_by.setdefault(uid, []).append(s.id)
    first = min(b.plan) if b.plan else None
    for uid, u in sorted(register.items()):
        if u.cls != "spike":
            continue
        spikes = resolved_by.get(uid, [])
        if not spikes:
            fail("backlog.md", f"unknown {uid} is left to a spike, but no spike story lists '**Resolves**: {uid}'")
            continue
        when = min((where_planned[x] for x in spikes if x in where_planned), default=None)
        if when is not None and first is not None and when != first:
            rep.warn("backlog.md", f"the spike for {uid} ({', '.join(spikes)}) runs in sprint {when}; spikes belong "
                     f"in sprint {first}, so later sprints are planned on what they learn")
        reqs = set(u.requirements)
        for s in b.stories.values():
            if s.id in spikes or not reqs or s.fields.get("priority", "").lower() in ("won't", "wont"):
                continue
            hit = sorted({sc.rsplit(".", 1)[0] for sc in s.covers} & reqs)
            if not hit or where_planned.get(s.id) in done_sprints:
                continue
            if not set(spikes) & set(s.depends):
                fail("backlog.md", f"{s.id} builds {', '.join(hit)}, which unknown {uid} affects: add "
                        f"'**Depends**: {spikes[0]}' so it waits for the spike")
            if when is not None and s.id in where_planned and where_planned[s.id] <= when:
                fail("backlog.md", f"{s.id} (sprint {where_planned[s.id]}) builds {', '.join(hit)}, which "
                        f"unknown {uid} affects; plan it after the spike's sprint {when}")
    return rep


def plan_required(c: "Change") -> bool:
    """project.md `Plan approval: full|all|off`. full (default): required on the full track only;
    all: every change; off: never. An unreadable value falls back to the default."""
    words = re.findall(r"[a-z]+", (project_setting(c.ws, "Plan approval") or "full").lower())
    v = words[0] if words else "full"
    if v in ("off", "no", "false", "never"):
        return False
    if v in ("all", "always", "required", "yes", "on"):
        return True
    return c.track == "full"  # "full", or anything unreadable: the safe default


def plan_with_verdict(c: "Change") -> bool:
    """project.md `Plan approval timing: separate|with-verdict`. with-verdict: the person who gives the design
    verdict approves the backlog in the same decision, so one signature covers both. Default: separate."""
    v = (project_setting(c.ws, "Plan approval timing") or "separate").strip().lower()
    return v == "with-verdict"


def plan_digest(c: "Change") -> Optional[str]:
    """Digest of backlog.md with task ticks ignored: progress is not a plan change."""
    f = c.p("backlog.md")
    if not f.is_file():
        return None
    text = re.sub(r"(?m)^(\s*[-*]\s+)\[[xX~]\]", r"\1[ ]", read(f))
    return hashlib.sha256(text.encode()).hexdigest()


def plan_approval_problem(c: "Change") -> Optional[str]:
    if not plan_required(c):
        return None
    approvals = c.state.get("plan_approvals", [])
    if not approvals:
        return "the backlog and sprint plan are not approved: a person runs `approve-plan <id>`"
    if approvals[-1].get("backlog_digest") != plan_digest(c):
        return "the backlog changed since the plan was approved: a person runs `approve-plan <id>` again"
    return None

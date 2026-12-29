"""Change requests: impact of changed requirements and reopening signed-off sprints."""

from __future__ import annotations

import hashlib
import re

from .approvals.statement import approved, covered_by_sprint
from .files import scan_refs, task_paths
from .model.backlog import TASK_RE, Backlog, parse_backlog
from .model.workspace import Change
from .rows import plan_now, started
from .specs import change_requirements, delta_req_ids, delta_scenarios, load_living, removed_reqs
from .system.contracts import change_contracts, contract_paths, contract_users, contracts_in
from .system.delta import effective_system
from .system.map import owner_of, system_dependents
from .system.page import living_system
from .util import Report, now, read, write_text

# what becomes of a request, and how far it reaches unless the decision says otherwise
OUTCOME_STATUS = {"reject": "rejected", "defer": "deferred", "backlog": "backlog", "amend": "amend"}
OUTCOMES = list(OUTCOME_STATUS)
DEFAULT_CLASS = {"backlog": 1, "amend": 2, "defer": 3}


def delta_req_hashes(c: Change) -> dict[str, str]:
    return {r.id: hashlib.sha256((r.section + "\n" + r.text).encode()).hexdigest() for _, r in change_requirements(c)}


def requirements_before(c: Change) -> dict[str, str] | None:
    """The requirements that the current text is compared with: as they were before the latest amendment."""
    if c.state["amendments"]:
        return c.state["amendments"][-1]["requirements"]
    return c.state["approval"]["requirements"] if c.state["approval"] else None


SIGNED = ("by", "at", "statement")


def set_aside(sprint: dict, status: str, **more: object) -> None:
    """Keep this run in the sprint's history; the decision on it lives on only there."""
    sprint["history"].append({k: v for k, v in sprint.items() if k != "history"})
    sprint.update({k: None for k in SIGNED}, status=status, **more)


def reopen_sprints(c: Change, new: dict[str, str], whole_design: bool) -> list[str]:
    """After the design is approved again: signed sprints that cover a changed requirement run again. On lite the
    signature of the sprint covers the design too, so `whole_design`: any change of it counts."""
    said, out = [s for _, s in approved(c)], []
    f = c.p("backlog.md")
    b = parse_backlog(read(f))[0] if f.is_file() else None
    for n, sprint in sorted(c.state["sprints"].items(), key=lambda kv: int(kv[0])):
        changed = sorted(r for r, h in covered_by_sprint(said, int(n)).items() if new.get(r) != h)
        if sprint["status"] != "signed-off" or not (changed or whole_design):
            continue
        hit = sorted({sc for sid in sprint["stories"] if b and sid in b.stories for sc in b.stories[sid].covers
                      if whole_design or sc.rsplit(".", 1)[0] in changed})
        set_aside(sprint, "reopened", reopened_at=now(), reopen_scenarios=hit)
        untick(c, [sid for sid in sprint["stories"] if b and sid in b.stories and (
            whole_design or any(sc in hit for sc in b.stories[sid].covers))])
        out.append(f"sprint {n} is REOPENED: {', '.join(changed) or 'the design'} changed after it was signed. "
                   f"Run it again first (`sprint-start {c.id} {n}`)")
    return out


def check_signed_plan(c: Change) -> Report:
    """A signed sprint keeps its stories: one that is added later would count as done without ever being built. An
    approval that reopens the sprint may change them, because they are all proven again."""
    rep, f, said = Report(), c.p("backlog.md"), [s for _, s in approved(c)]
    plan = parse_backlog(read(f))[0].plan if f.is_file() else {}
    new = delta_req_hashes(c)
    for n, sprint in sorted(c.state["sprints"].items(), key=lambda kv: int(kv[0])):
        if sprint["status"] != "signed-off" or set(plan.get(int(n), [])) == set(sprint["stories"]):
            continue
        if c.state["approval"] or all(new.get(r) == h for r, h in covered_by_sprint(said, int(n)).items()):
            rep.err("backlog.md", f"sprint {n} was signed with {', '.join(sprint['stories'])}, and the plan now says "
                    f"{', '.join(plan.get(int(n), [])) or 'nothing'}: put it back, and new stories into a new sprint")
    return rep


def untick(c: Change, stories: list[str]) -> None:
    """Their tasks are open again."""
    f = c.p("backlog.md")
    if not stories or not f.is_file():
        return
    text = read(f)
    b = parse_backlog(text)[0]
    tasks = {t[0] for sid in stories if sid in b.stories for t in b.stories[sid].tasks}
    lines = text.splitlines(keepends=True)
    for i, ln in enumerate(lines):
        if (m := TASK_RE.match(ln)) and m.group(2) in tasks:
            lines[i] = re.sub(r"\[[xX~]\]", "[ ]", ln, count=1)
    write_text(f, "".join(lines))


def _changed_reqs(c: Change, reqs: list[str] | None, before: dict[str, str] | None, now_h: dict[str, str]) -> tuple[list[str], str]:
    """(the requirements the report is about, and why these)."""
    if reqs:
        return sorted(set(reqs)), "requirements named on the command line"
    if before is None:
        return sorted(now_h), "all requirements of this change (nothing approved yet)"
    changed = sorted(rid for rid in set(before) | set(now_h) if before.get(rid) != now_h.get(rid))
    return changed, ("changes made by the latest amendment (design before the amendment vs the re-approved design)"
                     if c.state["approval"] else "requirements of the record compared with the design before the current amendment")


class _Touched:
    """What the changed requirements reach: rows of the table, scenarios, files and sprints."""

    def __init__(self, c: Change, b: Backlog, before: dict[str, str], now_h: dict[str, str]) -> None:
        self.b, self.before, self.now_h = b, before, now_h
        self.sprint_of = {sid: n for n, ids in b.plan.items() for sid in ids}
        self.state = c.state["sprints"]
        self.scen, self.living, self.gone = delta_scenarios(c), load_living(c.ws), removed_reqs(c)
        self.rows: list[tuple[str, str, list[str], str, str]] = []
        self.sprints: dict[int, str] = {}
        self.files: list[str] = []

    def add(self, rid: str) -> None:
        now_h, living = self.now_h, self.living
        scns = sorted(s for s in self.scen if s.rsplit(".", 1)[0] == rid)
        if rid not in now_h or rid in self.gone:
            scns = [x[0] for x in living[rid][1].scenarios] if rid in living else []
        mark = (" (removed)" if rid in self.gone or (rid not in now_h and rid in self.before) else
                "" if rid in now_h or rid in living else " (unknown)")
        stories, files = list[str](), list[str]()
        for sid, st in self.b.stories.items():
            mine = {sc for sc in st.covers if sc.rsplit(".", 1)[0] == rid}
            if not mine:
                continue
            n = self.sprint_of.get(sid)
            status = self.state.get(str(n), {}).get("status", "not started")
            stories.append(f"{sid} (S{n}: {status})" if n else f"{sid} (unplanned)")
            files += task_paths(st)
            scns = sorted(set(scns) | mine)
            if n:
                self.sprints[n] = status
        self.files += files
        self.rows.append((rid, mark, scns, "<br>".join(stories) or "-", "<br>".join(sorted(set(files))) or "-"))

    def table(self, c: Change) -> list[str]:
        refs = scan_refs(c.ws, sorted({sc for row in self.rows for sc in row[2]}))
        out = ["| Requirement | Scenarios | Stories (sprint: status) | Files (from tasks) | Tests |", "|---|---|---|---|---|"]
        for rid, mark, scns, stories, files in self.rows:
            tests = sorted({t for sc in scns for t in refs.get(sc, {}).get("tests", [])})
            out.append(f"| {rid}{mark} | {', '.join(scns) or '-'} | {stories} | {files} | {'<br>'.join(tests) or '-'} |")
        return out

    def summary(self, c: Change) -> list[str]:
        done = sorted(n for n, st in self.sprints.items() if st == "signed-off")
        live = sorted(n for n, st in self.sprints.items() if st in ("active", "interrupted"))
        out = ["## Summary", "", f"- Changed requirements: {', '.join(row[0] for row in self.rows)}",
               f"- Signed sprints affected (they run again once the design is approved): {', '.join(map(str, done)) or 'none'}",
               f"- In-progress sprints affected: {', '.join(map(str, live)) or 'none'}"]
        if done:
            return [*out, f"- Rewind candidate: `ask {c.id} rewind --to sprint:{min(done)}` takes back the code of sprint {min(done)} and later"]
        if live:
            return [*out, (f"- Rewind candidate: `ask {c.id} rewind --to sprint:{min(live)}` takes back that sprint's work; "
                           f"`--to head` discards only uncommitted work")]
        return [*out, "- No implemented work is affected; no rewind needed"]


def impact_report(c: Change, reqs_arg: list[str] | None) -> str:
    before, now_h = requirements_before(c), delta_req_hashes(c)
    changed, basis = _changed_reqs(c, reqs_arg, before, now_h)
    b = parse_backlog(read(c.p("backlog.md")))[0] if c.p("backlog.md").is_file() else Backlog()
    lines = [f"# Impact: {c.id}", "", f"Generated {now()} by specmaker impact. Basis: {basis}.", ""]
    if not changed:
        files = [x for st in b.stories.values() for x in task_paths(st)]
        said = "No changed requirements." if now_h else (
            "No requirement is designed yet. Name those that the idea touches, and this lists their scenarios, tests and open work: "
            f"`impact {c.id} --reqs AUTH-01,AUTH-02` (`design` shows all of them).")
        return "\n".join([*lines, said, "", *impact_components(c, [], files), *_others(c, None)]).rstrip() + "\n"
    touched = _Touched(c, b, before or {}, now_h)
    for rid in changed:
        touched.add(rid)
    return "\n".join([*lines, *touched.table(c), "", *impact_components(c, changed, touched.files), *_others(c, changed),
                      *touched.summary(c)]) + "\n"


def _others(c: Change, reqs: list[str] | None) -> list[str]:
    """Open changes that touch these requirements (None: all open ones), and what the roadmap still plans."""
    touch = {x: [r for r in delta_req_ids(c.ws.change(x)) if reqs is None or r in reqs] for x in c.ws.change_ids() if x != c.id}
    rows = plan_now(c.ws).rows
    planned = [f"  - {x}: {row.gives}" for x, row in rows.items() if x != c.feature and not started(c.ws, x)]
    others = [f"  - {x}" + (f": {', '.join(found)}" if found else "") for x, found in touch.items() if found or reqs is None]
    return ["## Open and planned work", "", "- Open changes" + (" that touch the same:" if reqs else ":") + ("" if others else " none"), *others,
            "- Planned features, to compare by hand:" + ("" if planned else " none"), *planned, ""]


def impact_components(c: Change, reqs: list[str], files: list[str]) -> list[str]:
    """'## Components' lines for impact: owners of the changed requirements and files, what depends on
    them, and the tools and scripts that support them. Empty without a system map."""
    m = effective_system(c)[0]
    if m is None:
        return []
    cap_of = {rid: cap for rid, (cap, _) in load_living(c.ws).items()}
    cap_of.update({r.id: cap for cap, r in change_requirements(c)})
    by_cap = {cap: comp.name for comp in m.comps.values() for cap in comp.capabilities}
    touched = {by_cap[cap_of[r]] for r in reqs if cap_of.get(r) in by_cap}
    touched |= {o for f in files if (o := owner_of(re.split(r"[*?\[]", f)[0].rstrip("/") or ".", m)) and o != "shared"}
    deps, sup = system_dependents(m, touched)
    _, decls, _ = change_contracts(c)
    living = set(contract_paths(living_system(c.ws)[0]))
    contracts = []
    for key in sorted(contracts_in(files, m) | set(decls)):
        # a contract this change adds has no users before it, so it needs no declaration
        kind, why = decls.get(key, ("undeclared" if key in living else "new", None))
        users = contract_users(m, key)
        contracts.append(f"  - {key} ({kind}{f', {why}' if why else ''}): used by {', '.join(users) or 'nobody'}")
    return ["## Components", "",
            f"- Touched: {', '.join(sorted(touched)) or 'none'}",
            f"- Depend on them (re-run their gates, check their scenarios): {', '.join(deps) or 'none'}",
            f"- Tools and scripts that support them: {', '.join(sup) or 'none'}",
            "- Contracts changed:" + ("" if contracts else " none"), *contracts, ""]

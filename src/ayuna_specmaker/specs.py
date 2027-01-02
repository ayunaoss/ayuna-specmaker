"""Requirements and their scenarios: in the master design, and in the changes that a record makes to it."""

from __future__ import annotations

import re

from .files import scan_refs
from .markdown import scan, strip_comments
from .model.blocks import Block, capability
from .model.building import before, load_record
from .model.master import Pages, load_master
from .model.workspace import Change, Workspace
from .util import ID_RE, Report

REQ_RE = re.compile(r"Requirement:\s*\[(" + ID_RE + r")\]\s*(.*)")
SCN_RE = re.compile(r"Scenario:\s*\[(" + ID_RE + r")\.(\d{1,3})\]\s*(.*)")
STEP_RE = re.compile(r"^\s*[-*]\s+\*\*(GIVEN|WHEN|THEN|AND|BUT)\*\*", re.IGNORECASE)
NORMATIVE_RE = re.compile(r"\b(SHALL|MUST)\b")


class Requirement:
    def __init__(self, rid: str, title: str, section: str, lines: list[str], line_no: int) -> None:
        self.id = rid
        self.title = title
        self.section = section  # ADDED | MODIFIED | REMOVED | LIVING
        self.lines = lines      # full block incl. header
        self.line_no = line_no
        self.built = True       # false: only its design is signed
        self.scenarios: list[tuple[str, str, list[str]]] = []

    @property
    def text(self) -> str:
        return "\n".join(self.lines).rstrip() + "\n"


def parse_requirement(block: Block) -> tuple[Requirement | None, Report]:
    """The requirement in a block of a "Requirements" group. Line numbers are those of the file."""
    rep = Report()
    m = REQ_RE.fullmatch(block.title)
    if not m:
        rep.err(f"line {block.line}", f"requirement header needs an ID: '### Requirement: [AREA-01] Title' (got "
                                      f"'{block.text.splitlines()[0].strip()}')")
        return None, rep
    r = Requirement(m.group(1), m.group(2), block.change.upper() or "LIVING", block.text.rstrip("\n").split("\n"), block.line)
    scenario: tuple[str, str, list[str]] | None = None
    for x in scan(block.text)[1:]:
        at = f"line {block.line + x.no - 1}"
        if x.shape.level == 4 and x.shape.title.startswith("Scenario:"):
            m = SCN_RE.fullmatch(x.shape.title)
            scenario = (f"{m.group(1)}.{m.group(2)}", m.group(3), []) if m else None
            if not m:
                rep.err(at, f"scenario header needs an ID: '#### Scenario: [{r.id}.1] Title'")
            elif m.group(1) != r.id:
                rep.err(at, f"scenario [{m.group(1)}.{m.group(2)}] is under requirement [{r.id}]")
            if scenario:
                r.scenarios.append(scenario)
            continue
        if x.shape.level >= 3:
            rep.err(at, f"heading '{x.seen.strip()[:60]}' inside requirement [{r.id}] is neither "
                        f"'### Requirement: [ID] ...' nor '#### Scenario: [ID.n] ...'; it would be hidden from checks")
        if scenario:
            scenario[2].append(x.seen)
    return r, rep


def lint_requirement(r: Requirement, where: str, rep: Report) -> None:
    if r.section == "REMOVED":
        return                                       # its reason and migration are checked as for every block
    if not strip_comments(r.title).strip():
        rep.err(where, f"[{r.id}] has no title")
    if r.id.startswith("AREA-"):
        rep.err(where, f"[{r.id}] still uses the template prefix AREA; use the capability's prefix")
    lines = scan("\n".join(r.lines))[1:]
    first = next((k for k, x in enumerate(lines) if x.shape.level == 4 and x.shape.title.startswith("Scenario:")), len(lines))
    prose = [x.seen for x in lines[:first] if not x.kind]   # code examples are not the statement
    statement = "\n".join(prose).strip()
    if re.fullmatch(r"The system (SHALL|MUST)\s*\.?", statement):
        statement = ""
    if not statement:
        rep.err(where, f"[{r.id}] has no requirement statement")
    elif not NORMATIVE_RE.search(statement):
        rep.err(where, f"[{r.id}] statement must use SHALL or MUST")
    elif len(statement) > 500:
        rep.warn(where, f"[{r.id}] statement is {len(statement)} chars; state one behaviour and move detail into scenarios")
    if not r.scenarios:
        rep.err(where, f"[{r.id}] needs at least one scenario")
    seen = set()
    for sid, title, body in r.scenarios:
        if sid in seen:
            rep.err(where, f"duplicate scenario id {sid}")
        seen.add(sid)
        steps = []
        for b in body:
            m = STEP_RE.match(b)
            if m:
                rest = strip_comments(b[m.end():]).strip()
                if not rest:
                    rep.err(where, f"scenario {sid} has an empty **{m.group(1).upper()}** step")
                steps.append(m.group(1).upper())
        if not any(s in ("WHEN", "GIVEN") for s in steps):
            rep.err(where, f"scenario {sid} needs a **WHEN** (or **GIVEN**) step")
        if "THEN" not in steps:
            rep.err(where, f"scenario {sid} needs a **THEN** step")


def load_living(ws: Workspace, pages: Pages | None = None) -> dict[str, tuple[str, Requirement]]:
    """All requirements of the master: id -> (capability, requirement). `pages`: the master as a change found it."""
    out: dict[str, tuple[str, Requirement]] = {}
    for path, page in (load_master(ws).pages if pages is None else pages).items():
        cap = capability(path)
        for b in page.blocks if cap else ():
            r = parse_requirement(b)[0] if b.group == "Requirements" else None
            if r and cap:
                r.built = b.built
                out[r.id] = (cap, r)
    return out


def change_requirements(change: Change) -> list[tuple[str, Requirement]]:
    """(capability, requirement) for each requirement that section 8 of the record adds, modifies or removes."""
    out = []
    for page, b in load_record(change).changes:
        cap = capability(page)
        r = parse_requirement(b)[0] if cap and b.group == "Requirements" else None
        if r and cap and b.change:
            out.append((cap, r))
    return out


def delta_req_ids(change: Change) -> dict[str, str]:
    """requirement id -> ADDED, MODIFIED or REMOVED."""
    return {r.id: r.section for _, r in change_requirements(change)}


def other_change_ids(change: Change) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for cid in change.ws.change_ids():
        if cid != change.id:
            for rid in delta_req_ids(change.ws.change(cid)):
                out.setdefault(rid, []).append(cid)
    return out


def delta_scenarios(change: Change) -> dict[str, tuple[str, str]]:
    """scenario id -> (requirement id, scenario title), for ADDED and MODIFIED requirements."""
    return {sid: (r.id, title) for _, r in change_requirements(change) if r.section != "REMOVED"
            for sid, title, _ in r.scenarios}


def removed_reqs(change: Change) -> dict[str, str]:
    """REMOVED requirement id -> capability."""
    return {r.id: cap for cap, r in change_requirements(change) if r.section == "REMOVED"}


def retired_scenarios(change: Change) -> dict[str, str]:
    """Scenario IDs this change retires -> why: every scenario of a REMOVED requirement and every
    scenario a MODIFIED requirement drops. Tests and code must stop referencing them.
    Read against the master, so it is meaningful until the change is archived."""
    living = load_living(change.ws, before(change).pages)
    out: dict[str, str] = {}
    for _, r in change_requirements(change):
        if r.id not in living or r.section == "ADDED":
            continue
        old = {sid for sid, _, _ in living[r.id][1].scenarios}
        if r.section == "REMOVED":
            out.update({sid: f"[{r.id}] is removed" for sid in old})
        else:
            kept = {sid for sid, _, _ in r.scenarios}
            out.update({sid: f"dropped from [{r.id}]" for sid in old - kept})
    return out


def check_removals(change: Change, only_reqs: set | None = None) -> Report:
    """Scenarios this change retires must have no tests or code left that reference them
    (only those of `only_reqs` when given, e.g. the requirements one sprint removes or modifies)."""
    rep = Report()
    retired = {sid: why for sid, why in retired_scenarios(change).items()
               if only_reqs is None or sid.rsplit(".", 1)[0] in only_reqs}
    refs = scan_refs(change.ws, sorted(retired))
    for sid, why in sorted(retired.items()):
        left = refs[sid]["tests"] + refs[sid]["code"]
        if left:
            rep.err("removals", f"{sid} ({why}) is still referenced by {', '.join(left)}: "
                    f"delete or rewrite those tests and code")
    return rep

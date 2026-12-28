"""Requirement parsing, spec lint, living specs and retired scenarios."""

from __future__ import annotations

import re
import sys
from functools import lru_cache
from pathlib import Path

from .files import scan_refs
from .markdown import OPEN_BLOCK, scan, sections, strip_comments, unclosed
from .util import ID_RE, Report, read
from .workspace import Change, Workspace

REQ_RE = re.compile(r"^###\s+Requirement:\s*\[(" + ID_RE + r")\]\s*(.*?)\s*$")
REQ_LOOSE_RE = re.compile(r"^###\s+Requirement:")
SCN_RE = re.compile(r"^####\s+Scenario:\s*\[(" + ID_RE + r")\.(\d{1,3})\]\s*(.*?)\s*$")
SCN_LOOSE_RE = re.compile(r"^####\s+Scenario:")
DELTA_SECTION_RE = re.compile(r"^##\s+(ADDED|MODIFIED|REMOVED)\s+Requirements\s*$", re.IGNORECASE)
H2_RE = re.compile(r"^##\s+")
SECTION_END_RE = re.compile(r"^#{1,2}\s")   # an H1 or H2 ends a requirement and the requirements section
STEP_RE = re.compile(r"^\s*[-*]\s+\*\*(GIVEN|WHEN|THEN|AND|BUT)\*\*", re.IGNORECASE)
NORMATIVE_RE = re.compile(r"\b(SHALL|MUST)\b")


class Requirement:
    def __init__(self, rid: str, title: str, section: str, lines: list[str], line_no: int) -> None:
        self.id = rid
        self.title = title
        self.section = section  # ADDED | MODIFIED | REMOVED | LIVING
        self.lines = lines      # full block incl. header
        self.line_no = line_no
        self.scenarios: list[tuple[str, str, list[str]]] = []

    @property
    def text(self) -> str:
        return "\n".join(self.lines).rstrip() + "\n"


def parse_requirements(text: str, delta: bool) -> tuple[list[Requirement], Report, dict[str, str]]:
    """Parse requirement blocks. Returns (requirements, report, h2 sections)."""
    rep = Report()
    reqs: list[Requirement] = []
    section = "OTHER"       # text above the first section heading belongs to no requirements section
    cur: Requirement | None = None
    cur_scn: tuple[str, str, list[str]] | None = None
    for i, original, kind, _, line in scan(text):
        if kind:
            if cur:
                cur.lines.append(original)
                if cur_scn:
                    cur_scn[2].append(line)
            continue
        m = DELTA_SECTION_RE.match(line)
        if m or SECTION_END_RE.match(line):
            cur, cur_scn = None, None
            if m:
                section = m.group(1).upper()
            elif delta:
                section = "OTHER"
            elif re.match(r"^##\s+Requirements\s*$", line, re.IGNORECASE):
                section = "LIVING"
            else:
                section = "OTHER"
            continue
        if REQ_LOOSE_RE.match(line):
            m = REQ_RE.match(line)
            if not m:
                rep.err(f"line {i}", f"requirement header needs an ID: '### Requirement: [AREA-01] Title' (got '{line.strip()}')")
                cur, cur_scn = None, None
                continue
            if section == "OTHER":
                rep.err(f"line {i}", f"requirement [{m.group(1)}] is outside a requirements section")
            cur = Requirement(m.group(1), m.group(2), section, [original], i)
            cur_scn = None
            reqs.append(cur)
            continue
        if SCN_LOOSE_RE.match(line):
            m = SCN_RE.match(line)
            if not cur:
                rep.err(f"line {i}", "scenario outside a requirement")
                continue
            cur.lines.append(original)
            if not m:
                rep.err(f"line {i}", f"scenario header needs an ID: '#### Scenario: [{cur.id}.1] Title'")
                cur_scn = None
                continue
            if m.group(1) != cur.id:
                rep.err(f"line {i}", f"scenario [{m.group(1)}.{m.group(2)}] is under requirement [{cur.id}]")
            cur_scn = (f"{m.group(1)}.{m.group(2)}", m.group(3), [])
            cur.scenarios.append(cur_scn)
            continue
        if cur and re.match(r"^#{3,6}\s", line):
            rep.err(f"line {i}", f"heading '{line.strip()[:60]}' inside requirement [{cur.id}] is neither "
                    f"'### Requirement: [ID] ...' nor '#### Scenario: [ID.n] ...'; it would be hidden from checks")
        if cur:
            cur.lines.append(original)
            if cur_scn:
                cur_scn[2].append(line)
    never = unclosed(text)
    if never:
        rep.err(f"line {never}", OPEN_BLOCK)
    h2 = sections(text, 2)
    return reqs, rep, h2


def lint_requirement(r: Requirement, where: str, rep: Report) -> None:
    if r.section == "REMOVED":
        body = "\n".join(r.lines[1:])
        if not re.search(r"\*\*Reason\*\*", body):
            rep.err(where, f"REMOVED [{r.id}] needs a '**Reason**:' line")
        if not re.search(r"\*\*Migration\*\*", body):
            rep.err(where, f"REMOVED [{r.id}] needs a '**Migration**:' line")
        return
    if not strip_comments(r.title).strip():
        rep.err(where, f"[{r.id}] has no title")
    if r.id.startswith("AREA-"):
        rep.err(where, f"[{r.id}] still uses the template prefix AREA; use the capability's prefix from project.md")
    first_scn = next((k for k, ln in enumerate(r.lines) if SCN_LOOSE_RE.match(ln)), len(r.lines))
    prose = [ln.seen for ln in scan("\n".join(r.lines[1:first_scn])) if not ln.kind]   # code examples are not the statement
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


def living_spec_path(ws: Workspace, cap: str) -> Path:
    return ws.specs / cap / "spec.md"


def capability_of(change: Change, delta: Path) -> str:
    return delta.parent.relative_to(change.p("specs")).as_posix()


@lru_cache             # once in a command
def _warn(message: str) -> None:
    print(f"warning: {message}", file=sys.stderr)


def load_living(ws: Workspace) -> dict[str, tuple[str, Requirement]]:
    """All living requirements: id -> (capability, requirement)."""
    out: dict[str, tuple[str, Requirement]] = {}
    if not ws.specs.is_dir():
        return out
    for f in sorted(ws.specs.rglob("spec.md")):
        cap = f.parent.relative_to(ws.specs).as_posix()
        text = read(f)
        if never := unclosed(text):
            _warn(f"specs/{cap}/spec.md line {never}: {OPEN_BLOCK}")
        for r in parse_requirements(text, delta=False)[0]:
            out[r.id] = (cap, r)
    return out


PURPOSE_MIN = 50
PURPOSE_PLACEHOLDER_RE = re.compile(r"\b(TBD|TODO|FIXME|XXX)\b|<[^>]+>", re.IGNORECASE)


def unapplied_content(text: str) -> list[tuple[int, str]]:
    """(line, where) for delta text that archive does not merge: outside requirement blocks."""
    out: list[tuple[int, str]] = []
    h2, in_req = "", False
    for i, line, kind, _, seen in scan(text):
        if kind or not seen.strip():
            continue
        if re.match(r"^#\s", line):
            continue
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            h2, in_req = m.group(1).strip().lower(), False
            continue
        if REQ_LOOSE_RE.match(line):
            in_req = True
            continue
        if in_req or h2 == "purpose":
            continue
        where = (f"under '## {h2}' before its first requirement" if DELTA_SECTION_RE.match("## " + h2)
                 else f"in section '## {h2}'" if h2 else "above the first section")
        out.append((i, where))
    return out


def check_specs(change: Change) -> Report:
    rep = Report()
    deltas = change.delta_specs()
    sdir = change.p("specs")
    if sdir.is_dir():
        for f in sorted(sdir.rglob("*")):
            if f.is_file() and (f.name != "spec.md" or f.parent == sdir):
                rep.err(change.rel(f), "not read: delta specs must be specs/<capability>/spec.md "
                        "(merge it into that file, or move it)")
    if deltas and change.state.get("skip_specs"):
        rep.err("specs/", "skip_specs is set but delta specs exist: remove them, or `set <id> skip_specs false`")
    if not deltas:
        if change.state.get("skip_specs"):
            return rep
        rep.err("specs/", "no delta specs. Add specs/<capability>/spec.md, or run "
                "`specmaker set <id> skip_specs true` for a change with no behaviour change")
        return rep
    if change.state.get("docs_only"):
        for e in check_removals(change).errors:
            rep.err("specs/", e.split(": ", 1)[1] + " - a docs-only change builds nothing, so it cannot retire "
                    "IDs that tests or code name: use a lite change whose sprint updates them")
    living = load_living(change.ws)
    others = other_change_ids(change)
    seen: dict[str, str] = {}
    for f in deltas:
        where = change.rel(f)
        cap = capability_of(change, f)
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*(/[a-z0-9]+(-[a-z0-9]+)*)*", cap):
            rep.err(where, f"capability path '{cap}' must be kebab-case segments")
        target = living_spec_path(change.ws, cap)
        if target.is_file() and (never := unclosed(read(target))):
            rep.err(f"specs/{cap}/spec.md", f"line {never}: {OPEN_BLOCK}; repair the living spec first")
        text = read(f)
        reqs, prep, h2 = parse_requirements(text, delta=True)
        for e in prep.errors:
            rep.err(where, e)
        if not any(k in h2 for k in ("added requirements", "modified requirements", "removed requirements")):
            rep.err(where, "needs at least one of: '## ADDED Requirements', '## MODIFIED Requirements', '## REMOVED Requirements'")
        is_new = not living_spec_path(change.ws, cap).is_file()
        purpose = h2.get("purpose")
        if is_new:
            ptext = strip_comments(purpose or "").strip()
            if len(ptext) < PURPOSE_MIN:
                rep.err(where, f"new capability needs a '## Purpose' of at least {PURPOSE_MIN} characters")
            elif PURPOSE_PLACEHOLDER_RE.search(ptext):
                rep.err(where, "'## Purpose' still contains a placeholder (TBD, TODO, <...>)")
        elif purpose is not None:
            rep.err(where, f"'## Purpose' is only for a new capability: '{cap}' exists and archive keeps its living "
                    f"purpose, so this text would be lost (remove the section)")
        for line_no, wh in unapplied_content(text):
            rep.warn(where, f"line {line_no}: text {wh} is not merged into the living spec")
        if not reqs:
            rep.err(where, "no requirements found")
        for r in reqs:
            lint_requirement(r, where, rep)
            if r.id in seen:
                rep.err(where, f"[{r.id}] also defined in {seen[r.id]}")
            seen[r.id] = where
            in_living = living.get(r.id)
            if r.section == "ADDED" and in_living:
                rep.err(where, f"ADDED [{r.id}] already exists in living spec '{in_living[0]}'; use MODIFIED or a new ID")
            if r.id in others:
                rep.warn(where, f"[{r.id}] is also touched by open change(s) {', '.join(others[r.id])}; "
                         f"agree an order (`set <id> depends_on ...`) before both are archived")
            if r.section in ("MODIFIED", "REMOVED"):
                if not in_living:
                    rep.err(where, f"{r.section} [{r.id}] does not exist in the living specs")
                elif in_living[0] != cap:
                    rep.err(where, f"{r.section} [{r.id}] lives in capability '{in_living[0]}', not '{cap}'")
                elif r.section == "MODIFIED":
                    dropped = sorted({sid for sid, _, _ in in_living[1].scenarios} - {sid for sid, _, _ in r.scenarios})
                    if dropped:
                        rep.warn(where, f"MODIFIED [{r.id}] drops scenario(s) {', '.join(dropped)}: they leave the living "
                                 f"spec at archive, and tests naming them must go too (see `trace`)")
    return rep


def lint_living(texts: dict[str, str]) -> Report:
    """Lint living spec texts (path -> text): structure, requirement rules, duplicate IDs within and across files."""
    rep = Report()
    seen: dict[str, str] = {}
    for where, text in sorted(texts.items()):
        reqs, prep, h2 = parse_requirements(text, delta=False)
        for e in prep.errors:
            rep.err(where, e)
        if "requirements" not in h2:
            rep.err(where, "missing '## Requirements'")
        for r in reqs:
            lint_requirement(r, where, rep)
            if r.id in seen:
                rep.err(where, f"[{r.id}] is defined more than once (also in {seen[r.id]})")
            seen.setdefault(r.id, where)
    return rep


def living_texts(ws: Workspace) -> dict[str, str]:
    if not ws.specs.is_dir():
        return {}
    return {f.relative_to(ws.project).as_posix(): read(f) for f in sorted(ws.specs.rglob("spec.md"))}


def check_living(ws: Workspace) -> Report:
    return lint_living(living_texts(ws))


def delta_req_ids(change: Change) -> dict[str, str]:
    """requirement id -> section, over all delta specs of a change."""
    out: dict[str, str] = {}
    for f in change.delta_specs():
        reqs, _, _ = parse_requirements(read(f), delta=True)
        for r in reqs:
            out[r.id] = r.section
    return out


def other_change_ids(change: Change) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for cid in change.ws.change_ids():
        if cid == change.id:
            continue
        for rid in delta_req_ids(change.ws.change(cid)):
            out.setdefault(rid, []).append(cid)
    return out


def delta_scenarios(change: Change) -> dict[str, tuple[str, str]]:
    """scenario id -> (requirement id, scenario title), for ADDED and MODIFIED requirements."""
    out: dict[str, tuple[str, str]] = {}
    for f in change.delta_specs():
        reqs, _, _ = parse_requirements(read(f), delta=True)
        for r in reqs:
            if r.section in ("ADDED", "MODIFIED"):
                for sid, title, _ in r.scenarios:
                    out[sid] = (r.id, title)
    return out


def removed_reqs(change: Change) -> dict[str, str]:
    """REMOVED requirement id -> capability, over all delta specs of a change."""
    out: dict[str, str] = {}
    for f in change.delta_specs():
        for r in parse_requirements(read(f), delta=True)[0]:
            if r.section == "REMOVED":
                out[r.id] = capability_of(change, f)
    return out


def retired_scenarios(change: Change) -> dict[str, str]:
    """Scenario IDs this change retires -> why: every scenario of a REMOVED requirement and every
    scenario a MODIFIED requirement drops. Tests and code must stop referencing them.
    Read against the living specs, so it is meaningful until the change is archived."""
    living = load_living(change.ws)
    out: dict[str, str] = {}
    for f in change.delta_specs():
        for r in parse_requirements(read(f), delta=True)[0]:
            hit = living.get(r.id)
            if not hit:
                continue
            old = {sid for sid, _, _ in hit[1].scenarios}
            if r.section == "REMOVED":
                out.update({sid: f"[{r.id}] is removed" for sid in old})
            elif r.section == "MODIFIED":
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

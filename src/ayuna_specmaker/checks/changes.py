"""Section 8 of a record, the changes to the design, against the master as it is now (design 3.6)."""

from __future__ import annotations

import re
from collections.abc import Iterable

from ..approvals.statement import approved
from ..markdown import links, strip_comments
from ..model.blocks import AREA_RE, COMPONENTS, README, Block, capability, groups_of, write_page
from ..model.header import FINISHED, record_status
from ..model.master import Known, Pages, apply_changes, differences, find, load_master
from ..model.record import WHERE, Record, load_record, parse_record, read_fields, record_ids, record_path
from ..model.workspace import Change, Workspace
from ..specs import check_removals, lint_requirement, load_living, other_change_ids, parse_requirement
from ..util import Report, has_content, read
from .master import OUTSIDE_RE, check_master, repeated_ids

# topic of section 8 -> where its blocks are: (page, or "areas" for any area page; group, or "" for any)
TOPICS = {
    "structure": ((README, "Structure"), (COMPONENTS, "")),
    "data": (("areas", "Data"),),
    "interfaces": (("areas", "Interfaces"),),
    "flows and errors": (("areas", "Flows and errors"),),
    "cross-cutting": ((README, "Cross-cutting"),),
    "technology and deployment": ((README, "Technology and deployment"),),
}
NEEDED_TOPICS = {"full": list(TOPICS), "lite": ["structure", "interfaces"]}
PURPOSE_MIN = 50
PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME|XXX)\b|<[a-z][a-z \-]*>")


def check_changes(change: Change, record: Record | None = None) -> Report:
    """Section 8 against the master as it is now."""
    rep = Report()
    record = record or load_record(change)
    pages = load_master(change.ws).pages
    if not record.changes and not record.skipped and not change.state.get("skip_specs"):
        rep.err(WHERE, "section 8 (Changes to the design) is empty: list the blocks under '## Page: <file>'")
    _check_topics(change, record, rep)
    seen: set[tuple[str, str]] = set()
    for page, b in record.changes:
        where = f"{WHERE} line {b.line}"
        groups = groups_of(page)
        if groups is None:
            rep.err(where, f"'{page}' is no page of the master: use {README}, {COMPONENTS} or areas/<capability>.md "
                    f"(kebab-case segments)")
            continue
        if b.group not in groups:
            rep.err(where, f"'{b.group}' is no group of {page} ({', '.join(groups)})")
            continue
        if (page, b.key) in seen:
            rep.err(where, f"'{b.title}' is changed twice")
        seen.add((page, b.key))
        _check_block(where, page, b, pages, rep)
    rep.errors += repeated_ids(change.ws)
    _check_purpose(change, record, rep)
    _check_requirements(change, record, rep)
    if rep.ok:
        for p in updated_master(change.ws, record, change.id)[2]:
            rep.err(WHERE, f"section 8 would leave the master wrong: {p}")
    if change.kind == "docs":
        rep.errors += [f"{e} - a docs-only change builds nothing, so it can't retire IDs that tests or code name: use a "
                       f"lite change whose sprint updates them" for e in check_removals(change).errors]
    return rep


def _check_topics(change: Change, record: Record, rep: Report) -> None:
    for topic, why in record.skipped.items():
        if topic not in TOPICS:
            rep.err(WHERE, f"section 8: '{topic}' is no topic ({', '.join(TOPICS)})")
        elif not why:
            rep.err(WHERE, f"section 8: '{topic}: N/A' needs the reason")
    for topic in NEEDED_TOPICS[change.track]:
        has = any(("areas" if AREA_RE.fullmatch(page) else page, g) in TOPICS[topic] for page, b in record.changes
                  for g in (b.group, ""))
        if not has and topic not in record.skipped:
            rep.err(WHERE, f"section 8 doesn't answer '{topic}': add a block, or the line "
                    f"'- {topic.capitalize()}: N/A: <reason>' before the first page")


def _check_block(where: str, page: str, b: Block, pages: Pages, rep: Report) -> None:
    old = find(pages, page, b.key)
    if b.change == "added" and old:
        rep.err(where, f"'{b.title}' is in {page} already: mark it 'Change: modified', or give it another name")
    if b.change in ("modified", "removed") and (not old or old.group != b.group):
        rep.err(where, f"'{b.title}' is not in {page} under '{b.group}', so it can't be {b.change}")
    if b.change == "removed":
        given = read_fields(re.sub(r"(?m)^(?=\**(?:Reason|Migration)\b)", "- ", strip_comments(b.body)))
        for name in ("Reason", "Migration"):
            if not given.get(name.lower(), "").strip():
                rep.err(where, f"'{b.title}' is removed: it needs the line '{name}: ...'"
                        + (" ('none' is an answer)" if name == "Migration" else ""))
        return
    if not has_content(b.body):
        rep.err(where, f"'{b.title}' has no text")
    if re.search(r"(?m)^(?:Known difference:|Last changed by\b)", strip_comments(b.text)):
        rep.err(where, f"'{b.title}' has a line that only the script writes ('Known difference:', 'Last changed by')")
    for _, target in links(b.text):
        if not OUTSIDE_RE.match(target):
            rep.err(where, f"'{b.title}' has the relative link '{target}'. Blocks are read in two places: name the page, "
                    f"ID or decision instead")
    if page != COMPONENTS and b.text.startswith("### Component:"):
        rep.err(where, f"'{b.title}' belongs on the page {COMPONENTS}")
    if (b.group == "Requirements") != bool(re.match(r"###\s+Requirement:", b.text)):
        rep.err(where, f"'{b.title}': requirements, and only they, go under 'Requirements' of an area page")


def _check_purpose(change: Change, record: Record, rep: Report) -> None:
    """An area page says what the capability is for."""
    pages = load_master(change.ws).pages
    after = apply_changes(change.ws, pages, record.changes, change.id)[0]
    for page in sorted({p for p, _ in record.changes if capability(p) and p in after}):
        b = find(after, page, "purpose")
        if not b:
            rep.err(WHERE, f"{page} " + ("stays, so its 'Purpose' can't be removed" if page in pages else "is new")
                    + ": it needs the block 'Purpose' under 'Overview'")
        elif b.group != "Overview" or len(strip_comments(b.body).strip()) < PURPOSE_MIN:
            rep.err(WHERE, f"'Purpose' of {page} must be under 'Overview' and have at least {PURPOSE_MIN} characters")
        elif PLACEHOLDER_RE.search(re.sub(r"`[^`]*`", "", strip_comments(b.body))):
            rep.err(WHERE, f"'Purpose' of {page} still holds a placeholder")


def updated_master(ws: Workspace, record: Record, cid: str, known: Iterable[Known] = ()) -> tuple[dict[str, str | None], list[str], list[str]]:
    """(the new text of each page that this change touches, None when the page goes away; a log line per block; what
    would be wrong with the master)."""
    before = load_master(ws).pages
    after, _, problems = apply_changes(ws, before, record.changes, cid)
    noted, log, _ = apply_changes(ws, before, record.changes, cid, known)      # with the accepted departures
    texts: dict[str, str | None] = {p: write_page(p, page) for p, page in noted.items() if page != before.get(p)}
    texts |= dict.fromkeys(before.keys() - noted.keys())
    if record.changes and not problems:
        problems += differences(before, after, record.changes, {p: write_page(p, page) for p, page in after.items() if page != before.get(p)})
        was = {_no_line(e) for e in check_master(ws).errors}      # that is not this change's to answer for
        problems += [e for e in check_master(ws, texts).errors if _no_line(e) not in was]
    return texts, log, problems


def open_departures(c: Change) -> list[Known]:
    """Accepted differences from section 8 that no later sprint resolved. The master shows them as known."""
    said = [s.sprint for _, s in approved(c, "sprint") if s.sprint and c.state["sprints"][str(s.sprint.n)]["status"] == "signed-off"]
    return [Known(d.page, d.key, d.text) for d in said[-1].departures] if said else []


def _no_line(problem: str) -> str:
    return re.sub(r"\bline \d+: ", "", problem)


def _check_requirements(change: Change, record: Record, rep: Report) -> None:
    living, others, gone = load_living(change.ws), other_change_ids(change), removed_before(change.ws, change.id)
    seen: dict[str, str] = {}
    count = 0
    for page, b in record.changes:
        cap = capability(page)
        if not cap or b.group != "Requirements":
            continue
        r, one = parse_requirement(b)
        rep.errors += [f"{WHERE}: {e}" for e in one.errors]
        if not r:
            continue
        count += 1
        lint_requirement(r, WHERE, rep)
        if r.id in seen and seen[r.id] != page:
            rep.err(WHERE, f"[{r.id}] is on two pages: {seen[r.id]} and {page}")
        seen[r.id] = page
        old = living.get(r.id)
        if r.section == "ADDED" and old and old[0] != cap:
            rep.err(WHERE, f"[{r.id}] exists already on the page of '{old[0]}': use a new ID")
        if r.section == "ADDED" and r.id in gone:
            rep.err(WHERE, f"[{r.id}] was removed by {gone[r.id]}, and its ID is never used again: use a new one")
        if r.id in others and r.section == "ADDED" and not old:
            rep.err(WHERE, f"[{r.id}] is also added by open change(s) {', '.join(others[r.id])}: use another ID in one of them")
        elif r.id in others:
            rep.warn(WHERE, f"[{r.id}] is also touched by open change(s) {', '.join(others[r.id])}; "
                     f"agree an order (`Needs` in the roadmap) before both are archived")
        if r.section == "MODIFIED" and old:
            dropped = sorted({sid for sid, _, _ in old[1].scenarios} - {sid for sid, _, _ in r.scenarios})
            if dropped:
                rep.warn(WHERE, f"[{r.id}] loses scenario(s) {', '.join(dropped)}: they leave the master at archive, "
                         f"and tests naming them must go too (see `trace`)")
    if change.state.get("skip_specs") and count:
        rep.err(WHERE, "skip_specs is set but section 8 changes requirements: take them out, or `set <id> skip_specs false`")
    if not count and not change.state.get("skip_specs"):
        rep.err(WHERE, "section 8 changes no requirement; for a change with no behaviour change run "
                f"`specmaker set {change.id} skip_specs true`")


def removed_before(ws: Workspace, but: str = "") -> dict[str, str]:
    """Requirement ID -> the finished change that removed it."""
    out = {}
    for cid in record_ids(ws):
        if cid != but and record_status(ws, cid) in FINISHED:
            for page, b in parse_record(read(record_path(ws, cid))).changes:
                if capability(page) and b.group == "Requirements" and b.change == "removed":
                    out[b.key] = cid
    return out

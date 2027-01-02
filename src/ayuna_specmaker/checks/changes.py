"""Section 8 of a record, the changes to the design, against the master as it is now (design 3.6)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

from ..approvals.statement import approved
from ..linked.projects import EVIDENCE_RE, evidence_problem
from ..markdown import links, strip_comments
from ..model.blocks import (
    CONTRACTS,
    IMPLEMENTATIONS,
    INDEX,
    RESERVED,
    Block,
    capability,
    groups_of,
    holds_requirements,
    kind_of,
    write_page,
)
from ..model.building import before, load_record
from ..model.header import FINISHED, record_status
from ..model.master import Known, Pages, apply_changes, differences, find
from ..model.record import WHERE, Record, parse_record, read_fields, record_ids, record_path
from ..model.shown import Design
from ..model.workspace import Change, Workspace
from ..specs import check_removals, lint_requirement, load_living, other_change_ids, parse_requirement
from ..system.drafts import files_after
from ..system.revisions import names_components
from ..util import Report, has_content, read
from .master import OUTSIDE_RE, check_pages, repeated_ids

# topic of section 8 -> where its blocks are: (the kind of page; group, or "" for any)
TOPICS = {
    "structure": ((INDEX, "Structure"), ("component", ""), (IMPLEMENTATIONS, "")),
    "data": (("capability", "Data"),),
    "interfaces": (("capability", "Interfaces"),),
    "flows and errors": (("capability", "Flows and errors"),),
    "cross-cutting": ((INDEX, "Cross-cutting"),),
    "technology and deployment": ((INDEX, "Technology and deployment"),),
}
NEEDED_TOPICS = {"full": list(TOPICS), "lite": ["structure", "interfaces"]}
PURPOSE_MIN = 50
PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|TBC|FIXME|XXX)\b|<[a-z][a-z \-]*>|\?\?\?|(?i:\bto be (?:decided|defined|determined|confirmed|clarified)\b|\bnobody knows\b|\bnot (?:yet )?(?:known|decided)(?: yet)?\b)")
SAME_RE = re.compile(r"(?im)^\W*No behaviou?r change\W*:\W*(\w.*)$")
# words that leave a choice to whoever builds it
VAGUE_RE = re.compile(r"(?i)\bappropriate(?:ly)? (?:library|tool|framework|service|format|value|limit|way|error|message)s?\b|\bgracefully\b|\bas (?:needed|appropriate)\b|\betc\b")


def check_changes(change: Change, record: Record | None = None) -> Report:
    """Section 8 against the master as it is now."""
    rep = Report()
    record = record or load_record(change)
    pages = before(change).pages
    if not record.changes and not record.skipped and not change.state.get("skip_specs"):
        rep.err(WHERE, "section 8 (Changes to the design) is empty: list the blocks under '## Page: <file>'")
    _check_topics(change, record, rep)
    seen: set[tuple[str, str]] = set()
    for page, b in record.changes:
        where = f"{WHERE} line {b.line}"
        groups = groups_of(page)
        if groups is None:
            rep.err(where, f"'{page}' is no page of the master: use {INDEX}, {IMPLEMENTATIONS}, <component>/{INDEX} or <component>/<capability>.md "
                    f"(kebab-case segments; no component is called {', '.join(RESERVED[:-1])} or {RESERVED[-1]})")
            continue
        if b.group not in groups:
            rep.err(where, f"'{b.group}' is no group of {page} ({', '.join(groups)})")
            continue
        if (page, b.key) in seen:
            rep.err(where, f"'{b.title}' is changed twice")
        seen.add((page, b.key))
        if page == INDEX and b.group == "Structure" and b.change != "removed" and not names_components(b):
            rep.warn(where, f"'{b.title}' doesn't say which components it changes, so none gets a row in section 2: add a line `Applies to: <components>` if it changes any")
        _check_block(where, page, b, pages, rep)
        if b.change != "removed" and (m := re.search(r"(?<![\w/.-])specmaker/(?:changes|archive|completions|design)/[^\s`)]*", strip_comments(b.body))):
            rep.err(where, f"'{b.title}' points at {m[0]}: docs/design/ must be complete without the folder specmaker/, so write here what it says")
    rep.errors += repeated_ids(change.ws)
    _check_purpose(change, record, rep)
    _check_requirements(change, record, rep)
    if rep.ok:
        for p in updated_master(change.ws, before(change), record, change.id, drafts=change.p(CONTRACTS))[2]:
            rep.err(WHERE, f"section 8 would leave the master wrong: {p}")
    if change.kind == "docs":
        _check_described(change, record, rep)
        rep.errors += [f"{e} - a docs-only change builds nothing, so it can't retire IDs that tests or code name: use a "
                       f"lite change whose sprint updates them" for e in check_removals(change).errors]
    return rep


def _check_described(change: Change, record: Record, rep: Report) -> None:
    """A `docs` change marks a component as built, so each requirement names the line of the code that does it already."""
    for page, b in record.changes:
        if b.change == "removed" or not b.text.startswith("### Requirement:"):
            continue
        found = EVIDENCE_RE.findall(b.text)
        wrong = [f"{x}: {why}" for x in found if (why := evidence_problem(change.ws, x, ["."]))]
        if len(wrong) == len(found):
            rep.err(f"{WHERE} ({page})", f"'{b.title}' needs the line of the code that does this already, as `<!-- code:<path>:<line> -->`"
                    + (f" ({'; '.join(wrong)})" if wrong else "") + "; what isn't built yet needs another kind of change")


def _check_topics(change: Change, record: Record, rep: Report) -> None:
    for topic, why in record.skipped.items():
        if topic not in TOPICS:
            rep.err(WHERE, f"section 8: '{topic}' is no topic ({', '.join(TOPICS)})")
        elif not why:
            rep.err(WHERE, f"section 8: '{topic}: N/A' needs the reason")
    for topic in NEEDED_TOPICS[change.track]:
        has = any((kind_of(page), g) in TOPICS[topic] for page, b in record.changes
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
    if b.text.startswith("### Component:") and not re.search(r"(?im)^\W*(?:Depends on|Uses|Supports)\W*:", strip_comments(b.body)):
        rep.err(where, f"'{b.title}' needs '- Depends on: <components>', or none: the order of the work follows from it")
    if not has_content(b.body):
        rep.err(where, f"'{b.title}' has no text")
    if re.search(r"(?m)^(?:Known difference:|Last changed by\b|Signed, and not built yet:)", strip_comments(b.text)):
        rep.err(where, f"'{b.title}' has a line that only the script writes ('Known difference:', 'Last changed by', 'Signed, and not built yet:')")
    for _, target in links(b.text):
        if not OUTSIDE_RE.match(target):
            rep.err(where, f"'{b.title}' has the relative link '{target}'. Blocks are read in two places: name the page, "
                    f"ID or decision instead")
    if (kind_of(page) == "component" and b.group == "Component") != b.text.startswith("### Component:"):
        rep.err(where, f"'{b.title}': the block '### Component: <name>', and only it, goes under 'Component' of <name>/{INDEX}")
    if (page == IMPLEMENTATIONS) != b.text.startswith("### Implementation:"):
        rep.err(where, f"'{b.title}': the block '### Implementation: <name>', and only it, goes under 'Implementations' of {IMPLEMENTATIONS}")
    if (b.group == "Requirements") != bool(re.match(r"###\s+Requirement:", b.text)):
        rep.err(where, f"'{b.title}': requirements, and only they, go under 'Requirements' of a page <component>/<capability>.md")


def _check_purpose(change: Change, record: Record, rep: Report) -> None:
    """The page of a capability says what it is for."""
    pages = before(change).pages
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


def updated_master(ws: Workspace, was: Design, record: Record, cid: str, known: Iterable[Known] = (),
                   drafts: Path | None = None) -> tuple[Design, list[str], list[str]]:
    """(docs/design/ after this change; a log line per block; what would be wrong with it). `was`: the design without the change, `drafts`:
    the contracts folder of the change."""
    files = files_after(was.files, apply_changes(ws, was.pages, record.changes, cid)[0], drafts)
    after, _, problems = apply_changes(ws, was.pages, record.changes, cid, contracts=files)
    noted, log, _ = apply_changes(ws, was.pages, record.changes, cid, known, files)       # with the accepted departures
    log += [f"{'signed  ' if f in files else 'removed '} {f}" for f in sorted(files.keys() | was.files.keys()) if files.get(f) != was.files.get(f)]
    if not problems:
        problems += differences(was.pages, after, record.changes, {p: write_page(p, page) for p, page in after.items() if page != was.pages.get(p)})
        ids, old = {f"decisions/{x}.md": read(record_path(ws, x)) for x in record_ids(ws)}, _texts(was)
        before = {_no_line(e) for e in check_pages(old, ids, set(was.files)).errors}      # that is not this change's to answer for
        problems += [e for e in check_pages(_texts(Design(after, files)), ids, set(files)).errors if _no_line(e) not in before]
    return Design(noted, files), log, problems


def _texts(d: Design) -> dict[str, str]:
    return {p: write_page(p, page) for p, page in d.pages.items()}


def open_departures(c: Change) -> list[Known]:
    """Accepted differences from section 8 that no later sprint resolved. The master shows them as known."""
    said = [s.sprint for _, s in approved(c, "sprint") if s.sprint and c.state["sprints"][str(s.sprint.n)]["status"] == "signed-off"]
    return [Known(d.page, d.key, d.text) for d in said[-1].departures] if said else []


def _no_line(problem: str) -> str:
    return re.sub(r"\bline \d+: ", "", problem)


def _check_requirements(change: Change, record: Record, rep: Report) -> None:
    living, others, gone = load_living(change.ws, before(change).pages), other_change_ids(change), removed_before(change.ws, change.id)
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
                rep.warn(WHERE, f"[{r.id}] loses scenario(s) {', '.join(dropped)}: they leave the master with the signature, "
                         f"and tests naming them must go too (see `trace`)")
    if change.state.get("skip_specs") and count:
        rep.err(WHERE, "skip_specs is set but section 8 changes requirements: take them out, or `set <id> skip_specs false`")
    if change.state.get("skip_specs") and change.kind in ("code", "design") and not SAME_RE.search(record.seen(5)):
        rep.err(WHERE, "skip_specs says that nobody will see a different behaviour: section 5 needs the line 'No behaviour change: <why>', which the signer sees")
    if not count and not change.state.get("skip_specs"):
        rep.err(WHERE, "section 8 changes no requirement; for a change with no behaviour change run "
                f"`specmaker set {change.id} skip_specs true`")


def removed_before(ws: Workspace, but: str = "") -> dict[str, str]:
    """Requirement ID -> the finished change that removed it."""
    out = {}
    for cid in record_ids(ws):
        if cid != but and record_status(ws, cid) in FINISHED:
            for page, b in parse_record(read(record_path(ws, cid))).changes:
                if holds_requirements(page) and b.group == "Requirements" and b.change == "removed":
                    out[b.key] = cid
    return out

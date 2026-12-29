"""The checks of a decision record: every section is answered, in its turn (design 3.6)."""

from __future__ import annotations

import re

from ..markdown import OPEN_BLOCK, links, strip_comments, unclosed
from ..model.blocks import README
from ..model.header import DRAFT, FINISHED, build_head, record_status
from ..model.record import (
    LINES,
    NAMES,
    OF_KIND,
    WHERE,
    Record,
    decisions,
    named_line,
    parse_record,
    record_ids,
    record_path,
    split_record,
    title,
)
from ..model.workspace import Change, Workspace
from ..util import Report, has_content, read
from .challenge import check_challenge
from .changes import PLACEHOLDER_RE, check_changes
from .dependencies import check_dependencies
from .experiment import check_experiment
from .impact import check_confirmed, check_covered
from .master import link_problem
from .template import without_blanks

# headings that a section must have, by track; the others are in the templates and used where they apply
FIELDS = {
    "full": {1: ["problem", "users", "goals", "non-goals", "success measures", "constraints and assumptions"],
             4: ["unknowns", "risks"], 5: ["solution", "alternatives", "settled"],
             7: ["test strategy", "migration and rollout", "phases", "file boundary"]},
    "lite": {1: ["problem", "goals", "non-goals"], 7: ["test strategy", "file boundary"]},
    "spike": {1: ["question"], 9: ["what is tried", "limit", "version", "results"]},
}
DECISION_FIELDS = {"full": ["why", "decided by", "consequences", "supersedes", "costly to reverse"],
                   "lite": ["why", "decided by", "costly to reverse"]}
WORDS = {1: 600, 2: 500, 3: 500, 4: 700, 5: 700, 6: 1500, 7: 1000, 9: 500, 10: 500}      # the templates name them
NOTHING_RE = re.compile(r"\W*(?:none|n/a|not applicable)\b[\s.:\u2013\u2014-]*", re.IGNORECASE)


def check_record(change: Change, strict: bool = False) -> Report:
    """`strict`: the design is about to be approved, so all sections must be there."""
    rep = Report()
    f = record_path(change.ws, change.id)
    if not f.is_file():
        rep.err(WHERE, f"{f.relative_to(change.ws.project).as_posix()} is missing: restore it from Git")
        return rep
    text = read(f)
    record = parse_record(text)
    for no, what in record.odd:
        rep.err(WHERE, f"line {no}: {what}")
    if unclosed(text):
        rep.err(WHERE, f"line {unclosed(text)}: {OPEN_BLOCK}")
    if split_record(text)[0].rstrip() != build_head(change).rstrip():
        rep.err(WHERE, "the title and the table under it are written only by the script, and they were edited or are "
                "out of date: `set <id> title \"...\"` writes them again".replace("<id>", change.id))
    for n in sorted(record.sections.keys() - set(OF_KIND[change.kind])) if change.kind != "docs" else ():
        if has_content(without_blanks(record.seen(n))) or n in (9, 10):
            rep.err(WHERE, f"a change of kind {change.kind} has no section {title(n)}: take it out, or `set {change.id} kind ...` moves the text aside")
    check_confirmed(change, record, rep)
    ideate = change.phase == "ideate"
    for n in _expected(change, strict):
        _check_section(change, record, n, rep)
    early = ideate and change.kind != "roadmap" and change.state.get("ideate_first")
    if early:
        for n in (6, 7, 8):
            if has_content(without_blanks(record.seen(n))):
                rep.err(WHERE, f"section {n} has content, but ideate isn't finished: settle sections 1 to 5 with the "
                        f"user first (`phase {change.id} propose`), and move this text aside")
    if 1 in record.sections and not re.search(r"^>\s*\**(TL;DR|Summary)", record.seen(1), re.MULTILINE | re.IGNORECASE):
        rep.warn(WHERE, "no '> **TL;DR**' summary at the start of section 1")
    if 6 in record.sections and 6 in OF_KIND[change.kind] and not early and (6 in _expected(change, strict) or has_content(without_blanks(record.seen(6)))):
        _check_decisions(change, record, rep)
    check_links(change.ws, change.id, record, rep)
    if not ideate and 8 in OF_KIND[change.kind]:
        rep.extend(check_changes(change, record))
    if not ideate:
        check_covered(change, record, rep)
    if change.kind == "spike":
        check_experiment(change, record, rep)
    _check_style(record, rep)
    return rep


def _expected(change: Change, strict: bool) -> list[int]:
    """The sections that must have an answer now."""
    return [n for n in OF_KIND[change.kind] if n != 10 and (n <= 5 or strict or change.phase != "ideate")]


def _check_section(change: Change, record: Record, n: int, rep: Report) -> None:
    name, fields = f"section {n} ({NAMES[n]})" if n < 9 else f"section {NAMES[n]}", FIELDS["spike" if change.kind == "spike" else change.track].get(n, [])
    if n not in record.sections:
        rep.err(WHERE, f"{name} is missing")
        return
    body = record.seen(n)
    if n in (6, 8):                         # _check_decisions and check_changes say what is missing there
        return
    if not has_content(body):
        heads = ", ".join(f"'### {key.capitalize()}'" for key in fields)
        rep.err(WHERE, f"{name} is empty; " + (f"it needs {heads}" if n not in (2, 3, 4) and fields else
                                               "if nothing applies, write 'none' with the reason"))
        return
    parts = record.fields(n)
    if n in (2, 3, 4) and NOTHING_RE.match(body) and not any(has_content(v) for k, v in parts.items() if k):
        _check_nothing(name, body, rep)
    else:
        for key in fields:
            part = record.field(n, key)
            if part is None:
                rep.err(WHERE, f"{name} needs '### {key.capitalize()}'")
            elif not has_content(part):
                rep.err(WHERE, f"'### {key.capitalize()}' in {name} is empty; if it doesn't apply, write 'none' with the reason")
            else:
                _check_nothing(f"'### {key.capitalize()}' in {name}", strip_comments(part), rep)
    if n == 3:
        _check_line(body, "Contradictions", name, rep)
        check_challenge(change, record, rep)


def _check_nothing(where: str, body: str, rep: Report) -> None:
    """'none' is an answer only with its reason."""
    said = body.strip()
    if NOTHING_RE.fullmatch(said):
        rep.err(WHERE, f"{where} says '{said}' without the reason")


def _check_line(body: str, label: str, where: str, rep: Report) -> str:
    value = named_line(body, label)
    if not value:
        rep.err(WHERE, f"{where} needs an answer in the line '{label}:' ('none' is one)")
    return value


def _check_decisions(change: Change, record: Record, rep: Report) -> None:
    body = record.seen(6)
    needs, _ = (_check_line(body, label, "section 6", rep) for label in LINES)
    if needs and not re.match(r"(?:none|no|n/a)\b", needs, re.IGNORECASE) and change.phase != "ideate" and not any(
            page == README and b.group == "Technology and deployment" for page, b in record.changes):
        rep.err(WHERE, f"section 6 names new dependencies or services: section 8 must add or change a block under "
                f"'Technology and deployment' of {README}")
    m = re.search(rf"{re.escape(LINES[1])}\**\s*:\**[ \t]*(\S.*)", body, re.IGNORECASE)
    if m and not re.match(r"(?:yes|no)\b", m.group(1), re.IGNORECASE):
        rep.err(WHERE, f"'{LINES[1]}:' in section 6 must say yes or no")
    check_dependencies(record, rep)
    found = decisions(record)
    left = "\n".join(line for line in record.fields(6)[""].splitlines()
                     if not any(label.lower() in line.lower() for label in LINES))
    if not found and not re.match(r"[-*\s]*none\b\W+\w", strip_comments(left).strip(), re.IGNORECASE):
        rep.err(WHERE, "section 6 lists no decision ('### D1: <what>'); if there is none, write 'none' with the reason")
    seen = set()
    ours = [b for page, b in record.changes if page == README and b.group == "Key decisions" and b.change != "removed"]
    for d in found:
        if d.id in seen:
            rep.err(WHERE, f"{d.id} is in section 6 twice")
        seen.add(d.id)
        if not d.title:
            rep.err(WHERE, f"{d.id} doesn't say what was decided")
        for key in DECISION_FIELDS[change.track]:
            if not d.fields.get(key, "").strip():
                rep.err(WHERE, f"{d.id} needs '- {key.capitalize()}: ...'")
        if (costly := d.fields.get("costly to reverse", "").strip()) and not re.match(r"(?:yes|no)\b", costly, re.IGNORECASE):
            rep.err(WHERE, f"{d.id}: 'Costly to reverse:' must say yes or no")
        if d.costly:
            if len(re.findall(r"^####\s+Option\b", d.text, re.MULTILINE)) < 2:
                rep.err(WHERE, f"{d.id} is costly to reverse: compare at least two '#### Option <n>: ...'")
            if change.phase != "ideate" and not any(re.search(rf"\b{re.escape(change.id)}/{d.id}\b", b.text) for b in ours):
                rep.err(WHERE, f"{d.id} is costly to reverse: section 8 must add or change a block under "
                        f"'Key decisions' of {README} that names {change.id}/{d.id}")
        for cid, other in d.supersedes:
            _check_superseded(change, d.id, cid, other, rep)


def _check_superseded(change: Change, mine: str, cid: str, other: str, rep: Report) -> None:
    f = record_path(change.ws, cid)
    if cid == change.id:
        rep.err(WHERE, f"{mine} supersedes {cid}/{other}, a decision of this same record: change that one instead")
    elif not f.is_file() or other not in {d.id for d in decisions(parse_record(read(f)))}:
        rep.err(WHERE, f"{mine} supersedes {cid}/{other}, which doesn't exist")
    elif record_status(change.ws, cid) not in FINISHED:
        rep.err(WHERE, f"{mine} supersedes {cid}/{other}, but {cid} is not built, so nothing relies on that decision")


def check_links(ws: Workspace, cid: str, record: Record, rep: Report) -> None:
    lasting = {README, *(f"decisions/{x}.md" for x in record_ids(ws) if x == cid or record_status(ws, x) != DRAFT)}
    for n in (*range(1, 8), 9, 10):
        for _, target in links(record.text(n)):
            problem = link_problem(f"decisions/{cid}.md", target, lasting)
            if problem:     # any other page and a draft can go away one day, and a finished record can't be corrected
                rep.err(WHERE, f"section {title(n)}: {problem}; a record links only to {README} and to records that were approved "
                        f"once, and names the rest in words")


def _check_style(record: Record, rep: Report) -> None:
    for n, limit in WORDS.items():
        words = len(record.seen(n).split())
        if words > limit:
            rep.warn(WHERE, f"section {title(n)} has {words} words (limit {limit}); people must be able to read this")
    for n, lines in record.sections.items():
        for name, body in record.fields(n).items():
            for item in re.findall(r"(?m)^\s*[-*]\s+\[ \]\s+(.+)$", body) if "open question" in name else []:
                rep.warn(WHERE, f"section {n} has an open question: {item[:80]}")
        for x in lines:
            if not x.kind and PLACEHOLDER_RE.search(re.sub(r"`[^`]*`", "", x.seen)):
                rep.warn(WHERE, f"line {x.no} (section {n}) looks like an unresolved placeholder: {x.seen.strip()[:80]}")

"""Impact analysis: the user confirms section 2 before anything is designed, and it covers what the design touches
(design 4.2)."""

from __future__ import annotations

import hashlib
import re

from ..approvals.statement import signed_code
from ..documents import boundary_paths
from ..files import path_named
from ..git.states import Files, NoComparison, Repo
from ..markdown import scan
from ..model.building import before, load_record
from ..model.ledger import entries
from ..model.master import find
from ..model.parts import KEEP, regression_checks, settled_differences
from ..model.record import WHERE, Record, title
from ..model.state import CODE, DESIGNS
from ..model.workspace import Change, append_ledger
from ..rework import check_rework, read_rows
from ..specs import load_living, removed_reqs
from ..system.contracts import change_contracts, contract_paths, contracts_in, delta_contract_changes
from ..system.delta import living_before
from ..util import Report, has_content
from .template import without_blanks

CONFIRMED_RE = re.compile(r"\[section 2 (\w+)\] ")


def impact_mark(record: Record) -> str:
    return hashlib.sha256(record.seen(2).strip().encode()).hexdigest()[:16]


def confirmations(c: Change) -> list[tuple[str, str, str]]:
    """(ledger entry, fingerprint of the section 2 it is about, the user's words)."""
    return [(lid, m[1], text[m.end():]) for lid, kind, _, text in entries(c) if kind == "confirmed" and (m := CONFIRMED_RE.match(text))]


def confirmed(c: Change, record: Record) -> str:
    """The entry in which the user confirmed section 2 as it is now, with their words, or ""."""
    said = confirmations(c)
    return f"{said[-1][0]}: {said[-1][2]}" if said and said[-1][1] == impact_mark(record) else ""


def written_early(record: Record) -> list[str]:
    """What has content although only the problem and section 2 may have any before the impact is confirmed."""
    out = [f"section 1 ({name or 'its summary'})" for name, body in record.fields(1).items()
           if not name.startswith(("problem", "question")) and has_content(re.sub(r"(?m)^>\s*\**TL;DR\**\s*(<!--.*)?$", "", body))]
    return out + [f"section {title(n)}" for n in sorted(record.sections) if n > 2 and has_content(without_blanks(record.seen(n)))]


def drafted_early(c: Change) -> list[str]:
    return ["drafts in contracts/"] if any(f.is_file() for f in c.p("contracts").rglob("*")) else []


def confirm(c: Change, words: str) -> tuple[Report, str]:
    """Records that the user confirmed section 2. The first time nothing else may be there: a design that exists
    already would decide what the impact is."""
    rep, record = Report(), load_record(c)
    if not re.search(r"[^\W\d_]", words):
        rep.err("--confirm", "needs the user's own words")
    if not has_content(record.seen(2)):
        rep.err(WHERE, "section 2 (Impact) is empty; if nothing existing is touched, write 'none' with the reason")
    for x in (x for x in read_rows(record) if isinstance(x, str)):
        rep.err(WHERE, f"section 2: {x}")
    if not confirmations(c) and (early := written_early(record) + drafted_early(c)):
        rep.err(WHERE, f"the impact comes first, and the record already has {', '.join(early)}: move that draft aside, confirm the impact, then "
                "write the design")
    if rep.ok and confirmed(c, record):
        rep.err("--confirm", "section 2 is confirmed already, and it hasn't changed since")
    return rep, append_ledger(c, "confirmed", f"[section 2 {impact_mark(record)}] {words}", "impact") if rep.ok else ""


def check_confirmed(c: Change, record: Record, rep: Report) -> None:
    if confirmed(c, record):
        return
    how = f"`impact {c.id} --confirm \"<the user's words>\"`"
    if confirmations(c):
        rep.err(WHERE, f"section 2 (Impact) changed after the user confirmed it: show it to them again, then {how}")
        return
    early = written_early(record) + drafted_early(c)
    rep.err(WHERE, "the user hasn't confirmed the impact (section 2)" + (f", and nothing may be written before that but the problem: move "
            f"{', '.join(early)} aside" if early else "") + f": settle section 2 with them, then {how}")


def check_covered(c: Change, record: Record, rep: Report) -> None:
    """Section 2 names whatever exists and is changed by the design, also what follows from it."""
    said = record.seen(2)
    names, odd = regression_checks(record)
    for x in odd:
        rep.err(WHERE, f"'### Must keep working' in section 2: '{x[:60]}' must start with a scenario ID, or with the exact name of a test in backticks")
    known = {sid for _, r in load_living(c.ws, before(c).pages).values() for sid, _, _ in r.scenarios}
    gone = removed_reqs(c)
    for x in names:
        if re.fullmatch(r"[A-Z][A-Z0-9]*-\d+\.\d+", x) and (x not in known or x.rsplit(".", 1)[0] in gone):
            rep.err(WHERE, f"section 2: {x} must keep working, but " + ("section 8 removes it" if x in known else "the master design has no such scenario"))
    if c.state["approval"]:             # the design in force was held to this when it was approved
        return
    check_rework(c, record, rep)
    touched = False
    for page, b in record.changes:
        if b.change not in ("modified", "removed"):
            continue
        if b.group == "Requirements" and not re.search(rf"\b{re.escape(b.key)}\b", said):
            rep.err(WHERE, f"section 8 has {b.key} {b.change}, and section 2 (Impact) doesn't name it: add it, and have the user confirm the section again")
        touched = True
        old = find(before(c).pages, page, b.key)
        for text in old.known if old else ():
            if " ".join(text.split()) not in settled_differences(record):
                rep.err(WHERE, f"'{b.title}' has a known difference in the master. Section 2 says what becomes of it: '- Known difference: {text}: "
                        "resolved' or '... stays'")
    for key in existing_contracts(c):
        touched = True
        if not re.search(rf"(?<![\w/-]){re.escape(key)}(?![\w/-])", said):
            rep.err(WHERE, f"the design changes the contract {key}, and section 2 (Impact) doesn't name it: add it, and have the user confirm the section again")
    files = existing_files(c)
    if missing := [f for f in files if not covers(said, f)]:
        rep.err(WHERE, f"section 2 (Impact) doesn't name {', '.join(missing[:8])}{' ...' if len(missing) > 8 else ''}, which exist(s) and will be changed: add "
                "each as `path` (a pattern or a folder such as `src/auth/` counts), and have the user confirm the section again")
    if c.kind in DESIGNS and (touched or files) and not has_content("\n".join(x.text for x in scan(record.field(2, KEEP) or "") if not x.shape.cells)):
        rep.err(WHERE, "the design changes something that exists, so section 2 needs '### Must keep working': list scenario IDs or exact names of tests, "
                "or write 'none' with the reason")


def covers(said: str, path: str) -> bool:
    named = [x.strip().removeprefix("./") for x in re.findall(r"`([^`\n]+)`", said)]
    return path_named(path, named) or any(x.endswith("/") and path.startswith(x) for x in named) or \
        bool(re.search(rf"(?<![\w./-]){re.escape(path)}(?![\w/-])", said))


def existing_contracts(c: Change) -> list[str]:
    m, decls, _ = change_contracts(c)
    known = set(contract_paths(living_before(c)[0])) if m else set()
    return sorted(known & (set(decls) | (delta_contract_changes(c, m) if m else set()) | contracts_in(boundary_paths(c), m, living_before(c)[0])))


def existing_files(c: Change) -> list[str]:
    """Files in the boundary that main has, except those that this change itself brought there."""
    if c.kind not in CODE or not (wanted := boundary_paths(c)):
        return []
    try:
        repo = Repo(c.ws)
        main = repo.files("HEAD" if repo.on_main() else repo.main())
        return sorted(f for f in main if path_named(f, wanted) and f not in _own(c, repo, main))
    except NoComparison:
        return []                       # without a comparison nothing is approved anyway


def _own(c: Change, repo: Repo, main: Files) -> set[str]:
    mine = {f for s in signed_code(c) for f in s.code} | {f for s in c.state["sprints"].values() for f in s["carried"]}
    first = c.state["first_commit"] or (c.state["start"] or {}).get("commit")
    if not (mine and first and repo.has(first)):
        return set()
    before = repo.files(first)
    return {f for f in mine & main.keys() if f not in before}

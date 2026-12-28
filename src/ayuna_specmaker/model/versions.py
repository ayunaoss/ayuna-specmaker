"""The reviewed versions of a design, and what changed between them (design 5.1).

Each round of review keeps the text it was given, item by item. So a requirement that got weaker stays on the list
until it is restored or accepted, also after more edits."""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import ValidationError

from ..approvals.statement import approved
from ..specs import parse_requirement
from ..unknowns import parse_unknowns
from ..util import die, digest, write_text
from ..workspace import Change
from .blocks import Block, capability
from .design_files import design_digests
from .ledger import agreements
from .master import find, load_master
from .record import DECISION_RE, SECTIONS, WHERE, decisions, load_record
from .state import Strict, first_problem

VERSION_RE = re.compile(r"design-r(\d+)\.json")
Items = dict[str, str]
PIPE = r"\|"                           # inside a cell of a table


class Version(Strict):
    round: int
    amendments: int                     # how many there were: each one starts a new count
    wording_only: bool
    fingerprint: str
    items: Items
    master: Items                       # what the master says of the blocks that are modified or removed
    changed: dict[str, str]             # listed item -> "added", "changed" or "gone"



def fingerprint(c: Change) -> str:
    return digest(design_digests(c))[:16]


def items(c: Change) -> Items:
    """The whole design in parts that can be named: by ID, else by section or block."""
    record, out = load_record(c), Items()
    for n in range(1, 8):
        for name, text in record.fields(n).items():
            if not (n == 6 and DECISION_RE.match(f"### {name.upper()}")):
                out[f"{n}/{name}" if name else f"{n}/{SECTIONS[n].lower()}"] = text
    for d in decisions(record):
        out[d.id] = d.text
    for u in parse_unknowns(record.text(4)):
        out[u.id] = f"{u.question} | {u.affects} | {u.cls} | {u.answer}"
    for name, text in out.items():          # the rows of the register are items of their own
        if name.startswith("4/"):
            out[name] = "\n".join(ln for ln in text.splitlines() if not re.match(r"\s*\|\s*[`*]*U\d+\b", ln))
    for topic, why in record.skipped.items():
        out[f"8/{topic}"] = f"N/A: {why}"
    for page, b in record.changes:
        out |= block_items(page, b)
    for name in design_digests(c):
        if name != WHERE:
            out[name] = c.p(name).read_bytes().decode("utf-8", "replace")
    return {k: v.strip() for k, v in out.items() if v.strip()}


def block_items(page: str, b: Block) -> Items:
    gone = f"(removed)\n{b.text}" if b.change == "removed" else ""
    r = parse_requirement(b)[0] if capability(page) and b.group == "Requirements" else None
    if gone or not r:
        return {b.key if r else f"{page}#{b.key}": (gone or b.text).strip()}
    first = next((k for k, ln in enumerate(r.lines) if re.match(r"####\s+Scenario:", ln)), len(r.lines))
    return {r.id: "\n".join(r.lines[:first]).strip(),
            **{sid: "\n".join([title, *body]).strip() for sid, title, body in r.scenarios}}


def master_items(c: Change) -> Items:
    pages, out = load_master(c.ws).pages, Items()
    for page, b in load_record(c).changes:
        old = find(pages, page, b.key) if b.change in ("modified", "removed") else None
        if old:
            out |= block_items(page, old)
    return out


def version_file(c: Change, n: int) -> Path:
    return c.p(f"reviews/design-r{n}.json")


def versions(c: Change) -> list[Version]:
    out = []
    for f in c.p("reviews").glob("design-r*.json"):
        if VERSION_RE.fullmatch(f.name):
            try:
                out.append(Version.model_validate_json(f.read_bytes()))
            except ValidationError as e:
                die(f"{c.rel(f)} can't be read ({first_problem(e)}): restore it from Git")
    return sorted(out, key=lambda v: v.round)


def settled_version(c: Change, all_versions: list[Version]) -> Version | None:
    """The version that was last signed or, on lite, agreed. The text alone doesn't tell: a design that goes back to an
    earlier signed text is a new round, which nobody has approved yet."""
    rounds = [a.round for a in agreements(c)]
    if said := [s.design for _, s in approved(c, "design") if s.design and "design" in s.design.changed]:
        d = said[-1]
        rounds += [v.round for v in all_versions if (v.fingerprint, v.amendments, v.wording_only) ==
                   (d.reviewed[-1], d.amendments, d.wording_only)][-1:]
    return next((v for v in reversed(all_versions) if rounds and v.round == max(rounds)), None)


def list_changes(c: Change, wording_only: bool, before: list[Version]) -> dict[str, str]:
    """What is new or different: against the last settled version and the first one reviewed since, or else against the
    very first one. Blocks that are modified or removed are compared with the master too, once."""
    now, settled = items(c), settled_version(c, before)
    since = next((v for v in before if not settled or v.round > settled.round), None)
    bases = [v.items for v in (settled, None if wording_only and settled else since) if v]
    master = {} if wording_only else {k: v for k, v in master_items(c).items() if not settled or k not in settled.master}
    out: dict[str, str] = {}
    for base in [*bases, *([master] if master else [])]:
        # the master only says something about its own blocks
        for name in {*base, *(now if base is not master else ())}:
            if now.get(name) != base.get(name):
                out[name] = "gone" if name not in now else "changed" if name in base or out.get(name) == "changed" else "added"
    return dict(sorted(out.items()))


def of_this_count(c: Change, found: list[Version]) -> list[Version]:
    """The rounds since the last amendment. Rounds about the wording only count apart."""
    if not found:
        return []
    last, out = found[-1], []
    for v in reversed(found):
        if (v.amendments, v.wording_only) != (last.amendments, last.wording_only):
            break
        out.insert(0, v)
    settled = settled_version(c, found)
    return [v for v in out if not settled or v.round > settled.round or v is last]


def keep_version(c: Change, wording_only: bool) -> tuple[Version, bool]:
    """The version to review now, and whether it is a new round. A round that nobody reported on yet is replaced."""
    found, mark = versions(c), fingerprint(c)
    last = found[-1] if found else None
    rounds = len(c.state["amendments"])
    if last and (last.fingerprint, last.amendments, last.wording_only) == (mark, rounds, wording_only):
        return last, False
    if last and not any(c.p("reviews").glob(f"accredit-r{last.round}-*.md")):
        found.pop()
        n = last.round
    else:
        n = last.round + 1 if last else 1
    v = Version(round=n, amendments=rounds, wording_only=wording_only, fingerprint=mark, items=items(c), master=master_items(c),
                changed=list_changes(c, wording_only, found))
    c.p("reviews").mkdir(exist_ok=True)
    write_text(version_file(c, n), v.model_dump_json(indent=2) + "\n")
    write_text(changes_file(c, n), changes_text(c, v, found, len(of_this_count(c, [*found, v]))))
    return v, True


def changes_file(c: Change, n: int) -> Path:
    return c.p(f"reviews/design-r{n}-changes.md")


def changes_text(c: Change, v: Version, before: list[Version], count: int) -> str:
    """What the reviewers get beside the design."""
    out = [f"# Changes to review: {c.id}, round {v.round}", "", f"- Version: {v.fingerprint}", ""]
    if count > 3:
        out += ["Two rounds of re-review are over. Report only the marks below, and defects that the last edit caused.", ""]
    if not v.changed:
        return "\n".join([*out, "No earlier version and no text of the master to compare with: there is nothing to mark.", ""])
    out += [("Copy this table into your report under `## Changes`. Mark each item `same`, `stronger` or `weaker`, with a reason. "
            "Weaker: it promises, protects or checks less than any text shown for it below."), "", "| Item | Mark | Reason |",
            "|---|---|---|", *(f"| {name.replace('|', PIPE)} | | |" for name in v.changed), ""]
    settled = settled_version(c, before)
    since = next((x for x in before if not settled or x.round > settled.round), None)
    for name, how in v.changed.items():
        out += [f"## {name} ({how})", ""]
        old: dict[str, str] = {}
        for title, text in ((f"round {settled.round}, approved" if settled else "", settled.items.get(name) if settled else None),
                            (f"round {since.round}, first reviewed" if since else "", since.items.get(name) if since else None),
                            ("the master now", v.master.get(name))):
            if text and text != v.items.get(name) and text not in old.values():
                old[title] = text
        for title, text in (*old.items(), ("this version", v.items.get(name, "(not there any more)"))):
            out += [f"**{title[0].upper() + title[1:]}:**", "", *(f"    {ln}" for ln in text.splitlines()), ""]
    return "\n".join(out)


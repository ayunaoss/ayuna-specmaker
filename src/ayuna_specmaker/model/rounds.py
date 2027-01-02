"""A round of review: what it compares, how many there may be, and the list that its reviewers get (design 5.1)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import NamedTuple

from ..util import write_text
from .building import load_record
from .ledger import REF_RE, entries
from .reports import SERIOUS, findings, plain_name, report_name, reports_of
from .seen import remember_round, reported
from .versions import (
    PIPE,
    Items,
    Version,
    fingerprint,
    firsts_since,
    items,
    list_changes,
    master_items,
    of_this_count,
    settled_version,
    stage_of,
    version_file,
    versions,
)
from .workspace import Change

LIMIT = 3                               # rounds of one count; each more needs the user
OWNED = ("1/goals", "1/non-goals", "1/success measures", "1/constraints and assumptions", "7/file boundary", "7/contracts")
OWNED_RE = re.compile(r"D\d+|U\d+|[A-Z][A-Z0-9]*-\d+(?:\.\d+)?|(?:6|9|contracts|roadmap|milestone)/.*")
GOAL_ITEMS = {"1/goals": r"G\d+", "1/non-goals": r"NG\d+"}


DESCRIBES = ("Overview", "Structure")     # the agent corrects such text itself when the block is there already


class Draft(NamedTuple):
    version: Version
    found: list[Version]                # the rounds before it
    count: list[Version]                # those of them that belong to the same count
    new: bool


def restarts(c: Change) -> int:
    """How often the user sent the design back to work on its approach."""
    return sum(kind == "restart" for _, kind, _, _ in entries(c))


def draft(c: Change, wording_only: bool) -> Draft:
    """The version to review now, not written yet. A round that nobody reported on is replaced."""
    found, mark = versions(c), fingerprint(c)
    last, amendments, again = found[-1] if found else None, len(c.state["amendments"]), restarts(c)
    if last and (last.fingerprint, last.amendments, last.wording_only, last.stage) == (mark, amendments, wording_only, stage_of(c)):
        return Draft(last, found[:-1], of_this_count(c, found)[:-1], False)
    n = last.round + 1 if last else 1
    if last and not reported(c, last.round) and not any(f for who in ("accredit", "ideate") for f in c.p("reviews").glob(f"{who}-r{last.round}-*.md")):
        found.pop()
        n = last.round
    now = items(c)
    v = Version(round=n, stage=stage_of(c), amendments=amendments, wording_only=wording_only, fingerprint=mark, items=now, master=master_items(c),
                changed=list_changes(c, wording_only, found), rules=2, guarded=guarded(c, now), ledger=len(entries(c)), restarts=again)
    settled = settled_version(c, found)
    count = [x for x in of_this_count(c, [*found, v])[:-1] if not settled or x.round > settled.round]
    v.before = [x.round for x in count]
    if base := compared_with(v, count):
        v.recent = sorted(x for x in {*base.items, *now} if base.items.get(x) != now.get(x))
    return Draft(v, found, count, True)


def compared_with(v: Version, count: list[Version]) -> Version | None:
    """The round that `recent` looks back to. An edit that a wording round saw isn't reviewed in full yet."""
    ordinary = [x for x in count if not x.wording_only]
    return (ordinary if ordinary and not v.wording_only else count or [None])[-1]


def guarded(c: Change, now: Items) -> list[str]:
    """Goals, requirements, scenarios, decisions, contracts, dependencies, limits, unknowns, the file boundary, and every block of section 8 that
    is new, goes away, or does more than describe."""
    blocks = {f"{page}#{b.key}" for page, b in load_record(c).changes if b.group not in DESCRIBES or b.change != "modified"}
    return sorted(x for x in now if x in OWNED or x in blocks or OWNED_RE.fullmatch(x))


def names_item(text: str, item: str) -> bool:
    """Does a reference name this item? A requirement covers its scenarios, and a goal the list of goals."""
    text, name = REF_RE.sub(" ", text), plain_name(item)
    names = {name, name.split("#", 1)[-1]} | ({name.rsplit(".", 1)[0]} if re.fullmatch(r"[A-Z][A-Z0-9]*-\d+\.\d+", name) else set())
    alike = [re.escape(x) for x in names] + ([GOAL_ITEMS[name]] if name in GOAL_ITEMS else [])
    return any(re.search(rf"(?<![\w/-]){x}(?![\w-]|\.\d)", plain_name(text), re.IGNORECASE) for x in alike)


# ---- the limit

def used(count: list[Version]) -> int:
    """Rounds of a count. Beside ordinary rounds, one wording edit is free."""
    wording = sum(v.wording_only for v in count)
    return len(count) - (1 if 0 < wording < len(count) else 0)


def allowed(c: Change, count: list[Version]) -> int:
    """Three, and one more for each time that the user said so since the count began."""
    return LIMIT + sum(kind == "round" for _, kind, _, _ in entries(c)[count[0].ledger:]) if count else LIMIT


# ---- what the reviewers get

def keep(c: Change, d: Draft) -> None:
    c.p("reviews").mkdir(exist_ok=True)
    write_text(version_file(c, d.version.round), d.version.model_dump_json(indent=2) + "\n")
    write_text(changes_file(c, d.version.round), changes_text(c, d.version, d.found))
    remember_round(c, version_file(c, d.version.round))


def changes_file(c: Change, n: int) -> Path:
    return c.p(f"reviews/design-r{n}-changes.md")


def changes_text(c: Change, v: Version, before: list[Version]) -> str:
    """What the reviewers get beside the design. In a re-review the last column says what the last edit touched."""
    out = [f"# Changes to review: {c.id}, round {v.round}", "", f"- Version: {v.fingerprint}", ""]
    if v.before:
        out += ["This is a re-review. Since the last round changed: " + (", ".join(v.recent) or "nothing") + ".", ""]
    if not v.changed:
        return "\n".join([*out, "No earlier version and no text of the master to compare with: there is nothing to mark.", ""])
    head, rule, recent = ("| Item | Mark | Reason | Since the last round |", "|---|---|---|---|", v.recent) if v.before else ("| Item | Mark | Reason |", "|---|---|---|", [])
    out += [("Copy this table into your report under `## Changes`. Mark each item `same`, `stronger` or `weaker`, with a reason. "
            "Weaker: it promises, protects or checks less than any text shown for it below."), "", head, rule,
            *(f"| {name.replace('|', PIPE)} | | |" + (f" {'changed' if name in recent else ''} |".replace("  ", " ") if v.before else "") for name in v.changed), ""]
    settled = settled_version(c, before)
    first = firsts_since(before, settled, v.stage)
    for name, how in v.changed.items():
        out += [f"## {name} ({how})", ""]
        old: dict[str, str] = {}
        for title, text in ((f"round {settled.round}, approved" if settled else "", settled.items.get(name) if settled else None),
                            *((f"round {x.round}, first reviewed", x.items.get(name)) for x in first),
                            ("the master now", v.master.get(name))):
            if text and text != v.items.get(name) and text not in old.values():
                old[title] = text
        for title, text in (*old.items(), ("this version", v.items.get(name, "(not there any more)"))):
            out += [f"**{title[0].upper() + title[1:]}:**", "", *(f"    {ln}" for ln in text.splitlines()), ""]
    return "\n".join(out)


def earlier_reports(c: Change, v: Version, who: str) -> list[str]:
    """The last reports of earlier rounds with a Blocker or Major: of the same reviewer, and for consistency of all."""
    last: dict[str, str] = {}
    for n in v.before:
        for lens, text in reports_of(c, n).items():
            if who in ("consistency", lens):
                last.pop(lens, None)
                last |= {lens: report_name(n, lens)} if findings(text, *SERIOUS) else {}
    return sorted(last.values())

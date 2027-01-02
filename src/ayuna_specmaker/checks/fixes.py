"""What was corrected between the rounds of a review, and who decided it (design 5.1): the agent makes clear fixes, and
the user decides on every change of what the design promises."""

from __future__ import annotations

from typing import NamedTuple

from ..model.ledger import entries
from ..model.reports import marks, plain_name, report_text
from ..model.rounds import Draft, compared_with, names_item
from ..model.versions import Version, of_this_count, versions
from ..model.workspace import Change

DECIDED = ("fix", "decision")


class Fix(NamedTuple):
    item: str
    before: str
    after: str
    decided: str                        # the ledger entry of the user's decision, or "" for a clear fix


def undecided(c: Change, d: Draft) -> list[str]:
    """Items that only the user changes, edited since the last round without a decision in the ledger."""
    base = compared_with(d.version, d.count)
    if not base or d.version.wording_only:
        return []
    mine = {*base.guarded, *d.version.guarded}
    return [x for x in d.version.recent if x in mine and not _decision(c, x, base.ledger) and not _only_words(c, d, base, x)]


def _decision(c: Change, item: str, since: int) -> str:
    return next((lid for lid, kind, ref, _ in reversed(entries(c)[since:]) if kind in DECIDED and names_item(ref, item)), "")


def _only_words(c: Change, d: Draft, base: Version, item: str) -> bool:
    """A wording round has seen this text, and its reviewer says that it means the same."""
    return any(v.wording_only and v.round > base.round and v.items.get(item) == d.version.items.get(item)
               and marks(report_text(c, v.round, "consistency")).get(plain_name(item)) == "same" for v in d.count)


def fixes(c: Change) -> list[Fix]:
    """Every item that differs from the first round of this count."""
    count = of_this_count(c, versions(c))
    if len(count) < 2 or count[-1].rules < 2:
        return []
    first, last = count[0].items, count[-1].items
    mine = {x for v in count for x in v.guarded}
    return [Fix(x, first.get(x, ""), last.get(x, ""), _decision(c, x, count[0].ledger) if x in mine else "")
            for x in sorted({*first, *last}) if first.get(x) != last.get(x)]


def fix_lines(c: Change) -> list[str]:
    """What the person reads before the approval: each correction with the text before and after."""
    out = []
    for f in fixes(c):
        out.append(f"corrected after a review{f', as you decided ({f.decided})' if f.decided else ''}: {f.item}")
        out += [f"  {when}: {_short(a, b)}" for when, a, b in (("before", f.before, f.after), ("after", f.after, f.before))]
    return out


def _short(text: str, other: str) -> str:
    """The lines that the other text doesn't have."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and ln not in other.splitlines()]
    said = " / ".join(lines)
    return (said if len(said) <= 400 else said[:400] + " ...") or ("nothing" if not text else "(the same lines)")

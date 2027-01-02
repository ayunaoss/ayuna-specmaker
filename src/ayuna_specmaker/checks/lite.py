"""Is lite enough for this change? (design 5)"""

from __future__ import annotations

import re

from ..markdown import strip_comments
from ..model.building import load_record
from ..model.record import decisions
from ..model.state import CODE, DESIGNS
from ..model.workspace import Change
from ..specs import removed_reqs
from ..spikes import results_needed
from ..system.contracts import change_contracts
from ..unknowns import design_unknowns, spikes_named
from ..util import Report
from .backlog import check_backlog, sprint_load
from .reviews import SENSITIVE_RE

LITE_POINTS = 5
LIMITED = {*CODE, *DESIGNS}
SENSITIVE = "it touches login, secrets, personal data or payments"


def check_lite(c: Change) -> Report:
    """Checked with the go-ahead, and again before every signature: the design and the plan can change in between."""
    rep = Report()
    if c.track != "lite" or c.kind not in LIMITED:
        return rep
    to = (f"put that back, or take it in as a request (`cr add`, `ask {c.id} request ... --outcome amend`), `amend`, and then "
          f"`set {c.id} track full`" if c.state["approval"] else f"`set {c.id} track full`")
    for why in lite_problems(c):
        rep.err("track", f"lite isn't enough, because {why}: {to}")
    return rep


def check_lite_early(c: Change) -> Report:
    """What the design alone shows already. Said before the review, because the full track starts that over."""
    rep = Report()
    if c.track == "lite" and c.kind in LIMITED:
        text = strip_comments(load_record(c).text(6))
        for why in [*_by_design(c), *([SENSITIVE] if SENSITIVE_RE.search(text) else [])]:
            rep.err("track", f"lite isn't enough, because {why}: tell the user, then `set {c.id} track full`, before any review")
    return rep


def _by_design(c: Change) -> list[str]:
    out = []
    if costly := [d.id for d in decisions(load_record(c)) if d.costly]:
        out.append(f"{', '.join(costly)} is costly to reverse")
    if keys := sorted(change_contracts(c)[1]):
        out.append(f"it changes the contract {', '.join(keys)}")
    if gone := sorted(removed_reqs(c)):
        out.append(f"it removes {', '.join(gone)}")
    return out


def lite_problems(c: Change) -> list[str]:
    """Why this change needs the full track."""
    b = check_backlog(c)[1] if c.kind in CODE else None
    out, text = [], strip_comments(load_record(c).text(6))
    if b and (len(b.plan) > 1 or any(sprint_load(b, n) > LITE_POINTS for n in b.plan)):
        out.append(f"it needs more than one sprint of {LITE_POINTS} points")
    out += _by_design(c)
    done = {r.spike for r in results_needed(c)}
    if open_ := [u.id for u in design_unknowns(c) if u.cls == "spike" and not done & set(spikes_named(c, u))]:
        out.append(f"{', '.join(open_)} needs a spike that isn't finished")
    if SENSITIVE_RE.search(text) or not re.search(r"(?im)^\W*Touches login, secrets, personal data or payments\W*:\W*no\b", text):
        out.append("section 6 doesn't say 'Touches login, secrets, personal data or payments: no'")
    return out

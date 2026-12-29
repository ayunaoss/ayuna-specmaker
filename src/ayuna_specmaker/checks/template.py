"""What the templates of a record already hold, so that a blank one counts as empty."""

from __future__ import annotations

from ..model.record import LINES

LABELS = ("Contradictions", "Hours", "Money", "Result", *LINES)


def without_blanks(body: str) -> str:
    """The text without the named lines of the templates that are still blank."""
    return "\n".join(x for x in body.splitlines() if x.strip(" *-") not in {f"{label}:" for label in LABELS})

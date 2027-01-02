"""What an approval of a design covers: the record below its header, and the drafts and probe notes beside it."""

from __future__ import annotations

import hashlib
import re

from ..util import Report, read, sha256
from .record import WHERE, body_digest, record_file
from .state import CODE
from .workspace import Change

BUILDS = (*CODE, "spike")             # the kinds that have a plan and a sprint


def design_digests(change: Change) -> dict[str, str]:
    """Name -> fingerprint. The header isn't part of it: the script writes that."""
    f = record_file(change)
    out = {WHERE: body_digest(read(f), change.kind == "spike")} if f.is_file() else {}
    files = sorted(change.p("probes").glob("*.md"))      # the answers the reviewers relied on, not the probe code
    files += sorted(x for x in change.p("contracts").rglob("*") if x.is_file())
    return out | {change.rel(x): sha256(x) for x in files}


def lock_drift(change: Change) -> list[str]:
    """What differs from the design in force."""
    a = change.state["approval"]
    if not a:
        return []
    lock, now = a["lock"], design_digests(change)
    return [f"{name} (deleted)" if name not in now else f"{name} (modified)"
            for name, digest in lock.items() if now.get(name) != digest] + [f"{n} (added)" for n in now if n not in lock]


def plan_digest(c: Change) -> str | None:
    """Fingerprint of backlog.md without its ticks: progress is no change of the plan."""
    f = c.p("backlog.md")
    if c.kind not in BUILDS or not f.is_file():
        return None
    text = re.sub(r"(?m)^(\s*[-*]\s+)\[[xX~]\]", r"\1[ ]", read(f))
    return hashlib.sha256(text.encode()).hexdigest()


def unapproved(c: Change) -> Report:
    """What nobody approved or agreed to: the design, the plan or the appetite."""
    rep, a = Report(), c.state["approval"]
    if not a:
        rep.err("design", f"the design is not approved: `ask {c.id} design`, then a person runs `sign {c.id}`"
                if c.track == "full" else f"the user hasn't agreed to the design: `phase {c.id} sprint --agreed \"<their words>\"`")
        return rep
    if drift := lock_drift(c):
        rep.err("design", f"changed after it was {a['status']}: {', '.join(drift)}; put it back, `amend`, or for a pure wording fix "
                f"`ask {c.id} design --wording-only`")
    again = f"`ask {c.id} design`, then a person runs `sign {c.id}`"
    if plan_digest(c) != a["plan"]:
        rep.err("backlog.md", f"the plan changed after it was {a['status']}: put it back, or {again}")
    if c.state["appetite"] != a["appetite"]:
        rep.err("appetite", f"{c.state['appetite']} sprint(s) instead of the {a['appetite']} that were {a['status']}: {again}")
    return rep

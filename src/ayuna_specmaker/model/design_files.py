"""What an approval of a design covers: the record below its header, and the drafts and probe notes beside it."""

from __future__ import annotations

from ..util import read, sha256
from ..workspace import Change
from .record import WHERE, body_digest, record_path


def design_digests(change: Change) -> dict[str, str]:
    """Name -> fingerprint. The header isn't part of it: the script writes that."""
    f = record_path(change.ws, change.id)
    out = {WHERE: body_digest(read(f))} if f.is_file() else {}
    files = sorted(change.p("probes").glob("*.md"))      # the answers the reviewers relied on, not the probe code
    files += sorted(x for x in change.p("contracts").rglob("*") if x.is_file())
    return out | {change.rel(x): sha256(x) for x in files}


def lock_drift(change: Change) -> list[str]:
    """What differs from the approved design."""
    acc = change.state.get("accreditation") or {}
    lock = acc.get("lock") or {}
    if not lock:
        return ["lock missing from an approved design"] if acc.get("verdict") in ("approved", "conditional") else []
    now = design_digests(change)
    return [f"{name} (deleted)" if name not in now else f"{name} (modified)"
            for name, digest in lock.items() if now.get(name) != digest] + [f"{n} (added)" for n in now if n not in lock]

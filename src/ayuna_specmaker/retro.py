"""The retro file, pre-filled with the facts of the change. Its judgements stay empty, and `archive` refuses them empty."""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from .approvals.statement import approved
from .checks.findings import judged
from .checks.verifier import verification_verdict
from .forms import label_empty, section_empty, tldr_empty
from .model.building import load_record
from .model.ledger import agreements, entries
from .model.reports import findings, reports_of
from .model.state import CODE
from .model.versions import versions
from .model.workspace import Change
from .steps import plan
from .unknowns import CLASSES, unknowns_summary
from .util import TEMPLATES, read, write_text


def write_retro(c: Change) -> str:
    f = c.p("retro.md")
    if f.is_file():
        return "retro.md: kept, it was there"
    text = read(TEMPLATES / ("retro-lite.md" if c.track == "lite" else "retro.md"))
    for mark, value in {"change-id": c.id, **facts(c)}.items():
        text = text.replace(f"<!-- {mark} -->", value)
    write_text(f, text)
    return "retro.md: written, with the facts filled in"


def empty_retro_fields(c: Change) -> list[str]:
    f = c.p("retro.md")
    text = read(f) if f.is_file() else ""
    labels, heads = (("Shipped", "Drift", "Lesson"), ()) if c.track == "lite" else (
        ("Stories sized wrong, and why",) if c.kind in CODE else (), ("Outcome", "What Helped", "What Hurt", "Lessons and Actions"))
    return [*(["TL;DR"] if tldr_empty(text) else []), *(x for x in labels if label_empty(text, x)),
            *(x for x in heads if section_empty(text, x.lower()))]


def facts(c: Change) -> dict[str, str]:
    """What the backlog, the reports, the statements and the ledger say."""
    b, said, log = plan(c), [s for _, s in approved(c)], entries(c)
    sprints, reqs = c.state["sprints"], list(c.state["requests"].values())
    planned = [b.stories[x] for ids in b.plan.values() for x in ids if x in b.stories]
    reports = [read(f) for f in c.p("reviews").glob("accredit-r*-*.md")]
    verdicts = [verification_verdict(read(f)) for f in c.p("reviews").glob("sprint-*-verification*.md")]
    taken = Counter(a.type for s in said for a in s.accepted)
    weaker = {a.name for s in said for a in s.accepted if a.type == "weaker"} | {k for a in agreements(c) for k in a.weaker}
    is_now = Counter("amend" if r["status"] in ("amend", "applying", "applied") else r["status"] for r in reqs)
    unknown: dict = unknowns_summary(c) or {"by_class": {}, "escaped": 0}
    return {
        "sprints": f"{c.state['appetite']} / {len(b.plan)} / {sum(s['run'] for s in sprints.values())}",
        "points": f"{sum(s.points for s in planned)} / {sum(s.points for s in planned if s.done)}",
        "stops": str(sum(kind == "stop" for _, kind, _, _ in log)), "wait": longest_wait(c), "rounds": str(len(versions(c))),
        "findings": " / ".join(str(sum(len(findings(t, x)) for t in reports)) for x in ("blocker", "major", "nit")), "weaker": str(len(weaker)),
        "late": str(sum(j.late for v in versions(c) for lens in reports_of(c, v.round) for j in judged(c, v, lens))),
        "amendments": str(len(c.state["amendments"])), "deviations": str(sum(len(s.sprint.deviations) for s in said if s.sprint)),
        "gates": str(sum(kind == "attempt" and ref == "gates" for _, kind, ref, _ in log)), "verifier": str(verdicts.count("FAIL")), "gaps": str(taken["gap"]),
        "requests": " / ".join(map(str, (len(reqs), is_now["rejected"], is_now["deferred"], is_now["backlog"], is_now["amend"]))),
        "blockers": str(sum(r["blocker"] for r in reqs)), "rewinds": str(sum(s.action == "rewind" for s in said)),
        "unknowns": " / ".join(str(unknown["by_class"].get(k, 0)) for k in CLASSES), "escaped": str(unknown["escaped"]),
        "changes": "\n".join(f"- {page}: {x.change} {x.title}" for page, x in load_record(c).changes) or "- none"}


def longest_wait(c: Change) -> str:
    """From the last passing run of the gates to the signature after it, over all sprints."""
    passed = [(e["detail"], datetime.fromisoformat(e["at"])) for e in c.state["history"] if e["event"] == "gates"]
    waits = []
    for _, s in approved(c, "sprint"):
        at = datetime.fromisoformat(s.at)
        if s.sprint and (runs := [t for what, t in passed if what == f"sprint {s.sprint.n}: PASS" and t <= at]):
            waits.append((at - max(runs)).total_seconds() / 3600)
    return f"{max(waits):.1f} hours" if waits else "-"

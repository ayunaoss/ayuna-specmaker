"""The audit report: what an outsider needs to judge a change, and what the audit can't say (design 10)."""

from __future__ import annotations

import json
import re

from ..approvals.statement import Link, RoadmapPart, Statement, approved, chain
from ..checks.verifier import verification_verdict
from ..model.building import load_record
from ..model.header import status_of
from ..model.ledger import FINDING_KINDS, entries, words_of
from ..model.parts import dependency_checks
from ..model.record import decisions
from ..model.workspace import Change
from ..unknowns import design_unknowns
from ..util import read
from .project import Project
from .statements import signed_with

NOT_COVERED = (
    "files that no statement names, such as retro.md and what was added later; other files inside the workspace folder, scripts too, are no code",
    "times: a statement says when it was signed, and only the commit on main shows when it was there",
    "approvals on the Git host, and whether author and approver are different people",
    "results of reviews, tests and gates: they are self-reported, so run the listed gates again on the merged commit",
    "security: a gate that passes means its scanner found nothing, and nothing more",
)
LIMITS = (
    "squashing several statements into one commit keeps only the final content, plus earlier fingerprints",
    "a statement that was never merged could have been deleted",
    "a push straight to main bypasses CI",
)
DRAFTED = "reasons are drafted by the agent, confirmed by the signer"
Part = tuple[str, list[str]]


def describe(p: Project, c: Change) -> dict:
    """One change, as titled lists of lines."""
    s = c.state
    parts: list[Part] = [
        ("Decisions of people", [_decision(p, c, x, x.said) for x in chain(c) if x.said] + _agreed(c)),
        ("Roadmap, as signed with this change", [f"{name}: {ln}" for name, x in approved(c) if x.roadmap for ln in _rows(x.roadmap)]),
        *_design(c),
        (f"Code that the design doesn't affect ({DRAFTED})", [f"{r['component']} in {r['where']}: {r['why']}" for r in (s["approval"] or {}).get("rework", []) if r["outcome"] == "not affected"]),
        ("Reviews, tests and gates (self-reported)", _evidence(c)),
        ("Early code", [f"{f} (listed in {name})" for name, x in approved(c) for f in _early(x)]),
        ("Code that nobody signed, accepted by a person", sorted(s["accepted_code"])),
        (f"Accepted ({DRAFTED})", [f"{a.type} {a.name}: {a.reason} ({name})" for name, x in approved(c) for a in x.accepted]),
        (f"Deviations ({DRAFTED})", [f"sprint {x.sprint.n}: {d}" for _, x in approved(c, "sprint") if x.sprint for d in x.sprint.deviations]),
        (f"Kept against a challenge ({DRAFTED})", _ledger(c, "kept")),
        (f"Findings settled without a change ({DRAFTED})", _ledger(c, *(k for k in FINDING_KINDS if k != "kept"))),
        ("Failed attempts and stops", _ledger(c, "attempt", "stop", "resumed")),
        ("Reruns", [f"sprint {n}: {x['run']} runs" for n, x in sorted(s["sprints"].items(), key=lambda kv: int(kv[0])) if x["run"] > 1]
         + [f"rewound to {r['to']} ({r['statement']})" for r in s["rewinds"]] + [f"amendment {i}: {a['reason']}" for i, a in enumerate(s["amendments"], 1)]),
    ]
    return {"id": c.id, "title": s["title"], "status": status_of(c), "track": c.track, "kind": c.kind,
            "folder": c.dir.relative_to(p.ws.project).as_posix(), "parts": {k: v for k, v in parts if v}}


def _decision(p: Project, c: Change, x: Link, s: Statement) -> str:
    kind, who = signed_with(x)
    here = p.arrival(x)
    key = f"{kind} key{', hardware-backed' if who and who.hardware else ''}" if kind else "signature doesn't hold" if x.signed else "unsigned"
    out = f"{x.name}: {s.action} {s.verdict} by {s.name}" + (f" ({s.by})" if s.by else "") + f" at {s.at}; {key}; " + (
        f"on main since {here.date}" if here else "not on main") + f"; {s.what}"
    if s.reason:
        out += f"; reason: {s.reason}"
    return out + (f"; an agent program was around: {', '.join(s.agents)}" if s.agents and x.signed else "")


def _agreed(c: Change) -> list[str]:
    a = c.state["approval"]
    return [f"{a['source']}: agreed in chat at {a['at']}, not signed yet. The words that were written down: {words_of(c, a['source'])}"] if a and a["status"] == "agreed" else []


def _early(s: Statement) -> list[str]:
    return sorted({*(s.design.early if s.design else ()), *(s.sprint.early if s.sprint else ())})


def _rows(part: RoadmapPart) -> list[str]:
    said = [f"{x}: " + (f"{r.sprints} sprint(s), needs {', '.join(r.needs) or 'nothing'}" if r else "taken out") for x, r in part.rows.items()]
    return [*said, f"in total {part.total} sprint(s), before: {part.before}"]


def _ledger(c: Change, *kinds: str) -> list[str]:
    return [f"{lid} {kind}: {text}" for lid, kind, _, text in entries(c) if kind in kinds]


def _design(c: Change) -> list[Part]:
    r = load_record(c)

    def line(n: int, name: str) -> list[str]:
        """'Name: text' with the lines right below it."""
        m = re.search(rf"(?ims)^\W*{name}\W*?:[*_ \t]*(.*?)(?=\n[ \t]*\n[ \t]*(?:#|\w[^\n]*:)|\n#|\Z)", r.seen(n))
        return [" ".join(x.split()) for x in m[1].splitlines() if x.strip()] if m else []

    return [
        ("Design decisions", [f"{d.id}: {d.title}" + (f"; decided by {by}" if (by := d.fields.get("decided by")) else "") for d in decisions(r)]),
        ("Contradictions", line(3, "Contradictions")),
        ("Unknowns", [f"{u.id} ({u.cls}): {u.question} - {u.answer}" for u in design_unknowns(c)]),
        ("New dependencies or services", line(6, "New dependencies or services")),
        ("Security check of the new dependencies (self-reported)", ["; ".join(f"{k}: {v}" for k, v in row.items()) for row in dependency_checks(r)]),
    ]


def _evidence(c: Change) -> list[str]:
    folder, out = c.p("reviews"), []
    rounds: dict[int, list[str]] = {}
    for f in sorted(folder.glob("accredit-r*.md")) if folder.is_dir() else []:
        if m := re.fullmatch(r"accredit-r(\d+)-(.+)\.md", f.name):
            rounds.setdefault(int(m[1]), []).append(m[2])
    out += [f"design review round {n}: {', '.join(names)}" for n, names in sorted(rounds.items())]
    if ideas := sorted(f.stem for f in folder.glob("ideate-r*.md")) if folder.is_dir() else []:
        out.append(f"reviews of the idea: {', '.join(ideas)}")
    for f in sorted(folder.glob("sprint-*-verification*.md")) if folder.is_dir() else []:
        out.append(f"{f.name}: {verification_verdict(read(f)) or 'no verdict'}")
    for f in sorted(folder.glob("sprint-*-gates.json")) if folder.is_dir() else []:
        out += _gates(f.name, read(f))
    return out


def _gates(name: str, text: str) -> list[str]:
    try:
        g = json.loads(text)
        cases = list(g["scenarios"].values())
        return [f"{name}: {'passed' if g['passed'] else 'failed'}, {cases.count('passed')} of {len(cases)} scenario(s) proven"] + [
            f"{name}: run again: `{r['cmd']}`" + (f" in {r['cwd']}" if r["cwd"] != "." else "") for r in g["results"]]
    except (ValueError, KeyError, TypeError, AttributeError):
        return [f"{name}: can't be read"]


def render(a: dict) -> str:
    """The report as text. `a` is what --json prints."""
    out = [f"# specmaker audit: {a['verdict']}", ""]
    out += [f"specmaker {a['release']}, commit {a['commit'][:12]}" + (f", against {a['base']}" if a["base"] else "") + f", approvers: {a['approvers'] or 'none'}"]
    for title, lines in (("Problems", a["problems"]), ("Listed, no failure", a["listed"]), ("Code on main today", a["on_main"]), ("Components", a["components"]), ("Reported by other projects", a["reported"])):
        out += ["", f"## {title}", "", *(f"- {x}" for x in lines)] if lines else []
    for c in a["changes"]:
        out += ["", f"## {c['id']}: {c['title']}", "", f"{c['status']}, {c['track']} {c['kind']} change, {c['folder']}/"]
        for title, lines in c["parts"].items():
            out += ["", f"### {title}", "", *(f"- {x}" for x in lines)]
    for title, lines in (("Not covered", a["not_covered"]), ("Limits", a["limits"])):
        out += ["", f"## {title}", "", *(f"- {x}" for x in lines)]
    return "\n".join(out) + "\n"

"""The accreditation record, which the script writes, and what is still open in it (design 5)."""

from __future__ import annotations

from ..instructions import BLIND
from ..model.header import EMAIL_RE
from ..model.ledger import entries
from ..model.reports import VERDICT_RE, findings, report_name, report_text, reports_of
from ..model.versions import Version, of_this_count, versions
from ..model.workspace import Change
from ..util import Report, read, write_text
from .findings import Judged, judged, stance, to_fix
from .fixes import fixes
from .reviews import check_reviews, preset_of
from .verifier import checked_again


def write_accreditation(c: Change) -> str:
    """The accreditation record, from the reviews and the ledger: who reviewed what, and how each finding was settled.
    One that a statement covers is never written again. Returns its path in the change folder."""
    found = versions(c)
    count = of_this_count(c, found)
    text = accreditation_text(c, count)
    n = 1
    while (f := c.p(f"reviews/design-r{count[-1].round}-accreditation{'' if n == 1 else f'-{n}'}.md")).is_file() and read(f) != text:
        if not covered(c, c.rel(f)):
            break
        n += 1
    write_text(f, text)
    return c.rel(f)


def covered(c: Change, name: str) -> bool:
    from ..approvals.statement import chain
    return any(x.said and x.said.verdict == "approved" and name in x.said.files for x in chain(c))


def accreditation_text(c: Change, count: list[Version]) -> str:
    rows, reviewers = [], []
    for i, v in enumerate(count):
        for lens, text in reports_of(c, v.round).items():
            m = VERDICT_RE.search(text)
            reviewers.append(f"| {v.round} | {lens} | {m[1].upper() if m else 'not finished'} |")
            for j in judged(c, v, lens):
                again = next((report_name(w.round, lens) + ("" if lens == BLIND or checked_again(t).get(j.finding.id) == "fixed" else OPEN) for w in count[i + 1:]
                              if (t := report_text(c, w.round, lens))), "")
                cell = " ".join(f"{j.finding.title}{' (found late)' if j.late else ''} | {_settled(c, j, again)}".split())
                rows.append(f"| {j.report.removesuffix('.md')}#{j.finding.id} | {j.finding.severity.capitalize()} | {EMAIL_RE.sub('(e-mail left out)', cell)} |")
    short = [f"# Accreditation: {c.id}", "", f"Written by the script from the reviews and the ledger. Preset: {preset_of(c)}.", "",
             "| Round | Reviewer | Verdict |", "|---|---|---|", *reviewers, ""]
    return "\n".join([*short, *(["| Finding | Severity | Title | Settled |", "|---|---|---|---|", *rows, ""] if rows else
                                ["No Blocker and no Major.", ""]), *_corrections(c)])


OPEN = " (open)"


def _settled(c: Change, j: Judged, again: str) -> str:
    """How a finding ended. `again`: the next report of its reviewer, which says whether it is fixed."""
    if said := stance(c, j):
        return f"{said[1]} ({said[0]}): {next(text for lid, _, _, text in entries(c) if lid == said[0])}"
    if j.void:
        return "**open**"
    if again.endswith(OPEN):
        return f"raised again in {again.removesuffix(OPEN)}"
    return "fixed, and reviewed again" if again and (not j.late or to_fix(c, j)) else "**open**"


def _corrections(c: Change) -> list[str]:
    """Each item that differs from the first reviewed version, in full."""
    out = []
    for f in fixes(c):
        out += [f"### {f.item}", "", f"Decided by the user: {f.decided}" if f.decided else "Corrected by the agent.", ""]
        for when, text in (("Before", f.before), ("After", f.after)):
            out += [f"{when}:", "", *(f"    {ln}" for ln in (text or "(not there)").splitlines()), ""]
    return ["## Corrections since the first round", "", *out] if out else []


def void_findings(c: Change) -> list[str]:
    """Findings that still don't say what they break, so that the user decides on them."""
    return [f"{j.ref} {j.finding.title}: it {j.problem}" for v in of_this_count(c, versions(c)) for lens in reports_of(c, v.round)
            for j in judged(c, v, lens) if j.void and not stance(c, j)]


def nits(c: Change) -> list[str]:
    """Of the last round. The signer sees them, because a reviewer can take a serious finding for a small one."""
    last = versions(c)[-1:]
    return [f"{report_name(v.round, lens).removesuffix('.md')}#{k} {title}" for v in last for lens, text in reports_of(c, v.round).items() for k, title in findings(text, "nit")]


def open_majors(c: Change) -> list[str]:
    return [ln for ln in accreditation_text(c, of_this_count(c, versions(c))).splitlines() if ln.endswith("**open** |")]


def check_challenger(c: Change, accepted: tuple[str, ...] = ()) -> Report:
    """Ideate ends when a fresh reviewer has argued against sections 1 to 5, and each challenge is settled."""
    rep = check_reviews(c, accepted=accepted, at_ask=c.kind == "roadmap")
    if versions(c):
        for row in open_majors(c):
            finding = row.split("|")[1].strip()
            rep.err("reviews/", f"{finding} is open: change the record and have it reviewed again, or the user keeps it: "
                    f"`ledger {c.id} --kind kept --ref {finding} \"<the reason>\"`")
    return rep

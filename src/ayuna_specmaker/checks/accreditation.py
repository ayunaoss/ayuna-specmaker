"""The accreditation record, which the script writes, and what is still open in it (design 5)."""

from __future__ import annotations

from ..model.header import EMAIL_RE
from ..model.ledger import FINDING_KINDS, entries, finding_outcomes
from ..model.versions import Version, of_this_count, versions
from ..model.workspace import Change
from ..util import Report, read, write_text
from .reviews import VERDICT_RE, check_reviews, findings, preset_of, report_text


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
    outcomes, said = finding_outcomes(c), {lid: text for lid, _, _, text in entries(c)}
    rows, reviewers = [], []
    for i, v in enumerate(count):
        for f in sorted(c.p("reviews").glob(f"accredit-r{v.round}-*.md")):
            text, lens = read(f), f.stem.split("-", 2)[2]
            m = VERDICT_RE.search(text)
            reviewers.append(f"| {v.round} | {lens} | {m[1].upper() if m else 'not finished'} |")
            for g, title in findings(text, "blocker", "major"):
                stance = [(lid, k) for lid, k in outcomes.get((f.name, g), []) if k in FINDING_KINDS]
                again = any(report_text(c, w.round, lens) for w in count[i + 1:])
                how = (f"{stance[-1][1]} ({stance[-1][0]}): {said.get(stance[-1][0], '')}" if stance
                       else "fixed, and reviewed again" if again else "**open**")
                cell = " ".join(f"{title} | {how}".split())
                sev = "Blocker" if (g, title) in findings(text, "blocker") else "Major"
                rows.append(f"| {f.stem}#{g} | {sev} | {EMAIL_RE.sub('(e-mail left out)', cell)} |")
    short = [f"# Accreditation: {c.id}", "", f"Written by the script from the reviews and the ledger. Preset: {preset_of(c)}.", "",
             "| Round | Reviewer | Verdict |", "|---|---|---|", *reviewers, ""]
    return "\n".join([*short, *(["| Finding | Severity | Title | Settled |", "|---|---|---|---|", *rows, ""] if rows else
                                ["No Blocker and no Major.", ""])])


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

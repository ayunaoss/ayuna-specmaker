"""What a verifier report says: its verdict, findings, and how the build compares with the design (design 5, 7)."""

from __future__ import annotations

import re

from ..markdown import placed, unclosed
from ..util import Report

CODE_RE = re.compile(r"^\W*Code\W*:\W*(\w+)", re.MULTILINE | re.IGNORECASE)
BLOCK_RE = re.compile(r"\s*[-*+]?\s*\**Block\**\s*:\s*`?([^`#\n]+)#([^`\n]+?)`?\s*", re.IGNORECASE)


def verification_verdict(text: str) -> str | None:
    """The binding verdict of a verifier report: its last Verdict line (a header line may come first)."""
    found = re.findall(r"^\W*Verdict\W*:\s*(PASS-WITH-NOTES|PASS|FAIL)\b", text, re.MULTILINE | re.IGNORECASE)
    return found[-1].upper() if found else None


FINDING_RE = re.compile(r"(G\d+)[ \t]+\[(Blocker|Major|Nit)\][ \t]*(.*)", re.IGNORECASE)
SEVERITY_RE = re.compile(r"\[[^\w\[\]]*(?:Blocker|Major)[^\w\[\]]*\]", re.IGNORECASE)
# a line that opens with a severity, or with an id and a severity: '- **Major**: x', '| G1 | Major | x |'
LOOSE_FINDING_RE = re.compile(r"^[\W_]*(?:\d+[.)][\W_]*)?(?:G\d+\b[^\w\n]*(?:Blocker|Major)\b|"
                              r"(?:severity\W*)?(?:Blocker|Major)s?(?:\s+findings?)?(?:\*\*|__|\s*[\])}:|\u2013\u2014]|\s+-\s))(.*)$", re.IGNORECASE)
EARLIER_ROUND_RE = re.compile(r"\b(?:round \d+|r\d+)\b", re.IGNORECASE)


def read_findings(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """([(severity, 'G1 <title>')], lines that look like a finding but are not in the report format)."""
    found: list[tuple[str, str]] = []
    odd: list[str] = []
    for x, name in placed(text):
        ln, here = x.seen, name.startswith("findings")
        if x.kind:
            m = FINDING_RE.match(ln.strip().removeprefix("###").strip()) if ln.startswith("###") else None
            if here and m and m.group(2).lower() != "nit":
                odd.append(ln.strip())
        elif x.shape.level == 3 and (m := FINDING_RE.fullmatch(x.shape.title)):
            found.append((m.group(2).lower(), f"{m.group(1).upper()} {m.group(3)}".strip()))
        elif x.shape.level:
            if (here and x.shape.level >= 3) or SEVERITY_RE.search(ln) or re.match(r"\W*G\d+\b", x.shape.title):
                odd.append(ln.strip())
        elif here:
            loose = LOOSE_FINDING_RE.match(ln)
            none = loose and re.match(r"[\W_]*(?:none|no|\d+)\b[\W_]*(?:$|(?:Nit|Major|Blocker)s?\b)", loose.group(1) or "", re.IGNORECASE)
            closed = EARLIER_ROUND_RE.search(ln) and re.search(r"\b(?:fixed|resolved|closed)\b", ln, re.IGNORECASE) \
                and not re.search(r"\bnot\b|n't\b|\bstill\b", ln, re.IGNORECASE)
            if (loose or (SEVERITY_RE.search(ln) and re.match(r"^\s*(?:[-*+]\s|\d+[.)]\s|\*|G\d)", ln))) and not none and not closed:
                odd.append(ln.strip())
    names = [title.split()[0] for _, title in found]
    return found, odd + [f"{x}, which is there twice" for x in sorted({x for x in names if names.count(x) > 1})]


def verifier_findings(text: str, severity: str) -> list[str]:
    """'G1 <title>' for each finding of one severity in a verifier report."""
    return [title for sev, title in read_findings(text)[0] if sev == severity]


def conformance_results(text: str) -> list[str]:
    """The Result column of every table under '## Design conformance'."""
    return [x.shape.cells[-1].strip("*_` ").lower() for x, name in placed(text)
            if name.startswith("design conformance") and x.shape.cells and not x.shape.head and not x.shape.rule]


def check_conformance(text: str, where: str, verdict: str | None) -> Report:
    """The verifier must compare the build with the approved design item by item, and a verdict other than FAIL
    must agree with what it found."""
    rep = Report()
    if not any(name.startswith("findings") for _, name in placed(text)):
        rep.err(where, "has no '## Findings' section; write 'None above a Nit.' in it when there is nothing to report")
    if unclosed(text):
        rep.err(where, "a code fence or comment is never closed, so findings after it could go unseen; close it")
    odd = read_findings(text)[1]
    if odd:
        rep.err(where, f"cannot read the finding '{odd[0][:80]}'; write it as '### G<n> [Blocker|Major|Nit] <title>'")
    blockers = verifier_findings(text, "blocker")
    if blockers and verdict != "FAIL":
        rep.err(where, f"lists Blocker(s) {', '.join(blockers)} but its verdict is {verdict}; a report with a Blocker is FAIL")
    results = conformance_results(text)
    if not results:
        rep.err(where, "has no '## Design conformance' table comparing the build with the approved design")
    unknown = sorted({r or "(empty)" for r in results if r not in ("match", "differs", "missing", "extra")})
    if unknown:
        rep.err(where, f"Design conformance results must be match, differs, missing or extra (found: {', '.join(unknown)})")
    off = [r for r in results if r in ("differs", "missing", "extra")]
    if off and not blockers and not verifier_findings(text, "major"):
        rep.err(where, f"Design conformance has {len(off)} row(s) that do not match the design, but no Blocker or "
                f"Major finding reports them")
    return rep


def code_line(text: str) -> str:
    """The fingerprint of the code that the verifier looked at."""
    m = CODE_RE.search(text)
    return m[1] if m else ""


def departing(text: str) -> list[tuple[str, str, str]]:
    """(page, block, finding) for each Major that names the block of section 8 which the code doesn't follow."""
    out, title = [], ""
    for x, _ in placed(text):
        if x.kind:
            continue
        if x.shape.level:
            m = FINDING_RE.fullmatch(x.shape.title) if x.shape.level == 3 else None
            title = f"{m.group(1).upper()} {m.group(3)}".strip() if m and m.group(2).lower() == "major" else ""
        elif title and (m := BLOCK_RE.fullmatch(x.seen)):
            out.append((m[1].strip(), m[2].strip(), title.split(" ", 1)[-1]))
    return out


def checked_again(text: str) -> dict[str, str]:
    """'G1' -> fixed or open, from the table under '## Earlier findings'."""
    out = {}
    for x, name in placed(text):
        if name.startswith("earlier findings"):
            cells = [cell.strip("*_` ") for cell in x.shape.cells]
            if len(cells) >= 2 and cells[1].lower() in ("open", "fixed") and (m := re.search(r"\bG\d+\b", cells[0], re.IGNORECASE)):
                out[m[0].upper()] = cells[1].lower()
    return out


def has_findings(text: str) -> bool:
    """Is anything said under '## Findings', at least that there is nothing?"""
    return any(name.startswith("findings") and re.search(r"\w", x.seen) and x.shape.level != 2 for x, name in placed(text))


def check_earlier(text: str, before: str, where: str) -> Report:
    """A later verifier says of each Blocker and Major of the report before whether it is fixed. One that is open is a finding again."""
    rep, said = Report(), checked_again(text)
    wanted = [x.split()[0] for sev in ("blocker", "major") for x in verifier_findings(before, sev)]
    if lacks := [g for g in wanted if g not in said]:
        rep.err(where, f"must say under '## Earlier findings' whether each is fixed or open: {', '.join(lacks)}")
    still = [g for g in wanted if said.get(g) == "open"]
    if still and not verifier_findings(text, "blocker") and not verifier_findings(text, "major"):
        rep.err(where, f"marks {', '.join(still)} of the report before as open, but no Blocker or Major finding reports it")
    return rep


def earlier_marks(text: str) -> dict[str, str]:
    """'<page>#<block>' -> open or resolved, from the table under '## Earlier departures'."""
    out = {}
    for x, name in placed(text):
        if name.startswith("earlier departures"):
            cells = [cell.strip("*_` ") for cell in x.shape.cells]
            if len(cells) >= 2 and cells[1].lower() in ("open", "resolved"):
                out[cells[0]] = cells[1].lower()
    return out

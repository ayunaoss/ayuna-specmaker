"""What a verifier report says: its verdict, findings, and how the build compares with the design (design 5, 7)."""

from __future__ import annotations

import re

from ..markdown import outline, unclosed
from ..util import TABLE_RULE_RE, Report, table_cells

CODE_RE = re.compile(r"^\W*Code\W*:\W*(\w+)", re.MULTILINE | re.IGNORECASE)
BLOCK_RE = re.compile(r"^\s*[-*]\s*\**Block\**\s*:\s*`?([^`#\n]+)#([^`\n]+?)`?\s*$", re.IGNORECASE)


def verification_verdict(text: str) -> str | None:
    """The binding verdict of a verifier report: its last Verdict line (a header line may come first)."""
    found = re.findall(r"^\W*Verdict\W*:\s*(PASS-WITH-NOTES|PASS|FAIL)\b", text, re.MULTILINE | re.IGNORECASE)
    return found[-1].upper() if found else None


FINDING_RE = re.compile(r"^###[ \t]+(G\d+)[ \t]+\[(Blocker|Major|Nit)\][ \t]*(.*?)[ \t]*$", re.IGNORECASE)
SEVERITY_RE = re.compile(r"\[[^\w\[\]]*(?:Blocker|Major)[^\w\[\]]*\]", re.IGNORECASE)
# a line that opens with a severity, or with an id and a severity: '- **Major**: x', '| G1 | Major | x |'
LOOSE_FINDING_RE = re.compile(r"^[\W_]*(?:\d+[.)][\W_]*)?(?:G\d+\b[^\w\n]*(?:Blocker|Major)\b|"
                              r"(?:severity\W*)?(?:Blocker|Major)s?(?:\s+findings?)?(?:\*\*|__|\s*[\])}:|\u2013\u2014]|\s+-\s))(.*)$", re.IGNORECASE)
EARLIER_ROUND_RE = re.compile(r"\b(?:round \d+|r\d+)\b", re.IGNORECASE)


def read_findings(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """([(severity, 'G1 <title>')], lines that look like a finding but are not in the report format)."""
    found: list[tuple[str, str]] = []
    odd: list[str] = []
    for ln, fenced, name in outline(text):
        here = name.startswith("findings")
        m = FINDING_RE.match(ln)
        if m and not fenced:
            found.append((m.group(2).lower(), f"{m.group(1).upper()} {m.group(3)}".strip()))
        elif fenced:
            if here and m and m.group(2).lower() != "nit":
                odd.append(ln.strip())
        elif re.match(r"^#{3,}\s", ln):
            if (here and re.match(r"^###\s", ln)) or SEVERITY_RE.search(ln) or re.match(r"^#+\W*G\d+\b", ln):
                odd.append(ln.strip())
        elif here:
            loose = LOOSE_FINDING_RE.match(ln)
            none = loose and re.match(r"[\W_]*(?:none|no|\d+)\b[\W_]*(?:$|(?:Nit|Major|Blocker)s?\b)", loose.group(1) or "", re.IGNORECASE)
            closed = EARLIER_ROUND_RE.search(ln) and re.search(r"\b(?:fixed|resolved|closed)\b", ln, re.IGNORECASE) \
                and not re.search(r"\bnot\b|n't\b|\bstill\b", ln, re.IGNORECASE)
            if (loose or (SEVERITY_RE.search(ln) and re.match(r"^\s*(?:[-*+]\s|\d+[.)]\s|\*|G\d)", ln))) and not none and not closed:
                odd.append(ln.strip())
    return found, odd


def verifier_findings(text: str, severity: str) -> list[str]:
    """'G1 <title>' for each finding of one severity in a verifier report."""
    return [title for sev, title in read_findings(text)[0] if sev == severity]


def conformance_results(text: str) -> list[str]:
    """The Result column of every table under '## Design conformance'."""
    lines = [ln.strip() for ln, fenced, name in outline(text) if name.startswith("design conformance")]
    out: list[str] = []
    for k, st in enumerate(lines):
        header = k + 1 < len(lines) and lines[k + 1].startswith("|") and TABLE_RULE_RE.fullmatch(lines[k + 1])
        if st.startswith("|") and not header and not TABLE_RULE_RE.fullmatch(st):
            out.append(table_cells(st)[-1].strip("*_` ").lower())
    return out


def check_conformance(text: str, where: str, verdict: str | None) -> Report:
    """The verifier must compare the build with the approved design item by item, and a verdict other than FAIL
    must agree with what it found."""
    rep = Report()
    if not any(name.startswith("findings") for _, _, name in outline(text)):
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
    for ln, fenced, _ in outline(text):
        if fenced:
            continue
        if ln.startswith("#"):
            m = FINDING_RE.match(ln)
            title = f"{m.group(1).upper()} {m.group(3)}".strip() if m and m.group(2).lower() == "major" else ""
        elif title and (m := BLOCK_RE.match(ln)):
            out.append((m[1].strip(), m[2].strip(), title.split(" ", 1)[-1]))
    return out


def earlier_marks(text: str) -> dict[str, str]:
    """'<page>#<block>' -> open or resolved, from the table under '## Earlier departures'."""
    out = {}
    for ln, fenced, name in outline(text):
        if name.startswith("earlier departures") and not fenced and ln.strip().startswith("|"):
            cells = [x.strip("*_` ") for x in table_cells(ln)]
            if len(cells) >= 2 and cells[1].lower() in ("open", "resolved"):
                out[cells[0]] = cells[1].lower()
    return out

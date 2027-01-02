"""What each finished report said when the script first read it (design 5.1). A Blocker that is there once doesn't go away by an edit
of the report: it is fixed and reviewed again, or settled in the ledger."""

from __future__ import annotations

import re
from pathlib import Path

from ..util import read, text_digest
from .ledger import entries
from .reports import SERIOUS, marks, read_report
from .workspace import Change

DESIGN = "accredit-"                     # the prefix of the reports about a design
BACK = ("put the report back as its reviewer wrote it. A finding is fixed and reviewed again, or settled in the ledger, and its report stays")
REPORT_RE = re.compile(r"(?:accredit-r\d+-[\w-]+|sprint-[\w-]*verification(?:-r\d+)?)\.md")
VERDICT_RE = re.compile(r"(?im)^\W*Verdict\W*:\s*(PASS-WITH-NOTES|PASS|FAIL)\b")


def said(name: str, text: str) -> dict[str, list[str]]:
    """What counts against the work: a verdict FAIL, each Blocker and Major, and each item that is marked as weaker. Without what the script itself
    sends back: FAIL in a review of the design that names no Blocker, and a challenge that is called a Blocker."""
    challenge, found = "-challenger" in name, VERDICT_RE.findall(text)
    serious = [f for f in read_report(text) if f.severity in SERIOUS]
    if challenge or name.startswith(DESIGN) and not any(f.severity == "blocker" for f in serious):
        found = []
    return {"fail": ["FAIL"] if found and found[-1].upper() == "FAIL" else [],
            "findings": [f"{f.id} [{'Major' if challenge else f.severity.capitalize()}] {f.title}" for f in serious],
            "weaker": [x for x, m in marks(text).items() if m == "weaker"]}


def _reports(c: Change) -> dict[str, str]:
    folder = c.p("reviews")
    return {f.name: read(f) for f in sorted(folder.glob("*.md")) if REPORT_RE.fullmatch(f.name)} if folder.is_dir() else {}


def remember(c: Change) -> None:
    """Note in change.json what the finished reports say, once for each. One that went back to its reviewer is noted again after the correction."""
    known, back = c.state["seen"], {ref for _, kind, ref, _ in entries(c) if kind == "returned"}
    now = {name: said(name, text) for name, text in _reports(c).items() if VERDICT_RE.search(text)}
    new = {name: {**x, "corrected": name in back} for name, x in now.items()
           if name not in known or (name in back and not known[name]["corrected"] and {**x, "corrected": False} != known[name])
           or not any(known[name][k] for k in x) and any(x.values())}
    if new:
        c.state["seen"] = {**known, **new}
        c.save()


def remember_round(c: Change, file: Path) -> None:
    """The script wrote what this round compares, and nobody else does."""
    c.state["rounds"] = {**c.state["rounds"], file.name: text_digest(read(file))}
    c.save()


def reported(c: Change, n: int) -> bool:
    """Did anybody report in this round, also when the report is gone?"""
    return any(re.match(rf"(?:accredit|ideate)-r{n}-", x) for x in c.state["seen"])


def taken_back(c: Change, prefix: str) -> list[str]:
    """Reports that are gone, or say less now than when the script read them, and rounds that are."""
    now, out = _reports(c), []
    for name, was in c.state["seen"].items():
        if not name.startswith(prefix):
            continue
        x = said(name, now.get(name, ""))
        lost = [y for k in x for y in was[k] if y not in x[k]]
        if name not in now:
            out.append(f"{name} is gone" + (f", and it said {'; '.join(lost)}" if lost else "") + f": {BACK}")
        elif lost:
            out.append(f"{name} said {'; '.join(lost)}: {BACK}")
    for name, digest in c.state["rounds"].items() if prefix == DESIGN else ():
        f = c.p(f"reviews/{name}")
        if not f.is_file() or text_digest(read(f)) != digest:
            out.append(f"{name} was {'edited' if f.is_file() else 'taken away'}, and only the script writes it: restore it from Git")
    return out

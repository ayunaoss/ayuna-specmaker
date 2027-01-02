"""Which findings of a design review count: each Blocker and Major says what it breaks and, in a re-review, where it comes
from (design 5.1). A finding that says too little goes back to its reviewer once. After that the user decides on it."""

from __future__ import annotations

import re
from typing import NamedTuple

from ..guides import rules_of
from ..instructions import BLIND
from ..markdown import scan
from ..model.ledger import FINDING_KINDS, REF_RE, entries, finding_outcomes
from ..model.master import contract_files, load_master
from ..model.record import WHERE
from ..model.reports import SERIOUS, Finding, complete, plain_name, read_report, report_name, report_text
from ..model.rounds import names_item
from ..model.versions import Version, block_items
from ..model.workspace import Change, append_ledger
from ..util import read, text_digest

EVIDENCE_RE = re.compile(r"[`*]*(doc|code|absent):\s*[^\s`*]", re.IGNORECASE)
IDS_RE = re.compile(r"[A-Z][A-Z0-9]*-\d+(?:\.\d+)?|D\d+", re.IGNORECASE)
REASONS = ("1/goals", "1/non-goals", "1/success measures", "1/constraints and assumptions", "7/contracts")
RETURNED_RE = re.compile(r"\[report (\w+)\]")


class Judged(NamedTuple):
    """A Blocker or Major, and what becomes of it."""

    report: str
    lens: str
    round: int
    finding: Finding
    problem: str                        # what it doesn't say, or ""
    returned: bool                      # its reviewer had the chance to correct it
    late: bool                          # it was there before the last edit, and nobody saw it

    @property
    def ref(self) -> str:
        return f"{self.report}#{self.finding.id}"

    @property
    def void(self) -> bool:
        """It still doesn't say what it breaks, so the user decides on it."""
        return bool(self.problem) and self.returned

    @property
    def blocks(self) -> bool:
        return not self.late and not self.void


def judged(c: Change, v: Version, lens: str) -> list[Judged]:
    """Every Blocker and Major of one report. Rounds from before these rules are taken as they are."""
    text, name = report_text(c, v.round, lens), report_name(v.round, lens)
    found = [f for f in read_report(text) if f.severity in SERIOUS]
    if v.rules < 2 or not found:
        return [Judged(name, lens, v.round, f, "", False, False) for f in found]
    known, back = breakable(c, v, lens), _returned(c).get(name)
    out = []
    for f in found:
        problem, late = _problem(f, known), False
        if v.before and not problem:
            problem, late = ("", _late_for_blind(c, v, f)) if lens == BLIND else _origin(c, v, f)
        out.append(Judged(name, lens, v.round, f, problem, bool(back) and back != _mark(text), late))
    return out


def _mark(text: str) -> str:
    """Of the words alone: another empty line corrects nothing."""
    return text_digest(" ".join(text.split()))[:12]


def finished(c: Change, v: Version, lens: str) -> bool:
    """A report with a verdict, whose findings all count or went back once."""
    return complete(report_text(c, v.round, lens)) and not unclear(c, v, lens)


def unclear(c: Change, v: Version, lens: str) -> list[Judged]:
    """Findings that the reviewer still has to correct."""
    return [j for j in judged(c, v, lens) if j.problem and not j.void]


def send_back(c: Change, v: Version, lens: str) -> list[Judged]:
    """Note in the ledger, once for a report, that its reviewer has to correct it."""
    wrong = unclear(c, v, lens)
    name = report_name(v.round, lens)
    if wrong and name not in _returned(c):
        append_ledger(c, "returned", f"{'; '.join(f'{j.finding.id} {j.problem}' for j in wrong)} [report {_mark(report_text(c, v.round, lens))}]", name)
    return wrong


def _returned(c: Change) -> dict[str, str]:
    """Report -> fingerprint of the text that went back."""
    return {ref: m[1] for _, kind, ref, text in reversed(entries(c)) if kind == "returned" and (m := RETURNED_RE.search(text))}


# ---- what a finding breaks

def breakable(c: Change, v: Version, lens: str) -> set[str]:
    """All that a finding of this reviewer can name, in lower case."""
    out = {f"rule:{lens}-{n}" for n in rules_of(lens)}
    for name, text in {**v.master, **v.items}.items():
        if name in REASONS or IDS_RE.fullmatch(name) or "#" in name or name.startswith(("contracts/", "roadmap/", "milestone/", "keeps working: ")):
            out.add(name)
        if name in ("1/goals", "1/non-goals"):
            out |= set(re.findall(r"(?m)^\W*(N?G\d+)\b", text))
    for page, p in load_master(c.ws).pages.items():
        for b in p.blocks:
            out |= {f"{page}#{b.key}", *block_items(page, b)}
    charter = c.ws.root / "project.md"
    out |= {f"project.md#{x.shape.title}" for x in scan(read(charter)) if x.shape.level and x.shape.level > 1} if charter.is_file() else set()
    return {plain_name(x).lower() for x in (*out, *contract_files(c.ws))}


def _named(text: str, known: set[str]) -> tuple[list[str], list[str]]:
    """(what it names, what it names that isn't there). A reason may follow a name, after a dash or in brackets."""
    def bare(x: str) -> str:
        return plain_name(x).lower().removeprefix("specmaker/")
    if bare(text) in known:
        return [bare(text)], []
    names = [x for part in re.split(r"[,;]", text) if (x := bare(part))]
    short = [x if x in known else re.split(r"\s+[-\u2013\u2014(]", x, maxsplit=1)[0].strip() for x in names]
    return short, [x for x in short if x not in known]


def _problem(f: Finding, known: set[str]) -> str:
    kind = EVIDENCE_RE.match(f.evidence)
    if not kind:
        return f"needs its evidence as `doc:`, `code:` or `absent:`, and says '{f.evidence[:60] or 'nothing'}'"
    if not f.breaks:
        return "has no line `Breaks:`, which names the goal, requirement, decision, contract, block or rule that it breaks"
    names, strange = _named(f.breaks, known)
    if strange or not names:
        return f"breaks '{', '.join(strange)[:80]}', and nothing has that name"
    if kind[1].lower() == "absent" and not any(x.startswith(("rule:", "project.md#")) or re.fullmatch(r"[a-z][a-z0-9]*-\d+(?:\.\d+)?", x) for x in names):
        return "says that something is absent, and names no requirement or rule that asks for it"
    return ""


# ---- where it comes from

def _origin(c: Change, v: Version, f: Finding) -> tuple[str, bool]:
    """(what is wrong with its line `Origin`, whether it is late)."""
    said = plain_name(f.origin)
    word, _, rest = said.partition(" ")
    if word.lower().rstrip(":") == "late":
        return "", True
    if word.lower() == "earlier":
        m = REF_RE.search(rest)
        if m and int(m[1][1:].split("-")[0]) in v.before and any(
                x.id == m[2].upper() and x.severity in SERIOUS for x in read_report(report_text(c, *_of(m[1])))):
            return "", False
        return f"comes from '{rest[:60]}', and no earlier round of this review has that Blocker or Major", False
    if word.lower() == "edit":
        return ("", False) if any(names_item(rest, x) for x in v.recent) else (f"comes from the edit of '{rest[:60]}', which didn't change since the last round", False)
    return "has no line `Origin:` with `earlier <report>#G<n>`, `edit <item>` or `late`", False


def _of(stem: str) -> tuple[int, str]:
    n, _, lens = stem.lower().partition("-")
    return int(n[1:]), lens


def _late_for_blind(c: Change, v: Version, f: Finding) -> bool:
    """The comprehension reviewer isn't told what changed, so the script works it out from what the finding breaks."""
    before = [x.breaks for n in v.before for x in read_report(report_text(c, n, BLIND)) if x.severity in SERIOUS and x.breaks]
    return not any(names_item(f.breaks, x) for x in v.recent) and plain_name(f.breaks).lower() not in {plain_name(x).lower() for x in before}


# ---- what the user decided

def stance(c: Change, j: Judged) -> tuple[str, str] | None:
    """(ledger entry, kind) that settles a finding. The latest one stands."""
    return next(((lid, k) for lid, k in reversed(finding_outcomes(c).get((j.report, j.finding.id), [])) if k in FINDING_KINDS), None)


def contest_problem(c: Change, ref: str, text: str) -> str:
    """A reviewer is contradicted only with something that anyone can look up."""
    if re.search(r"-comprehension\b", ref or ""):
        return "what the comprehension reviewer didn't understand can't be contested: the text is unclear to a fresh reader, so correct it, or the user declines it"
    for kind, path in re.findall(r"\b(doc|code):\s*`?([^\s`#]+?)(?=[`#\s]|:\d|$)", text):
        if path == WHERE or any((at / path).is_file() for at in (c.ws.project, c.dir, c.ws.design)):
            return ""
        return f"{kind}:{path} isn't there"
    return "contest a finding with its proof: `doc:<file>#<section>` or `code:<path>:<line>`, and what it shows"


def to_fix(c: Change, j: Judged) -> str:
    """The entry in which the user decided to fix it now."""
    return next((lid for lid, k in reversed(finding_outcomes(c).get((j.report, j.finding.id), [])) if k == "fix"), "")

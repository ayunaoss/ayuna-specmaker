"""The reports of the design reviewers: is every change to the design reviewed, and is every finding settled?
(design 5.1; the rules reviewers follow are in review-protocol.md)"""

from __future__ import annotations

import re

from ..markdown import sections
from ..model.header import EMAIL_RE
from ..model.ledger import FINDING_KINDS, agreements, entries, finding_outcomes
from ..model.record import load_record
from ..model.versions import Version, fingerprint, of_this_count, settled_version, versions
from ..util import Report, find_section, read, table_cells, write_text
from ..workspace import Change, project_setting

PRESETS = {"quick": ("consistency", "readiness"),
           "standard": ("zoom-out", "comprehension", "critic", "consistency", "readiness"),
           "deep": ("zoom-out", "comprehension", "critic", "consistency", "readiness", "security", "codebase")}
MARKS = ("same", "stronger", "weaker")
BLIND = "comprehension"                 # gets only the design, so it marks nothing
NEW_DEPENDENCY_RE = re.compile(r"(?im)^\W*New dependencies or services\W*:\W*(\S.*)$")
SENSITIVE_RE = re.compile(r"(?im)^\W*Touches login, secrets, personal data or payments\W*:\W*yes\b")
VERDICT_RE = re.compile(r"^\s*[-*]\s*Verdict\s*:\s*(PASS-WITH-NOTES|PASS|FAIL)\b", re.MULTILINE | re.IGNORECASE)
FINDING_RE = re.compile(r"^###\s+(G\d+)\s+\[(Blocker|Major|Nit)\]\s*(.*?)\s*$", re.MULTILINE | re.IGNORECASE)
VERSION_LINE_RE = re.compile(r"^\s*[-*]\s*Version\s*:\s*`?(\w+)", re.MULTILINE | re.IGNORECASE)


def project_preset(c: Change) -> str:
    said = (project_setting(c.ws, "Default preset") or "").lower()
    return said if said in PRESETS else "standard"


def preset_of(c: Change) -> str:
    """Two reviewers on lite, whatever the project's preset. `set <id> preset` chooses a stronger review for one change;
    one that is weaker than the default, for example since the track changed, doesn't count."""
    least, order = "quick" if c.track == "lite" else project_preset(c), list(PRESETS)
    return max(least, c.state.get("preset") or least, key=order.index)


def lenses_of(c: Change) -> list[str]:
    """The reviewers of a design: those of its preset, and `security` where something new is brought in or, on full,
    where login, secrets, personal data or payments are touched."""
    out, text = list(PRESETS[preset_of(c)]), load_record(c).text(6)
    new = NEW_DEPENDENCY_RE.search(text)
    if (new and not re.match(r"none\b", new[1], re.IGNORECASE)) or (c.track == "full" and SENSITIVE_RE.search(text)):
        out += [] if "security" in out else ["security"]
    return out


def report_name(n: int, lens: str) -> str:
    return f"accredit-r{n}-{lens}.md"


def report_text(c: Change, n: int, lens: str) -> str:
    f = c.p(f"reviews/{report_name(n, lens)}")
    return read(f) if f.is_file() else ""


def complete(text: str) -> bool:
    """A finished report has its verdict and a '## Findings' heading."""
    return bool(VERDICT_RE.search(text)) and bool(re.search(r"^##\s+Findings\s*$", text, re.MULTILINE | re.IGNORECASE))


def findings(text: str, *severities: str) -> list[tuple[str, str]]:
    return [(m[1].upper(), m[3]) for m in FINDING_RE.finditer(text) if m[2].lower() in severities]


def needed_lenses(c: Change, count: list[Version]) -> list[str]:
    """Who reviews the last round of a count: everyone the first time. After a fix: consistency, whoever raised what
    was fixed, zoom-out if it takes part, and anyone who hasn't reported in this count."""
    every = ["consistency"] if count[-1].wording_only else lenses_of(c)
    if len(count) == 1:
        return every
    settled, before = finding_outcomes(c), [v.round for v in count[:-1]]
    out = ["consistency"]
    for lens in every:
        last = next((n for n in reversed(before) if complete(report_text(c, n, lens))), None)
        text = report_text(c, last, lens) if last else ""
        fixed = [g for g, _ in findings(text, "blocker", "major") if not settled.get((report_name(last or 0, lens), g))]
        if last is None or fixed or lens == "zoom-out":
            out += [] if lens in out else [lens]
    return out


def plain_name(item: str) -> str:
    """An item's name without Markdown, so that a report or an --accept needn't repeat backticks and escapes."""
    return " ".join(re.sub(r"[`*]", "", item.replace("\\|", "|")).split()).strip("_ ")


def marks(text: str) -> dict[str, str]:
    """Item (its plain name) -> mark, from the table under '## Changes'."""
    out: dict[str, str] = {}
    for ln in (find_section(sections(text, 2), "changes") or "").splitlines():
        cells = table_cells(ln) if ln.strip().startswith("|") else []
        if len(cells) >= 2 and cells[1].strip("*_` ").lower() in MARKS:
            out[plain_name(cells[0])] = cells[1].strip("*_` ").lower()
    return out


def weaker_items(c: Change, found: list[Version]) -> dict[str, str]:
    """Item -> the report that calls it weaker, as long as its text is the one that was marked and it still differs."""
    out: dict[str, str] = {}
    last = found[-1]
    listed = {plain_name(x): x for x in last.changed}
    for v in of_this_count(c, found) if last.wording_only else [v for v in found if not (s := settled_version(c, found))
                                                                or v.round > s.round]:
        for f in sorted(c.p("reviews").glob(f"accredit-r{v.round}-*.md")):
            for name, mark in marks(read(f)).items():
                if mark == "weaker" and (x := listed.get(name)) and v.items.get(x) == last.items.get(x):
                    out.setdefault(name, f.name)
    return out


def agreed_weaker(c: Change) -> dict[str, str]:
    """Item -> reason, of what was accepted as weaker with an agreement in chat, unless it was restored since: then it
    reads again as in the master design, or as in an earlier round that no reviewer marked as weaker. After any other
    edit it stays, so that the signer sees it."""
    found, out = versions(c), {}
    if not found:
        return {}
    for a in agreements(c):
        for k, why in a.weaker.items():
            name = plain_name(k)
            good = [_item(v.master, name) for v in found if v.round <= a.round]
            good += [_item(v.items, name) for v in found if v.round < a.round and not any(
                marks(read(f)).get(name) == "weaker" for f in c.p("reviews").glob(f"accredit-r{v.round}-*.md"))]
            accepted = next((_item(v.items, name) for v in found if v.round == a.round), None)
            now = _item(found[-1].items, name)
            out |= {} if now != accepted and now in good else {k: why}
    return out


def _item(items: dict, name: str) -> object:
    return next((x for k, x in items.items() if plain_name(k) == name), None)


def check_reviews(c: Change, wording_only: bool = False, accepted: tuple[str, ...] = (), at_ask: bool = True) -> Report:
    """Everything that must be true of the reviews before a design is approved or agreed. `at_ask`: marks can only be
    accepted there, so an earlier gate just names them."""
    rep, found = Report(), versions(c)
    prepare = f"run `check {c.id} design --prepare-review{' --wording-only' if wording_only else ''}`"
    if not found:
        rep.err("reviews/", f"no review was prepared: {prepare}, then dispatch the reviewers it names")
        return rep
    last = found[-1]
    if last.fingerprint != fingerprint(c) or last.amendments != len(c.state["amendments"]) or last.wording_only != wording_only:
        rep.err("reviews/", f"the design was edited after its last review (round {last.round}): {prepare} and have the edit reviewed")
        return rep
    count = of_this_count(c, found)
    for lens in needed_lenses(c, count):
        _check_report(c, last, lens, rep)
    _check_blockers(c, count, rep)
    weak, given = weaker_items(c, found), {plain_name(x) for x in accepted}
    for name, by in weak.items():
        if wording_only:
            rep.err("wording-only", f"{by} marks '{name}' as weaker, so this is no wording fix: `amend`")
        elif name not in given:
            say = rep.err if at_ask else rep.warn
            say("reviews/", f"{by} marks '{name}' as weaker: restore it, or the user accepts it: --accept \"weaker:{name}\" \"<reason>\"")
    if at_ask and (extra := sorted(given - weak.keys())):
        rep.err("--accept", f"no reviewer marks {', '.join(extra)} as weaker, so there is nothing to accept")
    return rep


def _check_report(c: Change, v: Version, lens: str, rep: Report) -> None:
    name, text = report_name(v.round, lens), report_text(c, v.round, lens)
    if not text:
        rep.err("reviews/", f"{name} is missing: round {v.round} needs the reviewer '{lens}'")
        return
    if not complete(text):
        rep.err("reviews/", f"{name} is incomplete (no 'Verdict:' line or no '## Findings'): the reviewer did not finish; "
                f"start a new one, or use the cold-read fallback")
        return
    said = VERSION_LINE_RE.search(text)
    if lens != BLIND and (not said or said[1] != v.fingerprint):
        rep.err("reviews/", f"{name} must say which version it reviewed: '- Version: {v.fingerprint}'")
    given = marks(text)
    if v.changed and lens != BLIND and (lacks := [x for x in v.changed if plain_name(x) not in given]):
        rep.err("reviews/", f"{name} doesn't mark {', '.join(lacks[:8])}{' ...' if len(lacks) > 8 else ''}: each item of "
                f"design-r{v.round}-changes.md is same, stronger or weaker")
    if v.wording_only and (off := [x for x, m in given.items() if m == "stronger"]):
        rep.err("wording-only", f"{name} marks {', '.join(off)} as stronger, so this is no wording fix: `amend`")


def _check_blockers(c: Change, count: list[Version], rep: Report) -> None:
    """A Blocker is fixed and reviewed again by the same reviewer, or settled in the ledger. It is never declined."""
    outcomes = finding_outcomes(c)
    for lens in dict.fromkeys(m[1] for f in sorted(c.p("reviews").glob("accredit-r*-*.md"))
                              if (m := re.fullmatch(r"accredit-r\d+-([a-z0-9-]+)\.md", f.name))):
        last = next((v.round for v in reversed(count) if report_text(c, v.round, lens)), None)
        if last is None:
            continue
        name, text = report_name(last, lens), report_text(c, last, lens)
        blockers = [g for g, _ in findings(text, "blocker")]
        verdict = m[1].upper() if (m := VERDICT_RE.search(text)) else ""
        if verdict == "FAIL" and not blockers:
            rep.err("reviews/", f"{name} says FAIL but lists no '### G<n> [Blocker] ...' finding")
        elif blockers and verdict and verdict != "FAIL":
            rep.err("reviews/", f"{name} lists Blocker(s) {', '.join(blockers)} but its verdict is {verdict}; "
                    f"a report with any Blocker is FAIL")
        for g in blockers:
            stance = [(lid, k) for lid, k in outcomes.get((name, g), []) if k in FINDING_KINDS]
            if stance and stance[-1][1] == "declined":
                rep.err("ledger.md", f"{stance[-1][0]} declines Blocker {name}#{g}; a Blocker is never declined: fix it and have it "
                        f"reviewed again, contest or escalate it, or carry it into the plan (`--kind condition`)")
            elif not stance:
                rep.err("reviews/", f"Blocker {name}#{g} is unresolved: fix it and have '{lens}' review it again, contest or escalate it "
                        f"(`ledger --kind contested|escalated --ref {name}#{g}`), or carry it into the plan (`--kind condition`)")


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

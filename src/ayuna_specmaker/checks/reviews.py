"""The reports of the design reviewers: is every change to the design reviewed, and is every finding settled?
(design 5.1; the rules that reviewers follow are in guides/reviewers/rules.md)"""

from __future__ import annotations

import re

from ..instructions import BLIND, FOLDER, for_design, problem_of
from ..markdown import rows, scan, sections
from ..model.building import load_record
from ..model.ledger import agreements, entries
from ..model.parts import new_dependencies
from ..model.reports import MARKS, VERDICT_RE, complete, marks, plain_name, read_report, report_name, report_text, reports_of
from ..model.seen import taken_back
from ..model.versions import Version, fingerprint, of_this_count, settled_version, stage_of, versions
from ..model.workspace import Change, project_setting
from ..util import Report, find_section
from .answers import check_answered, check_isolation, check_paraphrase
from .findings import Judged, finished, judged, stance, to_fix, unclear
from .verifier import check_earlier, has_findings, read_findings

PRESETS = {"quick": ("consistency", "readiness"),
           "standard": ("zoom-out", "comprehension", "critic", "consistency", "readiness"),
           "deep": ("zoom-out", "comprehension", "critic", "consistency", "readiness", "security", "codebase")}
CHALLENGER = "challenger"               # argues against what ideate asks for: a Major at most, which the user can turn down
SENSITIVE_RE = re.compile(r"(?im)^\W*Touches login, secrets, personal data or payments\W*:\W*yes\b")
VERSION_LINE_RE = re.compile(r"^\s*[-*]\s*Version\s*:\s*`?(\w+)", re.MULTILINE | re.IGNORECASE)


def project_preset(c: Change) -> str:
    said = re.match(r"\w*", project_setting(c.ws, "Default preset") or "")[0].lower()
    return said if said in PRESETS else "standard"


def preset_of(c: Change) -> str:
    """Two reviewers on lite, whatever the project's preset. `set <id> preset` chooses a stronger review for one change;
    one that is weaker than the default, for example since the track changed, doesn't count."""
    least, order = "quick" if c.track == "lite" else project_preset(c), list(PRESETS)
    return max(least, c.state.get("preset") or least, key=order.index)


def lenses_of(c: Change) -> list[str]:
    """The reviewers of a design: those of its preset, and `security` where something new is brought in or, on full,
    where login, secrets, personal data or payments are touched."""
    if c.kind == "spike":
        return ["readiness"]            # its one reviewer, also of the rows that its answer changes
    if c.phase == "ideate":
        return [CHALLENGER]
    record = load_record(c)
    out, text = list(PRESETS[preset_of(c)]), record.text(6)
    if new_dependencies(record) or (c.track == "full" and SENSITIVE_RE.search(text)):
        out += [] if "security" in out else ["security"]
    return out


def needed_lenses(c: Change, count: list[Version]) -> list[str]:
    """Who reviews the last round of a count: everyone the first time. After a fix: consistency, whoever raised what
    was fixed, zoom-out if it takes part, and anyone who hasn't reported in this count. After an edit of the wording:
    consistency, and who hasn't reported."""
    every, last = lenses_of(c), count[-1]
    if len(every) == 1:
        return every
    if last.wording_only and c.state["approval"]:
        return ["consistency"]
    if len(count) == 1:
        return every
    out = ["consistency"]
    for lens in every:
        seen = next((v for v in reversed(count[:-1]) if finished(c, v, lens)), None)
        fixed = not last.wording_only and (lens == "zoom-out" or any(
            (j.blocks or to_fix(c, j)) and not stance(c, j) for j in (judged(c, seen, lens) if seen else [])))
        if seen is None or fixed:
            out += [] if lens in out else [lens]
    return out


def weaker_items(c: Change, found: list[Version]) -> dict[str, str]:
    """Item -> the report that calls it weaker, until it reads again as in the master or as in an earlier round that no reviewer marked so.
    Any other edit leaves it there, and the user accepts it or not."""
    out: dict[str, str] = {}
    last = found[-1]
    listed = {plain_name(x): x for x in last.changed}
    for v in of_this_count(c, found) if last.wording_only and c.state["approval"] else [v for v in found if not (s := settled_version(c, found))
                                                                or v.round > s.round]:
        for lens, text in reports_of(c, v.round).items():
            for name, mark in marks(text).items():
                if mark == "weaker" and (x := listed.get(name)) and not _restored(c, found, v, x):
                    out.setdefault(name, report_name(v.round, lens))
    return out


def _restored(c: Change, found: list[Version], marked: Version, item: str) -> bool:
    now, name = found[-1].items.get(item), plain_name(item)
    if now == marked.items.get(item):
        return False
    good = [v.items.get(item) for v in found if v.round < marked.round and item in v.items and not any(marks(t).get(name) == "weaker" for t in reports_of(c, v.round).values())]
    return now is not None and now in [*good, *(v.master.get(item) for v in found)]


def agreed_weaker(c: Change) -> dict[str, str]:
    """Item -> reason, of what was accepted as weaker with an agreement in chat, unless it was restored since: then it
    reads again as in the master design, or as in an earlier round that no reviewer marked as weaker. After any other
    edit it stays, so that the signer sees it."""
    found, out = [v for v in versions(c) if v.stage != "answer"], {}
    if not found:
        return {}
    for a in agreements(c):
        for k, why in a.weaker.items():
            name = plain_name(k)
            good = [_item(v.master, name) for v in found if v.round <= a.round]
            good += [_item(v.items, name) for v in found if v.round < a.round and not any(
                marks(text).get(name) == "weaker" for text in reports_of(c, v.round).values())]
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
    prepare = f"run `check {c.id} --prepare-review{' --wording-only' if wording_only else ''}`"
    if not found:
        rep.err("reviews/", f"no review was prepared: {prepare}, then dispatch the reviewers it names")
        return rep
    last = found[-1]
    early = last.wording_only and not c.state["approval"]       # a wording edit before the approval is a round like the others
    if last.fingerprint != fingerprint(c) or last.amendments != len(c.state["amendments"]) or \
            (last.wording_only and not early, last.stage) != (wording_only, stage_of(c)):
        rep.err("reviews/", f"the design was edited after its last review (round {last.round}): {prepare} and have the edit reviewed")
        return rep
    count = of_this_count(c, found)
    for lens in needed_lenses(c, count):
        _check_report(c, last, lens, rep)
    settled = settled_version(c, found)
    for v in found[:-1]:                    # also the challenge of ideate, which this design was written after
        if v in count or v.stage == "ideate" and (not settled or v.round > settled.round):
            _check_earlier(c, v, rep)
    if early and (off := [x for x in last.recent if marks(report_text(c, last.round, "consistency")).get(plain_name(x), "same") != "same"]):
        rep.err("reviews/", f"the last edit isn't about the wording alone, because {', '.join(off)} changed in meaning: {prepare}, and it gets an ordinary round")
    for why in taken_back(c, "accredit-"):
        rep.err("reviews/", why)
    check_answered(c, count, rep)
    _check_blockers(c, count, rep)
    _check_late(c, count, rep)
    weak, given = weaker_items(c, found), {plain_name(x) for x in accepted}
    dropped = dropped_by_user(c)
    for name, by in weak.items():
        if wording_only:
            rep.err("wording-only", f"{by} marks '{name}' as weaker, so this is no wording fix: `amend`")
        elif name not in given and name not in dropped:
            say = rep.err if at_ask else rep.warn
            say("reviews/", f"{by} marks '{name}' as weaker: restore it, or the user accepts it: --accept \"weaker:{name}\" \"<reason>\"")
    if at_ask and (extra := sorted(given - weak.keys())):
        rep.err("--accept", f"no reviewer marks {', '.join(extra)} as weaker, so there is nothing to accept")
    return rep


def dropped_by_user(c: Change) -> dict[str, str]:
    """Item (its plain name) -> the ledger entry in which the user decided to drop it after a challenge. Until something
    is agreed or signed that counts as accepting it (design 5.1)."""
    if c.state["approval"] or c.state["amendments"] or agreements(c) or not (found := versions(c)):
        return {}
    said = [(lid, ref, text) for lid, kind, ref, text in entries(c) if kind == "decision" and ref]
    out = {}
    for item, how in found[-1].changed.items():
        name = plain_name(item)
        m = re.search(r"(?:^|[/ ])([A-Z][A-Z0-9]*-\d+(?:\.\d+)?|roadmap/[a-z0-9-]+)$", name)
        ids = {m[1].removeprefix("roadmap/")} if m else set()
        if name == "1/goals":
            ids = {g for g in re.findall(r"\bG\d+\b", _first(found, item)) if not re.search(rf"\b{g}\b", found[-1].items.get(item, ""))}
        elif how != "gone":
            continue
        hits = {x: lid for x in ids for lid, ref, _ in said if re.search(rf"(?<![\w-]){re.escape(x)}(?![\w.-])", ref)}
        if ids and hits.keys() == ids:
            out[name] = ", ".join(dict.fromkeys(hits.values()))
    return out


def dropped_weaker(c: Change) -> dict[str, str]:
    """Those that a reviewer calls weaker: the signer still sees them."""
    found, said = versions(c), dropped_by_user(c)
    return {x: f"the user dropped it after a challenge ({said[x]})" for x in weaker_items(c, found) if x in said} if found else {}


def _first(found: list[Version], item: str) -> str:
    return next((v.items[item] for v in found if item in v.items), "")


def instructions_name(n: int, lens: str) -> str:
    return f"design-r{n}-{lens}"


def _check_report(c: Change, v: Version, lens: str, rep: Report) -> None:
    name, text = report_name(v.round, lens), report_text(c, v.round, lens)
    given_to = c.p(f"{FOLDER}/{instructions_name(v.round, lens)}.md")
    if why := problem_of(given_to, for_design(c, lens, v, f"reviews/{name}")):
        rep.err("reviews/", f"{c.rel(given_to)} {why}: `check {c.id} --prepare-review` writes it, and a new reviewer uses it")
    if not text:
        rep.err("reviews/", f"{name} is missing: round {v.round} needs the reviewer '{lens}'")
        return
    if not complete(text):
        rep.err("reviews/", f"{name} is incomplete (no 'Verdict:' line or no '## Findings'): the reviewer did not finish; "
                f"start a new one, or use the cold-read fallback")
        return
    for j in unclear(c, v, lens):
        rep.err("reviews/", f"{name} is incomplete: {j.finding.id} {j.problem}. Run `check {c.id} --prepare-review`: it sends the report back to its reviewer, once")
    check_isolation(text, f"reviews/{name}", rep)
    if lens == BLIND:
        check_paraphrase(c, v, rep)
    said = VERSION_LINE_RE.search(text)
    if not said or said[1] != v.fingerprint:
        rep.err("reviews/", f"{name} must say which version it reviewed: '- Version: {v.fingerprint}'")
    title = next((x.shape.title for x in scan(text) if x.shape.level == 1), "")
    if not re.fullmatch(rf"{lens.replace('-', ' ')} review \W*round {v.round}", " ".join(re.sub(r"[-_\u2013\u2014]", " ", title).lower().split())):
        rep.err("reviews/", f"{name} starts with '{title[:60]}', and not with '# {lens.capitalize()} review - round {v.round}': is it the report of another reviewer?")
    for x in read_findings(text)[1]:
        rep.err("reviews/", f"{name}: cannot read the finding '{x[:80]}'; its reviewer writes it as '### G<n> [Blocker|Major|Nit] <title>', each with its own number")
    if not has_findings(text):
        rep.err("reviews/", f"{name} says nothing under '## Findings'; with nothing to report it says 'None above a Nit.'")
    if bare := [x.cells[0] for x in rows(find_section(sections(text, 2), "changes") or "") if len(x.cells) > 1 and x.cells[1].strip("*_` ").lower() in MARKS and not re.search(r"\w", "".join(x.cells[2:3]))]:
        rep.err("reviews/", f"{name} marks {', '.join(bare[:8])} without a reason")
    if lens != BLIND and (before := next((t for n in reversed(v.before) if (t := report_text(c, n, lens))), "")):
        rep.extend(check_earlier(text, before, f"reviews/{name}"))
    given = marks(text)
    if v.changed and lens != BLIND and (lacks := [x for x in v.changed if plain_name(x) not in given]):
        rep.err("reviews/", f"{name} doesn't mark {', '.join(lacks[:8])}{' ...' if len(lacks) > 8 else ''}: each item of "
                f"design-r{v.round}-changes.md is same, stronger or weaker")
    if v.wording_only and c.state["approval"] and (off := [x for x, m in given.items() if m == "stronger"]):
        rep.err("wording-only", f"{name} marks {', '.join(off)} as stronger, so this is no wording fix: `amend`")


def _check_earlier(c: Change, v: Version, rep: Report) -> None:
    """The reports of an earlier round of this count still stand, so what their reviewers were told must too."""
    for lens in reports_of(c, v.round):
        name = report_name(v.round, lens)
        given_to = c.p(f"{FOLDER}/{instructions_name(v.round, lens)}.md")
        if why := problem_of(given_to, for_design(c, lens, v, f"reviews/{name}"), earlier=True):
            rep.err("reviews/", f"{c.rel(given_to)} {why}: restore it from Git" + ("" if v.stage == "ideate" else
                    f"; if that can't be done, the user sends the design back (`phase {c.id} propose --back \"<their words>\"`), and the rounds count anew"))


def _check_blockers(c: Change, count: list[Version], rep: Report) -> None:
    """A Blocker is fixed and reviewed again by the same reviewer, or settled in the ledger. It is never declined."""
    for lens in sorted({x for v in count for x in reports_of(c, v.round)}):
        last = next(v for v in reversed(count) if report_text(c, v.round, lens))
        name, text = report_name(last.round, lens), report_text(c, last.round, lens)
        blockers = [f.id for f in read_report(text) if f.severity == "blocker"]
        verdict = m[1].upper() if (m := VERDICT_RE.search(text)) else ""
        if blockers and lens == CHALLENGER:
            rep.err("reviews/", f"{name}: a challenge is a Major at most, because the user may turn it down; have the reviewer correct {', '.join(blockers)}")
            continue
        if verdict == "FAIL" and not blockers:
            rep.err("reviews/", f"{name} says FAIL but lists no '### G<n> [Blocker] ...' finding")
        elif blockers and verdict and verdict != "FAIL":
            rep.err("reviews/", f"{name} lists Blocker(s) {', '.join(blockers)} but its verdict is {verdict}; "
                    f"a report with any Blocker is FAIL")
        for j in judged(c, last, lens) if lens != CHALLENGER else ():
            if j.finding.severity == "major" and j.blocks and not stance(c, j):
                rep.err("reviews/", f"Major {j.ref} is open: fix it and have '{lens}' review it again, or the user decides to leave it "
                        f"(`ledger {c.id} --kind declined --ref {j.ref} \"<their reason>\"`) or to carry it into the plan (`--kind condition`)")
            if j.finding.severity != "blocker" or not j.blocks or _turned_down(c, j, rep):
                continue
            if not stance(c, j):
                rep.err("reviews/", f"Blocker {j.ref} is unresolved: fix it and have '{lens}' review it again, contest or escalate it "
                        f"(`ledger --kind contested|escalated --ref {j.ref}`), or carry it into the plan (`--kind condition`)")


def _turned_down(c: Change, j: Judged, rep: Report) -> bool:
    said = stance(c, j)
    if not said or said[1] not in ("declined", "kept"):
        return False
    rep.err("ledger.md", f"{said[0]} ({said[1]}) turns down Blocker {j.ref}; a Blocker is never declined: fix it and have it "
            f"reviewed again, contest or escalate it, or carry it into the plan (`--kind condition`)")
    return True


def _check_late(c: Change, count: list[Version], rep: Report) -> None:
    """What a re-review found although the last edit didn't cause it: the user decides on each, so that nothing is hidden."""
    for i, v in enumerate(count):
        for j in (x for lens in reports_of(c, v.round) for x in judged(c, v, lens)):
            sev = j.finding.severity.capitalize()
            if not (j.late or j.void) or (j.late and sev == "Blocker" and _turned_down(c, j, rep)) or stance(c, j):
                continue
            if not (lid := to_fix(c, j)):
                rep.err("reviews/", f"{sev} {j.ref} {'still says too little about what it breaks' if j.void else 'was found late'}, and the user decides: fix it now (`ledger {c.id} --kind fix --ref {j.ref} \"<their words>\"`), "
                        f"carry it into the plan (`--kind condition`)" + (", or leave it (`--kind declined`)" if sev == "Major" or j.void else ""))
            elif not any(finished(c, w, j.lens) for w in count[i + 1:]):
                rep.err("reviews/", f"{sev} {j.ref} is to be fixed now ({lid}): fix it, and '{j.lens}' reviews it again")

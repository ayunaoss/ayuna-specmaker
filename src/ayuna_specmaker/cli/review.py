"""`check --prepare-review`: a round of review is prepared, and what its reports leave to do (design 5.1)."""

from __future__ import annotations

from ..checks.accreditation import open_majors as open_findings
from ..checks.accreditation import void_findings
from ..checks.answers import check_answered
from ..checks.findings import finished, send_back
from ..checks.fixes import fix_lines, undecided
from ..checks.reviews import dropped_by_user, instructions_name, lenses_of, needed_lenses, weaker_items
from ..checks.verifier import read_findings
from ..guides import GUIDES
from ..instructions import FOLDER, for_design, prompt, write_instructions
from ..model.design_files import lock_drift
from ..model.reports import complete, findings, report_name, reports_of
from ..model.rounds import LIMIT, Draft, allowed, changes_file, draft, keep, used
from ..model.seen import DESIGN, remember, taken_back
from ..model.versions import Version, of_this_count, stage_of, versions
from ..model.workspace import Change, append_ledger
from ..phases import review_report
from ..util import Report, die, read


def prepare_review(c: Change, wording_only: bool, lenses: list[str], one_more: str | None) -> int:
    """Keep the design as it is for this round, list what changed, and write the instructions of its reviewers."""
    _refuse_wrong_options(c, wording_only, lenses)
    remember(c)
    rep = review_report(c)
    print(rep.render("design"))
    if not rep.ok:
        print("correct this first, so that the reviewers don't spend their time on it")
        return 1
    if gone := taken_back(c, DESIGN):
        print("no new round: " + "\n  ".join(gone))
        return 1
    d = draft(c, wording_only)
    if not _may_start(c, d, one_more):
        return 1
    if d.new:
        keep(c, d)
    v, count = d.version, of_this_count(c, versions(c))
    print(f"round {v.round}{'' if d.new else ' (the design is unchanged)'}, version {v.fingerprint}: {len(v.changed)} item(s) to mark")
    print(f"list: {changes_file(c, v.round).relative_to(c.ws.project)}")
    waiting = _instruct(c, v, needed_lenses(c, count), lenses)
    print(f"this is round {used(count)} of {allowed(c, count)}" + (": only an earlier finding that isn't fixed, or a defect of the last edit, can block now" if v.before else ""))
    if stage_of(c) == "ideate":
        print("the challenger argues against what sections 1 to 5 ask for; a finding is a Major at most, and the user decides")
    if not wording_only and "security" in lenses_of(c):
        print("security takes part, because of the preset, or of what section 6 says")
    if not d.new:
        _outcome(c, v, waiting)
    return 0


def _refuse_wrong_options(c: Change, wording_only: bool, lenses: list[str]) -> None:
    if wording_only and c.state["approval"] and not lock_drift(c):
        die("--wording-only is for a design whose text was edited after it was approved, or after a review")
    if c.state["approval"] and not wording_only and stage_of(c) != "answer":
        die("the design is approved: `amend` before it is changed, or --wording-only for a pure wording fix")
    known = sorted(f.stem.removeprefix("lens-") for f in (GUIDES / "reviewers").glob("lens-*.md"))
    if lenses and (stage_of(c) != "ideate" or not set(lenses) <= set(known)):
        die(f"--lenses is for ideate, and takes {', '.join(known)}")


def _may_start(c: Change, d: Draft, one_more: str | None) -> bool:
    """Is another round allowed? It needs new text, the user's decision on what only they change, and a round that is left."""
    words, v = " ".join((one_more or "").split()), d.version
    if v.wording_only and not c.state["approval"] and d.new and (not d.count or d.count[-1].fingerprint == v.fingerprint):
        die("--wording-only is for a design whose text was edited after it was approved, or after a review")
    full = d.new and used([*d.count, v]) > allowed(c, d.count)
    if one_more is not None and not words:
        die("--one-more needs the user's words")
    if one_more is not None and not full:
        die(f"--one-more is for a review that used its {LIMIT} rounds, and this one didn't, or nothing was edited since")
    if full and not words:
        _stop(c, d)
        return False
    if d.new and (items := undecided(c, d)):
        print("no new round yet: only the user changes what the design promises, and since the last round changed:")
        print("\n".join(f"  {x}" for x in items))
        print(f"show them each one, with the text before and after. Then record what they said: `ledger {c.id} --kind fix --ref \"{', '.join(items)}\" \"<their words>\"`; "
              "or put the text back")
        return False
    if words:
        print(f"one more round, as the user decided: {append_ledger(c, 'round', words, f'round {v.round}')}")
    return True


def _stop(c: Change, d: Draft) -> None:
    print(f"STOP: this review used its {allowed(c, d.count)} rounds. Don't start another one, and don't edit further. Tell the user what is open, and let them choose:")
    for row in _not_settled(c):
        print(f"  not settled: {row}")
    print(f"  edited since round {d.count[-1].round}, not reviewed: {', '.join(d.version.recent) or 'nothing'}")
    choices = [f"one more round: `check {c.id} --prepare-review --one-more \"<their words>\"`",
               "settle what is open without an edit, and put the last edit back: `ledger --kind contested|escalated|condition --ref <report>#G<n>`"]
    if c.phase != "ideate":
        choices.append(f"the approach doesn't hold: `phase {c.id} propose --back \"<their words>\"`, or ideate; the rounds count anew after the work there")
    choices.append(f"drop the change: `ask {c.id} drop --reason \"<their reason>\"`")
    print("\n".join(f"  {n}. {x}" for n, x in enumerate(choices, 1)))


def _not_settled(c: Change) -> list[str]:
    return [row.strip("| ").replace(" | **open**", "").replace(" | ", ": ") for row in open_findings(c)]


def _instruct(c: Change, v: Version, needed: list[str], extra: list[str]) -> list[str]:
    """Write and name the instruction files. Returns the reviewers whose report is still missing or unfinished."""
    waiting, first = [], ""
    for name, who, report in (*((instructions_name(v.round, x), x, report_name(v.round, x)) for x in needed),
                              *((f"ideate-r{v.round}-{x}", f"lens-{x}", f"ideate-r{v.round}-{x}.md") for x in extra)):
        path = write_instructions(c, name, for_design(c, who, v, f"reviews/{report}"))
        f = c.p(f"reviews/{report}")
        there = f.is_file() and complete(read(f))
        wrong = send_back(c, v, who) if there and who in needed else []
        waiting += [] if there and (who in extra or who.startswith("lens-") or finished(c, v, who)) else [who]
        first = first or ("" if there else path)
        print(f"  reviewer {who} -> reviews/{report}" + (" (goes back to its reviewer)" if wrong else " (its report is there)" if there else ""))
        for j in wrong:
            print(f"    {j.finding.id} {j.problem}")
        if wrong:
            print(f"    the same reviewer corrects {'this' if len(wrong) == 1 else 'these'} in its report, once. Don't correct it yourself. What still says too little then comes to the user, who decides on it")
    if first:
        print(f"each gets exactly this prompt, with the name of its own file in {FOLDER}/:\n  {prompt(c, first)}")
    return waiting


def _outcome(c: Change, v: Version, waiting: list[str]) -> None:
    """What the reports of an unchanged design leave to do: the findings, what isn't settled, and whether another round is due."""
    texts = list(reports_of(c, v.round).values())
    if not texts:
        return
    count = {x: sum(len(findings(t, x.lower())) for t in texts) for x in ("Blocker", "Major", "Nit")}
    print(f"findings of round {v.round}: " + ", ".join(f"{n} {x}" for x, n in count.items()))
    still = _not_settled(c)
    weak = [x for x in weaker_items(c, versions(c)) if x not in dropped_by_user(c)]
    for row in still:
        print(f"  not settled: {row}" + ("; the user decides: fix it now, carry it into the plan, or leave it (`guide converging`)" if "(found late)" in row else ""))
    for lens, text in reports_of(c, v.round).items():
        for x in read_findings(text)[1]:
            print(f"  can't be read in {report_name(v.round, lens)}: {x[:80]}")
    for x in void_findings(c):
        print(f"  still unclear after its correction, the user decides: {x}")
    unanswered = Report()
    check_answered(c, of_this_count(c, versions(c)), unanswered)
    for x in unanswered.errors:
        print(f"  {x.split(': ', 1)[-1]}")
    for x in weak:
        print(f"  marked weaker: {x}; restore it, or the user accepts it by name at the approval: --accept \"weaker:{x}\" \"<reason>\"")
    if waiting:
        print(f"still to come: {', '.join(waiting)}")
    elif still:
        print("another round is due once one of these is fixed; what the user settles without an edit goes into the ledger")
    else:
        print("no other round is due" + (", unless a weaker item is restored" if weak else "") + "; any edit of the design needs one")
        if count["Nit"]:
            print("a Nit starts no round: correct it with the next edit that is needed anyway, or all of them in one edit of the wording (--wording-only), or leave it")
        if lines := fix_lines(c):
            print("show the user these corrections together, before the approval:")
            print("\n".join(f"  {x}" for x in lines))

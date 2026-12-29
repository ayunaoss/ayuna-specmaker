"""The go-ahead on lite: agreed in chat, so that one signature after the sprint is enough (design 5)."""

from __future__ import annotations

from ..approvals.statement import not_committed, point_of, start_of
from ..approvals.verify import check_approvals
from ..checks.accreditation import write_accreditation
from ..checks.backlog import check_backlog
from ..checks.lite import check_lite
from ..checks.reviews import dropped_weaker
from ..evidence.code import design_edits, fingerprint, kept, uncommitted
from ..git.compare import first_start
from ..git.states import Repo
from ..model.design_files import BUILDS
from ..model.ledger import agreement, agreement_text
from ..model.versions import versions
from ..model.workspace import Change, append_ledger
from ..needs import check_needs
from ..requests import reopen_sprints
from ..spikes import results_needed
from ..util import Report, now
from .common import one_at_a_time, read_accepts
from .design import check_design, code_before_design, design_part, design_start, put_in_force


def agree(c: Change, words: str, accept: list[list[str]] | None, repo: Repo) -> tuple[Report, list[str]]:
    """Checks everything, locks the design and writes the AGREED entry. Returns (report, lines to print)."""
    given = read_accepts(accept, "agreed")
    weaker = {x["name"]: x["reason"] for x in given if x["type"] == "weaker"}
    early_ok = next((x["reason"] for x in given if x["type"] == "early-code"), "")
    rep = Report()
    if c.track != "lite" or c.kind not in BUILDS:
        rep.err("--agreed", f"is for lite code changes: this one needs `ask {c.id} design` and a signature")
        return rep, []
    if waiting := not_committed(c):
        rep.err("approvals", f"commit the last decision first ({', '.join(waiting)})")
    rep.extend(check_approvals(c))
    if not words:
        rep.err("--agreed", "needs the user's own words")
    if c.state["approval"]:
        rep.err("--agreed", "the design is agreed already")
    rep.extend(one_at_a_time(c, repo))
    rep.extend(check_lite(c))
    rep.extend(check_design(c, weaker, False))
    rep.extend(check_backlog(c)[0])
    rep.extend(check_needs(c, repo))
    early = kept(repo, code_before_design(c, repo))
    if c.kind == "spike":
        if found := sorted({*early, *uncommitted(repo), *design_edits(c, repo, design_start(c, repo))}):
            rep.err("code", f"a spike changes no product code and no page of the design: revert {', '.join(found[:20])}, or commit them after the spike")
        early = {}
    if early and not early_ok:
        rep.err("early code", early_message(list(early), f"phase {c.id} sprint --agreed \"...\""))
    if early_ok and not early:
        rep.err("--accept", "early-code:all: there is none")
    if not rep.ok:
        return rep, []
    write_accreditation(c)
    weaker |= {x: why for x, why in dropped_weaker(c).items() if x not in weaker}
    part = design_part(c, early, ["design", "plan", "appetite"])
    point = c.state["point"] or point_of(first_start(repo))
    c.state["point"], c.state["first_commit"] = point, c.state["first_commit"] or point["commit"]
    signed_before = any(s["status"] == "signed-off" for s in c.state["sprints"].values())
    put_in_force(c, part, "agreed", "", now(), "")
    covers = " ".join(agreement(c))
    extra = ""
    if early:
        extra = f" [early code {fingerprint(start_of({'commit': '', 'on_main': False, 'ahead': early}).ahead)}: {early_ok}]"
    last = versions(c)[-1]
    lid = append_ledger(c, "agreed", f"{agreement_text(last.fingerprint, last.round, weaker)} {words}{extra} {covers}")
    c.state["approval"]["source"] = lid
    out = [f"agreed in chat, not signed ({lid}): the signature after the sprint confirms it"]
    out += [f"result of the spike {r.spike}: {r.said}" for r in results_needed(c)]
    if signed_before:
        out += reopen_sprints(c, part["requirements"], True)
    return rep, out


def early_message(files: list[str], command: str) -> str:
    return ("this code was changed, and no signature covers it:\n    " + "\n    ".join(files[:20])
            + ("\n    ..." if len(files) > 20 else "")
            + f"\n  Revert it, or the user accepts it: `{command} --accept early-code:all \"<their words>\"`")



"""Before retro and archive: is all code signed that this change leaves behind? (design 8.1)"""

from __future__ import annotations

from ..approvals.statement import content, signed_code, start_of
from ..asks.common import read_accepts
from ..evidence.code import kept, not_others, open_repo, signed_by_others, uncommitted
from ..git.compare import altered_on_main, early_code
from ..git.states import NoComparison, Repo
from ..model.ledger import accepted_as
from ..model.state import CODE
from ..model.workspace import Change, append_ledger
from ..util import Report


def unsigned_files(c: Change, repo: Repo) -> list[str]:
    """Code that is there although no signature covers it, and that the user hasn't accepted."""
    point, mine, head = start_of(c.state["point"])._replace(sprint_on_main=None), signed_code(c), repo.files("HEAD")
    known = {**(c.state["approval"] or {}).get("early", {}), **c.state["accepted_code"]}
    found = set(not_others(c, repo, point, early_code(repo, point, mine), head))
    found |= set(altered_on_main(repo, [*mine, *signed_by_others(c)], {s.statement for s in mine}))
    return sorted(f for f in found if not (f in known and content(known[f]) == head.get(f)))


def check_unsigned(c: Change, accept: list[list[str]] | None, command: str) -> tuple[Report, dict]:
    """(report, unsigned files that the user accepts now). They are only accepted when the work moved between a branch
    and main, because Git can't tell then whose they are. Otherwise the sprint runs again."""
    rep, given = Report(), read_accepts(accept, "early")
    if not c.state["point"]:
        return rep, {}
    try:
        repo = open_repo(c.ws)
        if dirty := uncommitted(repo):
            rep.err("code", f"isn't committed: {', '.join(dirty[:10])}")
        left, head = unsigned_files(c, repo), repo.files("HEAD")
        moved = repo.on_main() != start_of(c.state["point"]).on_main
        if not left:
            if given:
                rep.err("--accept", "early-code:all: there is none")
        elif not moved:
            latest = max((int(n) for n, s in c.state["sprints"].items() if s["status"] == "signed-off"), default=1)
            rep.err("code", f"nobody signed the content of {', '.join(left[:20])}: put it back, or run the last sprint again "
                    f"(`sprint-start {c.id} {latest}`)" if c.kind in CODE else
                    f"a {c.kind} change builds nothing, but {', '.join(left[:20])} changed: put it back")
        elif not given:
            rep.err("code", "the work moved between a branch and main, so Git can't tell whose changes these are:\n    "
                    + "\n    ".join(left[:40]) + f"\n  Revert what is this change's, or the user accepts the rest: `{command} "
                    "--accept early-code:all \"<their words>\"`")
        else:
            return rep, {"files": kept(repo, {f: head.get(f) for f in left}), "reason": given[0]["reason"]}
    except NoComparison as e:
        rep.err("code", f"Git can't tell what changed: {e}")
    return rep, {}


def note_accepted(c: Change, accepted: dict) -> None:
    if accepted:
        c.state["accepted_code"].update(accepted["files"])
        append_ledger(c, "accepted", f"code that nobody signed: {accepted['reason']} ["
                      + ", ".join(accepted_as(f, x) for f, x in accepted["files"].items()) + "]", c.phase)

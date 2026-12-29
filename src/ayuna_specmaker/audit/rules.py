"""One change on its own: do its decisions hold, and does what is there follow from them? (design 6.3)"""

from __future__ import annotations

import re

from ..approvals.statement import approved, last_statement
from ..approvals.verify import check_approvals
from ..model.backlog import parse_backlog
from ..model.design_files import BUILDS
from ..model.header import build_head
from ..model.ledger import agreed_entries
from ..model.record import record_path, split_record
from ..model.workspace import Change
from ..needs import unapproved
from ..util import Report, read
from .project import Project

START_RE = re.compile(r"\[start ([0-9a-f]{40,64}) on (?:main|a branch)\]")


def check_change(p: Project, c: Change, require_hardware: bool) -> Report:
    rep = check_approvals(c, require_hardware=require_hardware)
    if (c.phase == "archived") != p.archived(c):
        rep.err("change.json", f"says phase '{c.phase}', but the change is in {c.dir.parent.name}/: only `archive` moves it")
    if c.state["approval"] or c.phase in ("sprint", "retro") or (c.phase == "archived" and not c.state["dropped"]):
        rep.extend(unapproved(c))
    if c.phase == "archived" and not c.state["dropped"]:
        _check_finished(c, rep)
    _check_header(c, rep)
    _check_point(p, c, rep)
    return rep


def _check_finished(c: Change, rep: Report) -> None:
    """The archive folder is no proof that the work was signed."""
    if (c.state["approval"] or {}).get("status") == "agreed":
        rep.err("approvals", "the change is archived, but nobody signed what was agreed in chat")
    f = c.p("backlog.md")
    if c.kind not in BUILDS:
        return
    plan = parse_backlog(read(f))[0].plan if f.is_file() else {}
    if not plan:
        rep.err("backlog.md", "no readable sprint plan, so there is nothing to show every sprint was signed")
    for n in sorted(plan):
        if (status := c.state["sprints"].get(str(n), {}).get("status", "not started")) != "signed-off":
            rep.err("approvals", f"the change is archived, but sprint {n} is not signed (it is {status})")


def _check_header(c: Change, rep: Report) -> None:
    f = record_path(c.ws, c.id)
    if not f.is_file():
        rep.err("record", f"{f.relative_to(c.ws.project)} is missing: restore it from Git")
        return
    if split_record(read(f))[0] != build_head(c):
        rep.err("record", f"the header of {f.relative_to(c.ws.project)} doesn't say what the statements say; only the script writes it: "
                "restore it from Git")
    if (s := last_statement(c)) and (c.state["epic"], c.feature) != (s.epic, s.feature):
        rep.err("change.json", "its epic or feature differs from the last statement; it was edited by hand")


def _check_point(p: Project, c: Change, rep: Report) -> None:
    """The starting point is a commit of main. Another one would hide code that was there before (design 8.1)."""
    point = c.state["point"]
    if not point:
        return
    commit, short = point["commit"], point["commit"][:12]
    if not p.repo.has(commit):
        (rep.warn if p.archived(c) else rep.err)("starting point", f"commit {short} is not in this clone, so it can't be checked")
        return
    if not any(p.repo.is_ancestor(commit, main) for main in p.mains):
        rep.err("starting point", f"commit {short} is not on main, so code from before it would go unseen")
    for lid, text in agreed_entries(c).items():
        _check_entry(p, c, lid, text, rep)


def _check_entry(p: Project, c: Change, lid: str, text: str, rep: Report) -> None:
    """A change that was agreed in chat starts before the commit that brought the entry to main. A later start would hide
    what was committed in between. The script writes its part last, after the user's own words."""
    found = START_RE.findall(text)
    settled = max((s.ledger.size for _, s in approved(c) if s.action == "baseline" and s.ledger), default=0)
    if not found or f"**{lid}**" in c.p("ledger.md").read_bytes()[:settled].decode("utf-8", "replace"):
        return                      # a signed new starting point took the place of the one that was gone
    first = found[-1]
    came = p.repo.run("log", "--first-parent", "--diff-merges=first-parent", "--reverse", "--format=%H", "--no-patch",
                      f"-G^- \\*\\*{lid}\\*\\* `AGREED`", p.main, "--", *(f":(literal){p.ws.folder}/{x}/ledger.md" for x in (f"changes/{c.id}", f"archive/{c.dir.name}"))).split()
    if came and (first == came[0] or not p.repo.is_ancestor(first, came[0])):
        rep.err("starting point", f"{lid} says that the work began at commit {first[:12]}, but the entry itself came to main before or with it, "
                "so code from before would go unseen")

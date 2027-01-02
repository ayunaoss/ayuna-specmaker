"""What is on main: did each merge keep what was signed, and what has changed since? (design 10)"""

from __future__ import annotations

import re
from typing import NamedTuple

from ..approvals.statement import approved, read_statement, signed_code
from ..git.compare import Signed, altered_on_main, differ, in_order, is_code, latest
from ..git.history import blobs, some_files
from ..git.states import Content
from ..linked.copy import FILE
from ..model.blocks import INDEX
from ..model.layout10 import README, read_old
from ..model.master import is_master_page
from ..model.oldrecords import load_old
from ..model.workspace import Change
from ..util import Report
from .project import Project, named
from .pull_request import early_signed


class OnMain(NamedTuple):
    """Main as it is today. None of this fails an audit."""

    since: str = ""                     # the commit that brought specmaker 1.0 there
    changed: tuple[str, ...] = ()       # code changed since it was signed
    never: tuple[str, ...] = ()         # code that nobody signed, changed since then
    older: int = 0                      # files from before that nobody changed
    behind: bool = False                # this checkout lacks commits of main, and with them signatures


# what came from another repository into the copy of a design is no statement of this project, and goes when the copy doesn't need it
STATEMENT_RE = re.compile(r"(?<!/design)/(?:changes/|archive/\d{4}-\d\d-\d\d-|completions/[^/]+/)([^/]+)/approvals/\d{3}-[a-z]+\.json$")


def _former(p: Project, now: set[str]) -> str:
    """The commit that removed a former workspace as a whole, or "". One that came back, with statements from before,
    was never replaced by a new one."""
    folder = f":(literal){p.ws.folder}"
    for commit in p.repo.run("log", "--first-parent", "--diff-merges=first-parent", "--diff-filter=D", "--no-renames", "--format=%H", "--no-patch",
                             p.main, "--", f"{folder}/project.md").split():
        whole = not p.repo.run("ls-tree", "-r", "--name-only", commit, "--", p.ws.folder).strip()
        if whole and not any(p.repo.is_ancestor(x, commit) for x in {p.there[blob].commit for blob in now if blob in p.there}):
            return commit
    return ""


def check_lost(p: Project, rep: Report, only: str | None = None) -> int:
    """A statement that main once had is still there. Those of a former workspace are gone with it (design 3.6): the list
    of old records names them, or, when the whole design was thrown away too, the report does.
    Returns how many are listed as gone or replaced."""
    paths = p.repo.files(p.main)
    now, old = {x.id for f, x in paths.items() if STATEMENT_RE.search(f)}, load_old(p.ws)
    gone = {blob: (a.path, m[1]) for blob, a in p.there.items() if blob not in now and (m := STATEMENT_RE.search(a.path))
            and m[1] not in old and only in (None, m[1])}
    data = blobs(p.repo, gone) if gone else {}
    ended = _former(p, now) if gone else ""
    former, replaced = [], 0
    for blob, (path, cid) in sorted(gone.items(), key=lambda x: x[1]):
        if not read_statement(data[blob])[0]:       # 0.x had files with such names too
            continue
        if ended and p.repo.is_ancestor(p.there[blob].commit, ended):
            former.append(path)
        elif path in paths or any(m and m[1] == cid and f.endswith("/" + path.rsplit("/", 1)[-1])
                                  for f in paths if (m := STATEMENT_RE.search(f))):
            replaced += 1
            rep.warn(path, f"main had another one with this number, and it was replaced (it came with commit {p.there[blob].commit[:12]}). That is "
                     "fine only if a branch took back its own decision before a rebase or fast-forward merge; Git can't tell, so look at it")
        else:
            rep.err(path, "was on main, and it was changed or lost since; a statement never changes: restore it from Git")
    if former:
        rep.warn("workspace", f"commit {ended[:12]} on main removed a former workspace, with {len(former)} statement(s) that no list of old "
                 f"records names: {named(former, 5)}")
    return len(former) + replaced


def check_merged(p: Project, rep: Report, only: Change | None = None) -> OnMain:
    """`only`: just the merges that brought the statements of this change."""
    head = p.repo.files("HEAD")
    signed = [s for c in p.changes for s in [*early_signed(c), *signed_code(c)] if (x := head.get(s.statement)) and x.id in p.there]
    # what main got later counts, whatever the clocks said
    signed = sorted(in_order(signed), key=lambda s: p.there[head[s.statement].id].rank)
    ours = {f"{only.dir.relative_to(p.ws.project).as_posix()}/{name}" for name, _ in approved(only)} if only else None
    today, last = p.repo.files(p.main), latest(signed)
    accepted = {(f, x["id"] if x else "") for c in p.changes for f, x in c.state["accepted_code"].items()}
    for f in altered_on_main(p.repo, _by_statement(signed), ours):
        now = today.get(f)
        if (f in last and last[f] == now) or (f not in last and not now):
            continue                    # signed since, or gone
        if (f, now.id if now else "") in accepted:
            rep.warn(f, "came to main without a signature; a person accepted that")
        else:
            rep.err(f, "was changed when it was merged, or merged beside a statement that doesn't cover it: what is on main is not signed")
    return _today(p, last) if not only else OnMain()


def _by_statement(signed: list[Signed]) -> list[Signed]:
    """One entry for each statement; what a sprint signed goes before what it only accepted."""
    out: dict[str, Signed] = {}
    for s in signed:
        out[s.statement] = s._replace(code={**out[s.statement].code, **s.code}) if s.statement in out else s
    return list(out.values())


def _today(p: Project, last: dict[str, Content | None]) -> OnMain:
    today = p.repo.files(p.main)
    if not p.repo.is_ancestor(p.main, "HEAD"):
        return OnMain(behind=True)
    since = adopted(p)
    if not since:
        return OnMain()
    moved = set(differ(p.repo, today, p.repo.files(since)))
    code = {f for f in today if is_code(p.repo, f)}
    return OnMain(since, tuple(sorted(f for f, x in last.items() if today.get(f) != x)),
                  tuple(sorted(moved - last.keys())), len(code - moved - last.keys()))


def adopted(p: Project) -> str:
    """The first commit on main with a 1.0 workspace."""
    names = [f"{p.ws.folder}/project.md", f"docs/design/{INDEX}", f"docs/design/{README}"]
    if p.ws.linked:
        return next(iter(p.repo.run("log", "--first-parent", "--diff-merges=first-parent", "--reverse", "--format=%H", "--no-patch", p.main, "--",
                                    f":(literal){p.ws.folder}/design/{FILE}").split()), "")
    for commit in p.repo.run("log", "--first-parent", "--diff-merges=first-parent", "--reverse", "--format=%H", "--no-patch",
                             p.main, "--", *(f":(literal){x}" for x in names)).split():
        there = some_files(p.repo, commit, names)
        for x in names[1:] if names[0] in there else ():
            text = blobs(p.repo, [there[x].id])[there[x].id].decode("utf-8", "replace") if x in there else ""
            if is_master_page(text) if x == names[1] else text and read_old(README, text)[0].blocks and not read_old(README, text)[1]:
                return commit
    return ""


def on_main_lines(m: OnMain) -> list[str]:
    if m.behind:
        return ["this checkout lacks commits of main, so main can't be compared: run the audit on main"]
    if not m.since:
        return ["main has no 1.0 workspace yet, so nothing there can be compared"]
    return [f"code changed since it was signed: {len(m.changed)}" + (f" - {named(m.changed)}" if m.changed else ""),
            f"code never signed that changed since 1.0 was adopted ({m.since[:12]}): {len(m.never)}" + (f" - {named(m.never)}" if m.never else ""),
            f"older code, not covered: {m.older} files"]

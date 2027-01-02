"""What an audit looks at: every change of a checkout, and what main says about it."""

from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple

from ..approvals.mode import mode_in
from ..approvals.statement import Link
from ..git.history import Arrival, arrivals, blobs, some_files
from ..git.states import NoComparison, Repo
from ..model.completions import FILE, completion_folders, read_completion
from ..model.oldrecords import OLD_FILE, old_problem
from ..model.workspace import MASTER_PAGE_RE, Change, Workspace, git_z, read_state
from ..util import STATE_FILE, Report


class Project(NamedTuple):
    ws: Workspace
    repo: Repo
    changes: list[Change]           # active ones first, then the archive, the oldest first
    main: str                       # what counts as main: for a pull request, the branch it goes to
    mains: tuple[str, ...]          # all that a starting point may be a commit of; local main can be ahead of origin's
    there: dict[str, Arrival]       # blob ID -> when it got to main

    def path(self, link: Link) -> str:
        return link.file.relative_to(self.ws.project).as_posix()

    def arrival(self, link: Link) -> Arrival | None:
        """When main got this statement, or None."""
        x = self.repo.files("HEAD").get(self.path(link))
        return self.there.get(x.id) if x else None

    def archived(self, c: Change) -> bool:
        return c.dir.parent == self.ws.archive


def change_folder(ws: Workspace, path: str) -> str | None:
    """'changes/add-export' or 'archive/2026-01-02-add-export' for a file inside a change's folder."""
    parts = path.removeprefix(ws.folder + "/").split("/")
    return "/".join(parts[:2]) if path.startswith(ws.folder + "/") and parts[0] in ("changes", "archive") and len(parts) > 2 else None


def load_changes(ws: Workspace, repo: Repo, rep: Report) -> list[Change]:
    """Every change that can be read. One that can't is an error, and nothing is taken from it."""
    out: list[Change] = []
    folders = [d for top in (ws.changes, ws.archive) if top.is_dir() for d in sorted(top.iterdir()) if (d / STATE_FILE).is_file()]
    for d in folders:
        problem = read_state(d)[1]
        if problem:
            rep.err("change.json", problem)
        else:
            out.append(Change(ws, d))
    known = {d.relative_to(ws.root).as_posix() for d in folders}
    for name in sorted({x for f in repo.files("HEAD") if (x := change_folder(ws, f))} - known):
        if not (ws.root / name).is_dir():
            continue                    # moved or deleted, and not committed yet
        rep.err(name, f"has files but no {STATE_FILE}, so nothing in it can be checked: restore it from Git")
    ids: dict[str, str] = {}
    for c in out:
        where = c.dir.relative_to(ws.root).as_posix()
        if c.id in ids:
            rep.err(where, f"has the same ID as {ids[c.id]}; an ID is used once")
        ids.setdefault(c.id, where)
    return out


def open_project(ws: Workspace, repo: Repo, rep: Report, base: str = "") -> Project:
    changes = load_changes(ws, repo, rep)
    main = ""
    try:
        main = "HEAD" if repo.on_main() else repo.main()
    except NoComparison:
        if not base:            # a CI checkout may not know the default branch
            raise
    local = "refs/heads/" + main.removeprefix("refs/remotes/origin/").removeprefix("refs/heads/")
    mains = tuple(x for x in (base, main, local) if x and repo.ask("rev-parse", "--verify", "--quiet", f"{x}^{{commit}}"))
    return Project(ws, repo, changes, base or main, mains, arrivals(repo, base or main))


def check_text(ws: Workspace, rep: Report) -> None:
    """What the audit reads is text, and the list of old records is a list. Otherwise nothing can be checked."""
    for file in sorted(x for top in (ws.root, ws.design) if top.is_dir() for x in top.rglob("*")):
        f = file.relative_to(ws.project).as_posix()
        if (MASTER_PAGE_RE.fullmatch(f) or (f.startswith(ws.folder + "/") and f.endswith((".md", ".json")))) and file.is_file():
            try:
                file.read_bytes().decode("utf-8")
            except UnicodeDecodeError:
                rep.err(f, "is not UTF-8 text: restore it from Git")
    for d in completion_folders(ws):
        if problem := read_completion(d)[1]:
            rep.err(f"{d.relative_to(ws.project).as_posix()}/{FILE}", f"can't be read ({problem}): restore it from Git")
    if rep.ok and (problem := old_problem(ws)):
        rep.err(OLD_FILE, problem)


def check_files(ws: Workspace, repo: Repo, rep: Report, strict: bool) -> None:
    """What the audit reads must be what is committed, and no link to somewhere else."""
    folder = ws.folder
    for f, x in sorted(repo.files("HEAD").items()):
        if x.mode == "120000" and (f == folder or f.startswith(folder + "/") or not ws.linked and (f in ("docs", "docs/design") or f.startswith("docs/design/"))):
            rep.err(f, "is a link, so what is checked here could stand anywhere else")
    changed = git_z(ws, "status", "--porcelain", "--no-renames", "--untracked-files=all", "-z", "--", folder, *([] if ws.linked else ["docs/design"])) or []
    if changed:
        said = f"not committed: {', '.join(sorted(x[3:] for x in changed)[:5])}{' ...' if len(changed) > 5 else ''}"
        (rep.err if strict else rep.warn)("workspace", said + ("; the pull request check looks at commits, so commit them first" if strict else ""))


# everything that specmaker or a person who works with it puts there; a program isn't among them, because no signature covers this folder
KINDS = (".md", ".json", ".sig", ".txt", ".csv", ".xml", ".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif", ".pdf", ".gitignore", ".gitkeep", ".gitattributes")


def check_kinds(ws: Workspace, repo: Repo, rep: Report) -> None:
    top = ws.folder + "/"
    odd = [f for f in repo.files("HEAD") if f.startswith(top) and not f.lower().endswith(KINDS) and not ({"contracts", "experiment"} & set(f.split("/")[:-1]))]
    if odd:
        rep.err(top, f"holds {named(sorted(odd))}: no signature covers this folder, so code and scripts don't belong here. Move them to the code of the project")


def mode_at(p: Project, commit: str) -> str:
    """How the project recorded decisions at a commit."""
    name = f"{p.ws.folder}/project.md"
    found = some_files(p.repo, commit, [name])
    return mode_in(blobs(p.repo, [found[name].id])[found[name].id].decode("utf-8", "replace")) if name in found else "signed"


def named(files: Iterable[str], most: int = 20) -> str:
    files = list(files)
    return ", ".join(files[:most]) + (f" and {len(files) - most} more" if len(files) > most else "")

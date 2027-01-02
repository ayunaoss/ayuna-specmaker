"""The workspace and the design of another checkout, as a commit has them. They are laid out in a temporary repository that borrows the
checkout's objects, so nothing there is touched, and whatever branch or edits it has now don't count."""

from __future__ import annotations

import os
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

from ..model.workspace import Workspace
from ..util import DEFAULT_ROOT
from .states import NoComparison, Repo

QUIET = ("-c", "core.hooksPath=/dev/null", "-c", "core.autocrlf=false", "-c", "advice.detachedHead=false")


class Snapshot(NamedTuple):
    ws: Workspace
    repo: Repo
    commit: str
    date: str                   # of the commit, YYYY-MM-DD
    main: str                   # the name of the branch in the checkout


def workspace_in(checkout: Path) -> Workspace:
    """The workspace of a checkout, which is named by the folder of the project or by the workspace itself."""
    for root in (checkout / DEFAULT_ROOT, checkout):
        if (root / "project.md").is_file():
            return Workspace(root.resolve())
    raise NoComparison(f"{checkout} has no {DEFAULT_ROOT}/project.md, so it is no checkout of a project that uses specmaker")


@contextmanager
def snapshot(checkout: Path, rev: str = "") -> Iterator[Snapshot]:
    """Its main branch as it was fetched last, or the commit `rev`."""
    there = workspace_in(checkout)
    repo = Repo(there)
    main = repo.main()
    sha = repo.commit(rev or main)
    top, inside = repo.run("rev-parse", "--show-toplevel").rstrip("\n"), repo.run("rev-parse", "--show-prefix").rstrip("\n")
    objects = (there.project / repo.run("rev-parse", "--git-path", "objects").rstrip("\n")).resolve()
    branch = main.removeprefix("refs/remotes/origin/").removeprefix("refs/heads/")
    wanted = [there.folder, "docs/design"]
    if links := [f for f, x in repo.files(sha).items() if x.mode == "120000" and (f in ("docs", *wanted) or f.startswith(tuple(f"{w}/" for w in wanted)))]:
        raise NoComparison(f"{checkout}: {links[0]} is a link, so what is read there could stand anywhere else")
    with tempfile.TemporaryDirectory(prefix="specmaker-") as d:
        new = Path(d) / Path(top).name
        _git(Path(d), repo, "init", "--quiet", "--template=", f"--object-format={repo.ask('rev-parse', '--show-object-format') or 'sha1'}", str(new))
        (new / ".git/objects/info").mkdir(parents=True, exist_ok=True)
        (new / ".git/objects/info/alternates").write_text(f"{objects}\n", encoding="utf-8")
        _git(new, repo, "update-ref", f"refs/heads/{branch}", sha)
        _git(new, repo, "symbolic-ref", "HEAD", f"refs/heads/{branch}")
        _git(new, repo, "read-tree", "HEAD")
        here = [f":(literal){inside}{w}" for w in wanted if any(f.startswith(f"{w}/") for f in repo.files(sha))]
        if not here:
            raise NoComparison(f"{checkout}: {branch} has no workspace yet")
        _git(new, repo, "checkout-index", "--quiet", "--force", "-z", "--stdin", given=_git(new, repo, "ls-files", "-z", "--", *here))
        ws = Workspace(new / inside / there.folder)
        if not (ws.root / "project.md").is_file():
            raise NoComparison(f"{checkout}: {branch} has no workspace yet")
        yield Snapshot(ws, Repo(ws), sha, repo.run("log", "-1", "--format=%cs", sha).strip(), branch)


def _git(cwd: Path, repo: Repo, *args: str, given: str = "") -> str:
    try:
        r = subprocess.run(["git", *QUIET, *args], cwd=cwd, capture_output=True, input=given.encode("utf-8", "surrogateescape"), timeout=300, check=False,
                           env={**repo.env, "GIT_CONFIG_NOSYSTEM": "1", "HOME": os.devnull, "XDG_CONFIG_HOME": os.devnull})
    except (OSError, subprocess.SubprocessError) as e:
        raise NoComparison(f"git did not run: {e}") from e
    if r.returncode:
        raise NoComparison(f"`git {args[0]}` failed: {' '.join(r.stderr.decode('utf-8', 'replace').split())[:400]}")
    return r.stdout.decode("utf-8", "surrogateescape")

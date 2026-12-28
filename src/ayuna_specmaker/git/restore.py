"""Putting files back to earlier content, with a backup first and an undo (design 8.4)."""

from __future__ import annotations

import contextlib
import tempfile
from pathlib import Path

from .compare import Code
from .states import Content, Files, NoComparison, Repo

LITERAL = {"GIT_LITERAL_PATHSPECS": "1"}


def back_up(repo: Repo, name: str) -> str:
    """A new branch with everything as it is on disk now, also what isn't committed. The checkout stays as it is."""
    if repo.ask("rev-parse", "--verify", "--quiet", f"refs/heads/{name}"):
        raise NoComparison(f"the backup branch {name} exists already: try again in a second")
    with tempfile.TemporaryDirectory(prefix="specmaker-") as d:
        env = {"GIT_INDEX_FILE": str(Path(d) / "index")}
        repo.run("read-tree", "HEAD", env=env)
        repo.run("add", "--all", "--", ".", env=env)
        tree = repo.run("write-tree", env=env).strip()
    commit = repo.run("commit-tree", tree, "-p", "HEAD", "-m", f"specmaker: backup {name}").strip()
    repo.run("branch", "--", name, commit)
    return name


def write_files(repo: Repo, want: Code) -> None:
    """Make these files on disk hold this content; None: deleted. Git writes them, so line endings, large-file
    filters, links and the executable bit come out as in a checkout."""
    top = repo.ws.project
    if odd := [f for f, x in want.items() if x and x.mode == "160000"]:
        raise NoComparison(f"{', '.join(odd)} is a submodule: check out its earlier commit yourself first")
    if lost := [f for f, x in want.items() if x and repo.ask("cat-file", "-e", x.id) is None]:
        raise NoComparison(f"the old content of {', '.join(lost)} is gone from this clone: fetch the full history")
    for f in want:
        p = top / f
        if p.is_symlink() or p.is_file():
            p.unlink()
        for folder in p.parents:                # a file may come back where a folder is now
            if folder == top or not folder.is_dir() or any(folder.iterdir()):
                break
            folder.rmdir()
    for f in want:
        with contextlib.suppress(OSError):
            if want[f] and (top / f).is_dir():
                (top / f).rmdir()
    prefix = repo.run("rev-parse", "--show-prefix").rstrip("\n")
    lines = "".join(f"{x.mode} {x.id}\t{prefix}{f}\0" for f, x in want.items() if x)
    if lines:
        with tempfile.TemporaryDirectory(prefix="specmaker-") as d:
            env = {"GIT_INDEX_FILE": str(Path(d) / "index")}
            repo.run("update-index", "-z", "--index-info", env=env, given=lines)
            repo.run("checkout-index", "--all", "--force", env=env)
    now = repo.files_on_disk()
    if wrong := [f for f, x in want.items() if now.get(f) != x]:
        raise NoComparison(f"{', '.join(wrong)} could not be put back exactly")


def commit_files(repo: Repo, files: list[str], message: str) -> None:
    """A commit of exactly these paths, whatever else is staged."""
    head = repo.files("HEAD")
    there = [f for f in files if f in head or (repo.ws.project / f).exists() or (repo.ws.project / f).is_symlink()]
    if there:
        repo.run("add", "--all", "--", *there, env=LITERAL)
        repo.run("commit", "--quiet", "--only", "-m", message, "--", *there, env=LITERAL)


def content_at(files: Files, names: list[str]) -> dict[str, Content | None]:
    return {f: files.get(f) for f in names}

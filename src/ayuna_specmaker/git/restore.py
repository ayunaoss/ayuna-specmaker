"""Putting files back to earlier content, with a backup first and an undo (design 8.4)."""

from __future__ import annotations

import contextlib
import os
import tempfile
from collections.abc import Collection
from pathlib import Path

from .compare import Code
from .states import Content, Files, NoComparison, Repo, behind, is_file_at

LITERAL = {"GIT_LITERAL_PATHSPECS": "1"}


def back_up(repo: Repo, name: str, files: Collection[str] = ()) -> str:
    """A new branch with everything as it is on disk now, also what isn't committed, and these `files` even if Git
    ignores them. The checkout stays as it is."""
    if repo.ask("rev-parse", "--verify", "--quiet", f"refs/heads/{name}"):
        raise NoComparison(f"the backup branch {name} exists already: try again in a second")
    with tempfile.TemporaryDirectory(prefix="specmaker-") as d:
        env = {"GIT_INDEX_FILE": str(Path(d) / "index")}
        repo.stage_all(env, files)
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
    if others := _in_the_way(top, want):
        raise NoComparison(f"{', '.join(others)} would be lost, and isn't in the backup: move it away first")
    for f in sorted(want):                      # a link goes before what seems to be below it
        p = top / f
        if is_file_at(top, f):
            p.unlink()
        for folder in p.parents:                # a file may come back where a folder is now
            if folder == top or not folder.is_dir() or any(folder.iterdir()):
                break
            folder.rmdir()
    for f in want:
        with contextlib.suppress(OSError):
            if want[f] and (top / f).is_dir() and not behind(top, f):
                (top / f).rmdir()
    prefix = repo.run("rev-parse", "--show-prefix").rstrip("\n")
    lines = "".join(f"{x.mode} {x.id}\t{prefix}{f}\0" for f, x in want.items() if x)
    if lines:
        with tempfile.TemporaryDirectory(prefix="specmaker-") as d:
            env = {"GIT_INDEX_FILE": str(Path(d) / "index")}
            repo.run("update-index", "-z", "--index-info", env=env, given=lines)
            repo.run("checkout-index", "--all", "--force", env=env)
    now = repo.files_on_disk(want)
    if wrong := [f for f, x in want.items() if now.get(f) != x]:
        raise NoComparison(f"{', '.join(wrong)} could not be put back exactly. If Git's settings for line endings "
                           "or filters changed since it was committed, commit it once with the new settings, then ask again")


def _in_the_way(top: Path, want: Code) -> list[str]:
    """Files that nobody named, which Git would remove to make room for the ones to write."""
    found = set[str]()
    for f in (f for f, x in want.items() if x):
        if above := behind(top, f):
            found.add(above.relative_to(top).as_posix())
        elif (top / f).is_dir() and not (top / f).is_symlink():
            found |= {(Path(d) / x).relative_to(top).as_posix() for d, folders, files in os.walk(top / f)
                      for x in [*files, *(y for y in folders if (Path(d) / y).is_symlink())]}
    return sorted(found - want.keys())


def go_back(repo: Repo, head: str, was: Code, index: str, wrote: Code, keep: Collection[str] = ()) -> None:
    """Undo a rewind: its commit, and what it `wrote`, in Git's `index` (a tree of it) and on disk, except the files to
    `keep`. Of those, what someone staged since stays staged."""
    repo.run("reset", "--quiet", "--soft", head)
    staged = repo.staged()
    unstage(repo, index, [f for f in was if f not in keep or staged.get(f) == wrote.get(f)])
    now = repo.files_on_disk(was)
    write_files(repo, {f: x for f, x in was.items() if f not in keep and now.get(f) != x})


def unstage(repo: Repo, tree: str, files: Collection[str]) -> None:
    """Git's index holds these files as they are in `tree`."""
    if files:
        repo.run("reset", "--quiet", tree, "--", *files, env=LITERAL)


def commit_files(repo: Repo, files: list[str], message: str) -> None:
    """A commit of exactly these paths, whatever else is staged."""
    head, top = repo.files("HEAD"), repo.ws.project
    there = [f for f in files if not behind(top, f) and ((top / f).is_symlink() or (top / f).exists() or f in head)]
    there = [f for f in there if f not in head or (top / f).is_symlink() or not (top / f).is_dir()]     # its files replace it
    if there:
        unstage(repo, "HEAD", there)                                # `add` refuses a file whose deletion is staged
        named = [f for f in there if is_file_at(top, f)]            # also one that Git ignores
        for how, some in (("--force", named), ("--all", [f for f in there if f not in named])):
            if some:
                repo.run("add", how, "--", *some, env=LITERAL)
        repo.run("commit", "--quiet", "--only", "-m", message, "--", *there, env=LITERAL)


def content_at(files: Files, names: list[str]) -> dict[str, Content | None]:
    return {f: files.get(f) for f in names}

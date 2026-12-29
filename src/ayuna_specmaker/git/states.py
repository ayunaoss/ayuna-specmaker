"""The states a repository can be in, each as path -> content: a commit, main, and the files on disk."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from collections.abc import Collection
from pathlib import Path
from typing import NamedTuple

from ..model.workspace import Workspace, project_setting


class Content(NamedTuple):
    """What Git keeps of a file. A submodule has the ID of its commit."""

    mode: str   # 100644, 100755 (executable), 120000 (link) or 160000 (submodule)
    id: str


Files = dict[str, Content]


class NoComparison(Exception):
    """Git can't tell what changed. The message says why and what to do."""


# settings of the user that would change an answer or leave something behind
SETTINGS = ("core.quotePath=false", "core.fsmonitor=false", "core.safecrlf=false", "core.splitIndex=false",
            "log.showRoot=true", "advice.addEmbeddedRepo=false")


class Repo:
    """One project folder in a Git repository. Paths are relative to that folder, and files outside it don't count."""

    def __init__(self, ws: Workspace) -> None:
        self.ws = ws
        self._trees: dict[str, Files] = {}
        self._env = {**os.environ, "GIT_NO_REPLACE_OBJECTS": "1"}
        # a Git hook sets GIT_DIR and others, which would make this folder count as the top of the repository
        for name in self.run("rev-parse", "--local-env-vars").split():
            if name not in ("GIT_NO_REPLACE_OBJECTS", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT"):
                self._env.pop(name, None)
        if self.run("rev-parse", "--is-inside-work-tree").strip() != "true":
            raise NoComparison("this is not a folder with checked-out files")
        if not self.ask("rev-parse", "--verify", "HEAD^{commit}"):
            raise NoComparison("there is no commit yet")
        if self.ask("rev-parse", "--is-shallow-repository") == "true":
            # even a common commit that is found could be the wrong one
            raise NoComparison("this clone has only part of the history: run `git fetch --unshallow`")

    def run(self, *args: str, env: dict[str, str] | None = None, given: str = "") -> str:
        cmd = ["git", *(part for s in SETTINGS for part in ("-c", s)), *args]
        try:
            r = subprocess.run(cmd, cwd=self.ws.project, capture_output=True, input=given.encode("utf-8", "surrogateescape"),
                               timeout=120, check=False, env={**self._env, **(env or {})})
        except (OSError, subprocess.SubprocessError) as e:
            raise NoComparison(f"git did not run: {e}") from e
        if r.returncode:
            said = " ".join(r.stderr.decode("utf-8", "replace").split())
            raise NoComparison(f"`git {args[0]}` failed: {said[:400] or r.returncode}")
        return r.stdout.decode("utf-8", "surrogateescape")      # as bytes: text mode would change a "\r" in a name

    def ask(self, *args: str) -> str | None:
        """Git's answer, or None when it has none."""
        try:
            return self.run(*args).strip()
        except NoComparison:
            return None

    def commit(self, rev: str) -> str:
        found = self.ask("rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}")
        if not found:
            raise NoComparison(f"commit {rev} is not in this clone")
        return found

    def files(self, rev: str) -> Files:
        """All files of a commit."""
        sha = self.commit(rev)
        if sha not in self._trees:
            self._trees[sha] = _entries(self.run("ls-tree", "-r", "-z", sha), r"(\d+) \w+ (\w+)\t(.*)")
        return self._trees[sha]

    def main(self) -> str:
        """The branch that others merge into: the project's setting, else origin's default, else main or master."""
        own = (project_setting(self.ws, "Main branch") or "").strip().strip("`")
        ref = self.ask("symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
        guesses = [*([ref] if ref else []), *_both("main"), *_both("master")]
        for name in _both(own) if own else guesses:
            if self.ask("rev-parse", "--verify", "--end-of-options", f"{name}^{{commit}}"):
                return name
        raise NoComparison(f"the main branch {own} doesn't exist here" if own else
                           "the main branch can't be found: add `- Main branch: <name>` to project.md")

    def on_main(self) -> bool:
        branch = self.ask("symbolic-ref", "--quiet", "HEAD")
        return bool(branch) and _short(branch) == _short(self.main())

    def meets(self, other: str) -> str:
        """The commit where the current one meets another branch. After merges in both directions there can be more
        than one; then it is the one that the other branch itself went through."""
        found = (self.ask("merge-base", "--all", "HEAD", self.commit(other)) or "").split()
        if len(found) > 1:
            line = set(self.run("rev-list", "--first-parent", other).split())
            found = [c for c in found if c in line]
        if not found:
            raise NoComparison(f"this branch and {_short(other)} have no clear commit in common: merge "
                               f"{_short(other)} into it, or start again from there")
        return found[0]

    def meets_main(self) -> str:
        """The commit where the current branch meets main. On main itself that is the current commit."""
        return self.commit("HEAD") if self.on_main() else self.meets(self.main())

    def has(self, commit: str) -> bool:
        return bool(self.ask("rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}"))

    def is_ancestor(self, older: str, newer: str) -> bool:
        return self.ask("merge-base", "--is-ancestor", older, newer) is not None

    def files_on_disk(self, also: Collection[str] = ()) -> Files:
        """What a commit of everything would hold now: also new files, without those that Git ignores, except `also`.

        Git builds it in an index and object store of its own. So line endings and large-file filters are applied,
        flags and file times that hide a change don't count, and the user's index stays as it is."""
        if self.ask("config", "--bool", "core.sparseCheckout") == "true":
            raise NoComparison("this is a sparse checkout, so missing files can't be told from deleted ones: "
                               "run `git sparse-checkout disable`")
        if self.run("ls-files", "--unmerged") or self.ask("rev-parse", "--quiet", "--verify", "MERGE_HEAD"):
            raise NoComparison("a merge is unfinished: commit it, or run `git merge --abort`")
        objects = str((self.ws.project / self.run("rev-parse", "--git-path", "objects").rstrip("\n")).resolve())
        quoted = '"' + objects.replace("\\", "\\\\").replace('"', '\\"') + '"'      # it may hold a colon
        with tempfile.TemporaryDirectory(prefix="specmaker-") as d:
            env = {"GIT_INDEX_FILE": str(Path(d) / "index"), "GIT_OBJECT_DIRECTORY": d,
                   "GIT_ALTERNATE_OBJECT_DIRECTORIES": quoted}
            self.stage_all(env, also)
            return self.staged(env)

    def staged(self, env: dict[str, str] | None = None) -> Files:
        """What Git's index holds, or another index that `env` names."""
        return _entries(self.run("ls-files", "--stage", "-z", env=env), r"(\d+) (\w+) \d\t(.*)")

    def stage_all(self, env: dict[str, str], also: Collection[str] = ()) -> None:
        """Fill the empty index that `env` names with everything on disk. It begins as the user's, so that a file
        that is staged although Git ignores it is seen too. All of the repository: the project may be a folder of it."""
        self.run("update-index", "-z", "--index-info", env=env, given=self.run("ls-files", "--stage", "--full-name", "-z", "--", ":/"))
        self.run("add", "--all", "--", ".", env=env)
        if there := [f for f in also if is_file_at(self.ws.project, f)]:
            self.run("add", "--force", "--", *there, env={**env, "GIT_LITERAL_PATHSPECS": "1"})


def is_file_at(top: Path, name: str) -> bool:
    """A file or a link is right there, not behind a link."""
    p = top / name
    return (p.is_symlink() or p.is_file()) and not behind(top, name)


def behind(top: Path, name: str) -> Path | None:
    """The file or link that is where this name needs a folder."""
    above = [top / x for x in reversed(Path(name).parents) if x.name]
    return next((x for x in above if x.is_symlink() or x.is_file()), None)


def _both(branch: str) -> list[str]:
    return [f"refs/remotes/origin/{branch}", f"refs/heads/{branch}"]


def _entries(listing: str, pattern: str) -> Files:
    found = (re.fullmatch(pattern, entry, re.DOTALL) for entry in listing.split("\0") if entry)
    return {m.group(3): Content(m.group(1), m.group(2)) for m in found if m}


def _short(ref: str) -> str:
    return re.sub(r"^refs/(heads|remotes/origin)/", "", ref)

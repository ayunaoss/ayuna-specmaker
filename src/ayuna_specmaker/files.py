"""Project files: changed files, task boundaries, scenario references in code and tests."""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
from pathlib import Path

from .util import ID_RE, now
from .workspace import MASTER_PAGE_RE, Change, Workspace, git, git_z

SCENARIO_ID_RE = re.compile(r"\b(" + ID_RE + r"\.\d{1,3})\b")


TEST_PATH_RE = re.compile(
    r"(^|/)(tests?|__tests__|specs?|e2e|it|integration)/"
    r"|(^|/)test_[^/]+$"
    r"|[._-](test|spec|tests|steps)\.[A-Za-z0-9]+$"
    r"|Tests?\.[A-Za-z0-9]+$"
    r"|\.feature$"
)


SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build",
             "target", ".next", ".tox", ".mypy_cache", ".pytest_cache", "vendor", ".opencode",
             ".claude", ".agents", "coverage"}
# Folder names that usually hold generated output, but where real files live too (build/Dockerfile).
OUTPUT_DIRS = {"dist", "build", "target", "vendor", "coverage"}

# change.json flag, set by `new`: the approved design and plan are binding. Changes created before the flag
# existed keep the checks they started with.
PLAN_GUARD = "plan_guard"


def project_files(ws: Workspace) -> list[Path]:
    root = ws.project
    files: list[Path] = []
    try:
        out = subprocess.run(["git", "-c", "core.quotePath=false", "ls-files", "-co", "--exclude-standard", "-z"],
                             cwd=root, capture_output=True, text=True, encoding="utf-8", errors="surrogateescape",
                             check=True, timeout=60).stdout
        files = [root / ln for ln in out.split("\0") if ln]
    except (OSError, subprocess.SubprocessError):
        for d, dirs, names in os.walk(root):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
            files += [Path(d) / n for n in names]
    ws_root = ws.root.resolve()
    keep = []
    for f in files:
        try:
            rf = f.resolve()
        except OSError:
            continue
        if ws_root == rf or ws_root in rf.parents:
            continue
        if any(part in SKIP_DIRS for part in f.relative_to(root).parts[:-1]) or \
                MASTER_PAGE_RE.fullmatch(f.relative_to(root).as_posix()):
            continue
        keep.append(f)
    return keep


def ws_rel(ws: Workspace) -> str:
    return ws.root.relative_to(ws.project).as_posix()


def skip_path(path: str, ws: Workspace, guard: bool = False) -> bool:
    """Not project code: the workspace, the pages of the master design, tool caches and, unless `guard`, folders named like build output.
    With `guard` those folders count: output that git does not ignore is a change like any other."""
    w = ws_rel(ws)
    skip = SKIP_DIRS - OUTPUT_DIRS if guard else SKIP_DIRS
    return path == w or path.startswith(w + "/") or bool(MASTER_PAGE_RE.fullmatch(path)) or any(part in skip for part in path.split("/")[:-1])


def guarded(c: Change) -> bool:
    return bool(c.state.get(PLAN_GUARD))


def changed_files(ws: Workspace, base: str, guard: bool = False) -> list[str] | None:
    """Files changed since base (committed, staged, unstaged and untracked), relative to the project directory."""
    # with rename detection git lists only the new path, and the file that went away would go unseen
    diff = git_z(ws, "diff", "--name-only", *(["--no-renames"] if guard else []), "-z", "--relative", base)
    if diff is None:
        return None
    untracked = git_z(ws, "ls-files", "--others", "--exclude-standard", "-z") or []
    return sorted(f for f in set(diff) | set(untracked) if not skip_path(f, ws, guard))


def task_paths(story) -> list[str]:   # a backlog.Story
    out = []
    for _, _, text, _ in story.tasks:
        m = re.search(r"\bfiles?\s*:\s*(.+?)(?:\s+[\u2014-]\s+owner\s*:.*)?$", text, re.IGNORECASE)
        if m:
            for x in m.group(1).split(","):
                x = x.strip().strip("`'\"").strip()
                while x.startswith("./"):
                    x = x[2:]
                if x:
                    out.append(x)
    return out


def path_allowed(path: str, allowed: list[str]) -> bool:
    while path.startswith("./"):
        path = path[2:]
    for a in allowed:
        a = a.rstrip("/")
        if path == a or path.startswith(a + "/") or fnmatch.fnmatch(path, a):
            return True
    return False


def path_named(path: str, allowed: list[str]) -> bool:
    """Stricter than path_allowed: an entry allows itself, or what its pattern matches, but a folder name does not
    allow the files in it. `*` stays inside one folder; `**` crosses folders."""
    def match(parts: list[str], pat: list[str]) -> bool:
        if not pat:
            return not parts
        if pat[0] == "**":
            return any(match(parts[i:], pat[1:]) for i in range(len(parts) + 1))
        return bool(parts) and fnmatch.fnmatchcase(parts[0], pat[0]) and match(parts[1:], pat[1:])
    while path.startswith("./"):
        path = path[2:]
    return any(path == a or match(path.split("/"), a.split("/")) for a in allowed)


def scan_refs(ws: Workspace, ids: list[str]) -> dict[str, dict[str, list[str]]]:
    """id -> {'tests': [paths], 'code': [paths]}"""
    wanted = set(ids)
    out: dict[str, dict[str, list[str]]] = {i: {"tests": [], "code": []} for i in ids}
    if not wanted:
        return out
    for f in project_files(ws):
        try:
            if not f.is_file() or f.stat().st_size > 2_000_000:
                continue
            data = f.read_bytes()
        except OSError:
            continue
        if b"\0" in data[:2048]:
            continue
        text = data.decode("utf-8", "ignore")
        found = wanted.intersection(SCENARIO_ID_RE.findall(text))
        if not found:
            continue
        rel = f.relative_to(ws.project).as_posix()
        if TEST_PATH_RE.search(rel):
            kind = "tests"
        elif rel.lower().endswith((".md", ".rst", ".txt", ".adoc")):
            continue  # documentation mentioning an ID is neither code nor a test
        else:
            kind = "code"
        for i in found:
            out[i][kind].append(rel)
    return out


def set_checkpoint(c: Change, event: str) -> None:
    """Record the commit at which code is known to be approved (design approval, sign-off, rewind)."""
    sha = git(c.ws, "rev-parse", "HEAD")
    if sha:
        c.state["checkpoint"] = {"sha": sha, "event": event, "at": now()}


def code_since_checkpoint(c: Change) -> list[str]:
    cp = (c.state.get("checkpoint") or {}).get("sha")
    if not cp:
        return []
    return changed_files(c.ws, cp, guarded(c)) or []

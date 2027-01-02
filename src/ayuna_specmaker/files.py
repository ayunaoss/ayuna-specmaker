"""Project files: changed files, task boundaries, scenario references in code and tests."""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
from collections.abc import Iterable
from pathlib import Path

from .model.workspace import Workspace
from .util import ID_RE

SCENARIO_ID_RE = re.compile(r"\b(" + ID_RE + r"\.\d{1,3})\b")


TEST_PATH_RE = re.compile(
    r"(^|/)(tests?|__tests__|specs?|e2e|it|integration)/"
    r"|(^|/)test_[^/]+$"
    r"|[._-](test|spec|tests|steps)\.[A-Za-z0-9]+$"
    r"|Tests?\.[A-Za-z0-9]+$"
    r"|\.feature$"
)


TEXTS = (".md", ".rst")           # documentation; .txt isn't here, because requirements.txt and CMakeLists.txt are code
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build",
             "target", ".next", ".tox", ".mypy_cache", ".pytest_cache", "vendor", ".opencode",
             ".claude", ".agents", "coverage"}
# Folder names that usually hold generated output, but where real files live too (build/Dockerfile).
OUTPUT_DIRS = {"dist", "build", "target", "vendor", "coverage"}
# files that name what a project depends on, and the locks beside them
MANIFEST_RE = re.compile(r"(^|/)(pyproject\.toml|uv\.lock|poetry\.lock|pdm\.lock|Pipfile(\.lock)?|[\w.-]*requirements[\w.-]*\.(txt|in)|setup\.(py|cfg)|environment\.ya?ml|package(-lock)?\.json|"
                         r"npm-shrinkwrap\.json|yarn\.lock|pnpm-(lock|workspace)\.yaml|bun\.lockb?|deno\.(jsonc?|lock)|go\.(mod|sum)|Cargo\.(toml|lock)|pom\.xml|[\w.-]*\.gradle(\.kts)?|"
                         r"gradle\.lockfile|[\w.-]+\.versions\.toml|Gemfile(\.lock)?|[\w.-]+\.gemspec|composer\.(json|lock)|[\w.-]+\.(cs|fs|vb)proj|packages(\.lock)?\.(config|json)|"
                         r"Directory\.Packages\.props|mix\.(exs|lock)|Package\.(swift|resolved)|Podfile(\.lock)?|pubspec\.(yaml|lock)|conanfile\.(txt|py)|vcpkg\.json|Chart\.(yaml|lock))$")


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
                ws.no_code(f.relative_to(root).as_posix()):
            continue
        keep.append(f)
    return keep


def ws_rel(ws: Workspace) -> str:
    return ws.root.relative_to(ws.project).as_posix()


def skip_path(path: str, ws: Workspace) -> bool:
    """Not project code: the workspace, the master design, the website and tool caches. Folders named like build
    output count: output that Git does not ignore is a change like any other."""
    w = ws_rel(ws)
    skip = SKIP_DIRS - OUTPUT_DIRS
    return path == w or path.startswith(w + "/") or ws.no_code(path) or any(part in skip for part in path.split("/")[:-1])


def task_paths(story) -> list[str]:   # a backlog.Story
    out = []
    for _, _, text, _ in story.tasks:
        m = re.search(r"\bfiles?\s*:\s*(.+?)(?:\s+[\u2014-]\s+(?:owner|needs)\s*:.*)?$", text, re.IGNORECASE)
        if m:
            for x in m.group(1).split(","):
                x = x.strip().strip("`'\"").strip()
                while x.startswith("./"):
                    x = x[2:]
                if x:
                    out.append(x)
    return out


def path_named(path: str, allowed: list[str]) -> bool:
    """An entry allows itself, or what its pattern matches, but a folder name does not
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


def spelled(ids: Iterable[str]) -> tuple[re.Pattern[str], dict[str, str]]:
    """(pattern that finds these scenarios in text, how each is spelled -> its ID): AUTH-01.2 or AUTH_01_2, since most
    languages allow no dots in the name of a test. `TestAUTH_01_2` counts, `XAUTH-01.2` and `AUTH-01.20` don't."""
    forms = {form: i for i in ids for form in (i, re.sub(r"[-.]", "_", i))}
    return re.compile(r"(?<![A-Z0-9])(?:" + ("|".join(map(re.escape, forms)) or r"(?!)") + r")(?!\d)"), forms


def scan_refs(ws: Workspace, ids: list[str]) -> dict[str, dict[str, list[str]]]:
    """id -> {'tests': [paths], 'code': [paths]}"""
    any_id, forms = spelled(ids)
    out: dict[str, dict[str, list[str]]] = {i: {"tests": [], "code": []} for i in ids}
    if not ids:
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
        found = {forms[x] for x in any_id.findall(text)}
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

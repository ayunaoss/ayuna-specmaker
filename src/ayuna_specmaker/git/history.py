"""What main's own line of commits says: what brought a file there, and what one commit changed."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import NamedTuple

from .states import Content, Files, Repo


class Arrival(NamedTuple):
    commit: str
    date: str               # the day of the commit on main, YYYY-MM-DD
    path: str               # where it was then
    rank: int               # the higher, the later


def arrivals(repo: Repo, main: str) -> dict[str, Arrival]:
    """Blob ID -> the first commit of main that held it in the workspace. By content, because archiving moves files."""
    log = repo.run("log", "--first-parent", "--diff-merges=first-parent", "-z", "--format=%x01%H %cs", "--raw", "--no-abbrev",
                   "--no-renames", "--relative", main, "--", f":(literal){repo.ws.folder}")
    out: dict[str, Arrival] = {}
    for n, part in enumerate(re.split(r"\x01(?=[0-9a-f]{40})", log)[1:]):         # the newest first, so the oldest stays
        m = re.match(r"(\w+) ([\d-]+)", part)
        if m:
            out |= {blob: Arrival(m[1], m[2], f, -n) for blob, f in re.findall(r":\d+ \d+ \w+ (\w+) [A-Z]\d*\0([^\0]+)\0", part)
                    if blob.strip("0")}
    return out


def changed_by(repo: Repo, commit: str) -> dict[str, Content | None]:
    """What a commit of main changed, compared with main before it. The first commit of all has nothing before it."""
    parent = repo.ask("rev-parse", "--verify", "--quiet", f"{commit}^1")
    if not parent:
        return {}
    raw = repo.run("diff-tree", "-r", "-z", "--raw", "--no-abbrev", "--no-renames", "--relative", parent, commit)
    return {f: Content(mode, blob) if mode.strip("0") else None
            for mode, blob, f in re.findall(r":\d+ (\d+) \w+ (\w+) [A-Z]\d*\0([^\0]+)\0", raw)}


def some_files(repo: Repo, commit: str, paths: Iterable[str]) -> Files:
    """These files of a commit. In a long history that is much less to read than all of them."""
    paths, out = sorted(set(paths)), Files()
    for k in range(0, len(paths), 200):
        part = paths[k:k + 200]
        raw = repo.run("ls-tree", "-r", "-z", commit, "--", *part)
        found = {m[3]: Content(m[1], m[2]) for m in re.finditer(r"(\d+) \w+ (\w+)\t([^\0]+)\0", raw)}
        out |= {f: x for f, x in found.items() if f in set(part)}
    return out


def blobs(repo: Repo, ids: Iterable[str]) -> dict[str, bytes]:
    """The content of files, by the ID that Git gave it."""
    wanted = sorted(set(ids))
    data = repo.run("cat-file", "--batch", given="".join(f"{x}\n" for x in wanted)).encode("utf-8", "surrogateescape")
    out, at = {}, 0
    for x in wanted:
        end = data.index(b"\n", at)
        size = int(data[at:end].split()[2])
        out[x] = data[end + 1:end + 1 + size]
        at = end + size + 2
    return out

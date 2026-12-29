"""Shared helpers: reports, section content, hashing, constants."""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sys
from graphlib import CycleError, TopologicalSorter
from importlib.metadata import version
from pathlib import Path
from typing import NoReturn

from .markdown import strip_comments

VERSION = version("ayuna-specmaker")   # from pyproject.toml
STATE_FILE = "change.json"
DEFAULT_ROOT = "specmaker"
PHASES = ["ideate", "propose", "accredit", "scrum", "sprint", "retro", "archived"]
TRACKS = ["full", "lite"]
CHANGE_ID_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
TEMPLATES = Path(__file__).resolve().parent / "templates"
ID_RE = r"[A-Z][A-Z0-9]{0,11}-\d{1,4}"


class Report:
    """Collects errors and warnings for a check run."""

    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def err(self, where: str, msg: str) -> None:
        self.errors.append(f"{where}: {msg}")

    def warn(self, where: str, msg: str) -> None:
        self.warnings.append(f"{where}: {msg}")

    def extend(self, other: Report) -> None:
        self.errors += other.errors
        self.warnings += other.warnings

    @property
    def ok(self) -> bool:
        return not self.errors

    def render(self, title: str) -> str:
        out = [(f"== {title}: {'PASS' if self.ok else 'FAIL'} "
               f"({len(self.errors)} error(s), {len(self.warnings)} warning(s))")]
        out += [f"  ERROR   {e}" for e in self.errors]
        out += [f"  WARN    {w}" for w in self.warnings]
        return "\n".join(out)


def die(msg: str, code: int = 2) -> NoReturn:
    print(f"specmaker: {msg}", file=sys.stderr)
    sys.exit(code)


def now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def today() -> str:
    return _dt.date.today().isoformat()


def read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        e.add_note(str(p))              # main() names the file
        raise


def write_text(p: Path, text: str) -> None:
    """Writes a text file as a whole or not at all, with the line endings that most of its lines had."""
    was = p.read_bytes() if p.is_file() else b""
    crlf = 2 * was.count(b"\r\n") > was.count(b"\n")
    tmp = p.with_name(p.name + ".specmaker-tmp")
    tmp.write_text(text, encoding="utf-8", newline="\r\n" if crlf else "\n")
    os.replace(tmp, p)


def whole_number(text: str | None) -> int | None:
    """The number a setting starts with ('8 points (a guess)'), or None if it is not a positive whole number."""
    m = re.match(r"\s*(\d{1,4})(?![\d.,/-])", text or "")
    return int(m.group(1)) if m and int(m.group(1)) > 0 else None


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


EMPTY_LINE_RE = re.compile(
    r"^\s*([-*]\s*)?(\*\*)?[\w .()/-]{0,40}(\*\*)?\s*:?\s*$"  # bare bullet or empty label ("- G1:", "- Pros:")
)


def has_content(body: str) -> bool:
    """True if a section holds real content, not just template scaffolding."""
    lines = strip_comments(body).splitlines()
    table: list[str] = []
    real = False
    for ln in lines + [""]:
        if ln.strip().startswith("|"):
            table.append(ln)
            continue
        if table:
            if any(re.search(r"\w", x) for x in table[2:]):  # header, separator and empty rows are scaffolding
                real = True
            table = []
        st = ln.strip()
        if not st or st.startswith(("#", "```")):
            continue
        if re.fullmatch(r"[-*]\s*[\w ]{0,12}:?", st) or (EMPTY_LINE_RE.match(ln) and st.endswith(":")):
            continue
        real = True
    return real


def find_section(secs: dict[str, str], keyword: str) -> str | None:
    """Best match: exact name, then a name starting with the keyword, then containing it."""
    for test in (lambda n: n == keyword, lambda n: n.startswith(keyword) and not n.startswith(keyword + " driver"),
                 lambda n: keyword in n):
        for name, body in secs.items():
            if test(name):
                return body
    return None


def table_cells(line: str) -> list[str]:
    """Cells of a Markdown table row; an escaped pipe does not split a cell."""
    st = line.strip()
    st = st.removeprefix("|")
    st = st[:-1] if st.endswith("|") and not st.endswith("\\|") else st
    return [x.strip() for x in re.split(r"(?<!\\)\|", st)]


TABLE_RULE_RE = re.compile(r"\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?")


def canonical(obj: dict) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj if isinstance(obj, dict) else {"v": obj}).encode("utf-8", "surrogateescape")).hexdigest()


def find_cycle(graph: dict[str, list[str]], first: set[str] | None = None) -> list[str] | None:
    """One dependency cycle, from its first name back to it: [a, b, a]. Names that are no key are ignored.
    One that runs through a name in `first` is found before any other."""
    for name in sorted(first or ()):
        paths, seen = [[name]], set()
        for path in paths:                    # grows while it is read: the shortest way back is found first
            for d in graph.get(path[-1], []):
                if d == name:
                    return [*path, name]
                if d in graph and d not in seen:
                    seen.add(d)
                    paths.append([*path, d])
    try:
        TopologicalSorter({n: [d for d in deps if d in graph] for n, deps in graph.items()}).prepare()
    except CycleError as e:
        ring = e.args[1][:0:-1]            # graphlib lists it from dependency to dependent, first name twice
        at = ring.index(min(ring))
        return ring[at:] + ring[:at + 1]
    return None

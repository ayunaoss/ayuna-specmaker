"""Shared helpers: reports, Markdown scanning, hashing, constants."""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple


VERSION = "0.4.2"
STATE_FILE = "change.json"
DEFAULT_ROOT = "specmaker"
PHASES = ["ideate", "propose", "accredit", "scrum", "sprint", "retro", "archived"]
TRACKS = ["full", "lite"]
CHANGE_ID_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
SCRIPT = Path(__file__).resolve().parent.parent / "specmaker.py"   # the entry file the skills run
SKILL_DIR = SCRIPT.parent.parent
TEMPLATES = SKILL_DIR / "assets" / "templates"
ID_RE = r"[A-Z][A-Z0-9]{0,11}-\d{1,4}"


class Report:
    """Collects errors and warnings for a check run."""

    def __init__(self) -> None:
        self.errors: List[str] = []
        self.warnings: List[str] = []

    def err(self, where: str, msg: str) -> None:
        self.errors.append(f"{where}: {msg}")

    def warn(self, where: str, msg: str) -> None:
        self.warnings.append(f"{where}: {msg}")

    def extend(self, other: "Report") -> None:
        self.errors += other.errors
        self.warnings += other.warnings

    @property
    def ok(self) -> bool:
        return not self.errors

    def render(self, title: str) -> str:
        out = [f"== {title}: {'PASS' if self.ok else 'FAIL'} "
               f"({len(self.errors)} error(s), {len(self.warnings)} warning(s))"]
        out += [f"  ERROR   {e}" for e in self.errors]
        out += [f"  WARN    {w}" for w in self.warnings]
        return "\n".join(out)


def die(msg: str, code: int = 2) -> "NoReturn":  # type: ignore[name-defined]
    print(f"specmaker: {msg}", file=sys.stderr)
    sys.exit(code)


def now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def today() -> str:
    return _dt.date.today().isoformat()


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class Skipper:
    """Tracks fenced code blocks and multi-line HTML comments, line by line."""

    def __init__(self) -> None:
        self.fence = ""      # opening fence marker while inside a fence, e.g. "```" or "~~~~"
        self.comment = False

    def skip(self, line: str) -> bool:
        """True if this line is inside a fence or comment (or opens/closes one)."""
        if self.comment:
            if "-->" in line:
                self.comment = False
            return True
        m = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if self.fence:
            # a closing fence is the same marker, at least as long, with nothing after it (CommonMark)
            if m and m.group(1)[0] == self.fence[0] and len(m.group(1)) >= len(self.fence) and not m.group(2).strip():
                self.fence = ""
            return True
        # a backtick fence's info string may not contain a backtick: ```npm test``` is inline code, not a fence
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            self.fence = m.group(1)
            return True
        start = line.rfind("<!--")
        if start != -1 and "-->" not in line[start:]:
            self.comment = True
            return line.lstrip().startswith("<!--")
        return False


def strip_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def sections(text: str, level: int = 2) -> Dict[str, str]:
    """Map heading text (lower-case, numbering stripped) -> body for one heading level."""
    marker = "#" * level
    pat = re.compile(r"^" + marker + r"\s+(?!#)(.+?)\s*$", re.M)
    out: Dict[str, str] = {}
    matches = list(pat.finditer(text))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end():end]
        # cut at any higher-level heading
        hi = re.search(r"^#{1," + str(level - 1) + r"}\s", body, re.M) if level > 1 else None
        if hi:
            body = body[:hi.start()]
        name = re.sub(r"^[\d.\s]+", "", m.group(1)).strip().lower()
        out[name] = body
    return out


EMPTY_LINE_RE = re.compile(
    r"^\s*([-*]\s*)?(\*\*)?[\w .()/-]{0,40}(\*\*)?\s*:?\s*$"  # bare bullet or empty label ("- G1:", "- Pros:")
)


def has_content(body: str) -> bool:
    """True if a section holds real content, not just template scaffolding."""
    lines = strip_comments(body).splitlines()
    table: List[str] = []
    real = False
    for ln in lines + [""]:
        if ln.strip().startswith("|"):
            table.append(ln)
            continue
        if table:
            if len(table) > 2:  # header + separator alone is scaffolding
                real = True
            table = []
        st = ln.strip()
        if not st or st.startswith("#") or st.startswith("```"):
            continue
        if re.fullmatch(r"[-*]\s*[\w ]{0,12}:?", st) or (EMPTY_LINE_RE.match(ln) and st.endswith(":")):
            continue
        real = True
    return real


def find_section(secs: Dict[str, str], keyword: str) -> Optional[str]:
    """Best match: exact name, then a name starting with the keyword, then containing it."""
    for test in (lambda n: n == keyword, lambda n: n.startswith(keyword) and not n.startswith(keyword + " driver"),
                 lambda n: keyword in n):
        for name, body in secs.items():
            if test(name):
                return body
    return None


def _outline(text: str) -> Tuple[List[Tuple[str, bool, str]], bool]:
    rows: List[Tuple[str, bool, str]] = []
    name = fence = ""
    comment = False
    for ln in text.splitlines():
        if comment:
            comment = "-->" not in ln
            continue
        m = re.match(r"^\s*(?:(?:[-*+]|\d+[.)])\s+)?(`{3,}|~{3,})(.*)$", ln)   # a fence may open a list entry
        if fence:
            if m and re.match(r"^\s*[`~]", ln) and m.group(1).startswith(fence) and not m.group(2).strip():
                fence = ""
            rows.append((ln, True, name))
            continue
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = m.group(1)
            rows.append((ln, True, name))
            continue
        if ln.lstrip().startswith("<!--") and "-->" not in ln:
            comment = True
            continue
        ln = re.sub(r"<!--.*?-->", "", ln)
        if re.match(r"^#{1,2}\s", ln):
            name = re.sub(r"^#+[\d.\s]*", "", ln).strip().lower() if ln.startswith("##") else ""
        else:
            rows.append((ln, False, name))
    return rows, bool(fence) or comment


def outline(text: str) -> List[Tuple[str, bool, str]]:
    """(line, inside a code fence, name of the level-2 section it is in) without comments. Unlike sections(),
    headings inside a fence do not end a section, and sections with the same name are all kept."""
    return _outline(text)[0]


def unclosed(text: str) -> bool:
    """A code fence or comment is never closed, so what follows it cannot be read reliably."""
    return _outline(text)[1]


def table_cells(line: str) -> List[str]:
    """Cells of a Markdown table row; an escaped pipe does not split a cell."""
    st = line.strip()
    st = st[1:] if st.startswith("|") else st
    st = st[:-1] if st.endswith("|") and not st.endswith("\\|") else st
    return [x.strip() for x in re.split(r"(?<!\\)\|", st)]


TABLE_RULE_RE = re.compile(r"\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?")


def canonical(obj: dict) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj if isinstance(obj, dict) else {"v": obj}).encode()).hexdigest()

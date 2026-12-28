"""The blocks that pages of the master design are made of, and how a page is read and written (design 3.6).

A block is a `###` heading with its text, in a group under a `##` heading. Its text is kept word for word. Lines
of the script at its end ("Known difference: ...", "Last changed by ...") are kept apart from it."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from typing import NamedTuple

from ..markdown import OPEN_BLOCK, Line, scan, unclosed
from ..util import ID_RE

README = "README.md"
COMPONENTS = "components.md"
AREA_RE = re.compile(r"areas/([a-z0-9]+(?:-[a-z0-9]+)*(?:/[a-z0-9]+(?:-[a-z0-9]+)*)*)\.md")
GROUPS = {
    README: ("Overview", "Structure", "Cross-cutting", "Technology and deployment", "Key decisions", "Not covered yet"),
    COMPONENTS: ("Shared paths", "Components"),
    "areas": ("Overview", "Requirements", "Data", "Interfaces", "Flows and errors"),
}
PAGE_LIST = "Pages"                        # the script's own list at the end of README.md
CHANGES = ("added", "modified", "removed")
CHANGE_RE = re.compile(r"Change:\s*(\S*)\s*$")
KNOWN_RE = re.compile(r"Known difference: (\S.*)")
LAST_RE = re.compile(r"Last changed by \[([a-z0-9-]+)\]\((?:\.\./)*decisions/([a-z0-9-]+)\.md\)")
KEY_RE = re.compile(r"###\s+(?:Requirement:\s*\[(" + ID_RE + r")\]|Component:\s*`?([^`]*?)`?\s*$)")


class Block(NamedTuple):
    group: str
    text: str                       # the heading and all that follows, without lines of the script
    line: int = 0                   # where the heading is, counted from 1
    change: str = ""                # added, modified or removed; only in a record
    known: tuple[str, ...] = ()     # accepted departures of the code from this block
    by: str = ""                    # the change that added or last modified it

    @property
    def title(self) -> str:
        return re.sub(r"^###\s+", "", self.text.split("\n", 1)[0]).strip()

    @property
    def key(self) -> str:
        """What stays the same when the block is modified: a requirement's ID, a component's name, else the heading."""
        m = KEY_RE.match(self.text.split("\n", 1)[0])
        return (m.group(1) or m.group(2)).strip() if m else " ".join(self.title.lower().split())

    @property
    def body(self) -> str:
        return self.text.split("\n", 1)[1] if "\n" in self.text else ""

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()


class Page(NamedTuple):
    title: str
    blocks: tuple[Block, ...]
    pages: tuple[str, ...] = ()     # what the script's list names


def groups_of(path: str) -> tuple[str, ...] | None:
    """The groups that a page of the master has, in their order, or None when there is no such page."""
    return GROUPS["areas"] if AREA_RE.fullmatch(path) else GROUPS.get(path) if path != "areas" else None


def capability(path: str) -> str | None:
    m = AREA_RE.fullmatch(path)
    return m.group(1) if m else None


def area_page(cap: str) -> str:
    return f"areas/{cap}.md"


def read_blocks(lines: Sequence[Line], marked: bool) -> tuple[list[Block], list[tuple[int, str]]]:
    """Blocks under group headings, and (line, problem) for text that is in none of them. `marked`: each block of a
    record says after its heading whether it is added, modified or removed."""
    blocks: list[Block] = []
    odd: list[tuple[int, str]] = []
    group, at = "", None
    for i, line in enumerate(lines):
        head = "" if line.kind else line.seen
        if re.match(r" {1,3}#{1,6}\s", head):       # shown as a heading, but no check would see it
            odd.append((line.no, f"heading '{head.strip()[:60]}' is indented: start it at the beginning of the line"))
        if not re.match(r"#{1,3}\s", head):
            # a comment there is fine in a record; the master is written again, and would lose it
            if at is None and (line.seen if marked else line.text).strip() and not (marked and line.kind == "comment"):
                odd.append((line.no, f"'{line.text.strip()[:60]}' is in no block: put it under a '###' heading"))
            continue
        if at is not None:
            blocks.append(_block(group, lines[at:i], marked, odd))
            at = None
        if head.startswith("###"):
            at = i
            if not group:
                odd.append((line.no, f"block '{head[3:].strip()}' is in no group"))
        else:
            group = head.lstrip("#").strip()
    if at is not None:
        blocks.append(_block(group, lines[at:], marked, odd))
    return blocks, odd


def _block(group: str, lines: Sequence[Line], marked: bool, odd: list[tuple[int, str]]) -> Block:
    first, rest, change = lines[0], list(lines[1:]), ""
    if marked:
        k = next((k for k, x in enumerate(rest) if x.text.strip()), None)
        m = CHANGE_RE.match(rest[k].seen) if k is not None and not rest[k].kind else None
        if m and k is not None:
            change = m.group(1).lower()
            del rest[:k + 1]
        if change not in CHANGES:
            need = "needs the line 'Change: added', 'Change: modified' or 'Change: removed' right after its heading"
            odd.append((first.no, f"'{first.text.strip()}' {need}"))
        while rest and not rest[0].text.strip():
            del rest[0]
        rest = [Line(0, "", "", 0, ""), *rest] if rest else rest
    known, by = _take_script_lines(rest)
    if marked and (known or by):
        odd.append((first.no, f"'{first.text.strip()}' ends with a line that only the script writes: leave it out"))
    text = "\n".join([first.text, *(x.text for x in rest)]).rstrip() + "\n"
    return Block(group, text, first.no, change, known, by)


def _take_script_lines(lines: list[Line]) -> tuple[tuple[str, ...], str]:
    """Removes the script's lines from the end of a block."""
    known: list[str] = []
    by = ""
    while lines:
        last = lines[-1]
        if last.text.strip() and last.kind:
            break
        if not last.text.strip():
            lines.pop()
        elif not by and not known and (m := LAST_RE.fullmatch(last.text)) and m.group(1) == m.group(2):
            by = m.group(1)
            lines.pop()
        elif m := KNOWN_RE.fullmatch(last.text):
            known.insert(0, m.group(1))
            lines.pop()
        else:
            break
    return tuple(known), by


def read_page(path: str, text: str) -> tuple[Page, list[tuple[int, str]]]:
    """A page of the master and what is wrong with its form. A page without problems is written back as it was."""
    lines = scan(text)
    groups = groups_of(path) or ()
    title = next((x for x in lines if x.text.strip()), None)
    m = re.fullmatch(r"#\s+(\S.*?)\s*", title.text) if title and not title.kind else None
    odd = [] if m else [(1, "must start with a '# ' title")]
    lines = lines[title.no:] if title and m else lines
    names: tuple[str, ...] = ()
    at = next((k for k, x in enumerate(lines) if not x.kind and x.text.strip() == f"## {PAGE_LIST}"), None)
    if path == README and at is not None:
        names, more = _read_list(lines[at + 1:])
        odd += more
        lines = lines[:at]
    blocks, more = read_blocks(lines, marked=False)
    odd += more + _group_problems(lines, groups)
    if never := unclosed(text):
        odd.append((never, OPEN_BLOCK))
    seen: dict[str, int] = {}
    for b in blocks:
        for name in {b.key, " ".join(b.title.lower().split())}:
            if name in seen:
                odd.append((b.line, f"'{b.title}' is on this page twice (also on line {seen[name]})"))
            seen[name] = b.line
    return Page(m.group(1) if m else "", tuple(blocks), names), odd


def _group_problems(lines: Sequence[Line], groups: Sequence[str]) -> list[tuple[int, str]]:
    odd: list[tuple[int, str]] = []
    last = -1
    for x in lines:
        if x.kind or not re.match(r"#{1,2}\s", x.seen):
            continue
        name = x.seen.lstrip("#").strip()
        at = groups.index(name) if name in groups and x.seen.startswith("## ") else None
        if at is None:
            odd.append((x.no, f"'{x.seen.strip()}' is no group of this page ({', '.join(groups)})"))
        elif at <= last:
            odd.append((x.no, f"group '{name}' is out of order or here twice (the order is {', '.join(groups)})"))
        else:
            last = at
    return odd


def _read_list(lines: Sequence[Line]) -> tuple[tuple[str, ...], list[tuple[int, str]]]:
    names, odd = [], []
    for x in lines:
        m = re.fullmatch(r"- \[(.+)\]\((.+)\)", x.text)
        if m and capability(m.group(2)) == m.group(1):
            names.append(m.group(2))
        elif x.text.strip():
            odd.append((x.no, f"'{x.text.strip()[:60]}' is not part of the script's list of pages"))
    return tuple(names), odd


def write_page(path: str, page: Page) -> str:
    out = [f"# {page.title}\n"]
    for group in groups_of(path) or ():
        blocks = [b for b in page.blocks if b.group == group]
        if blocks:
            out.append(f"## {group}\n")
            out += [_with_script_lines(path, b) for b in blocks]
    if path == README and page.pages:
        out.append(f"## {PAGE_LIST}\n")
        out.append("".join(f"- [{capability(p)}]({p})\n" for p in page.pages))
    return "\n".join(out)


def _with_script_lines(path: str, b: Block) -> str:
    out = b.text
    for known in b.known:
        out += f"\nKnown difference: {known}\n"
    return out + (f"\nLast changed by [{b.by}]({'../' * path.count('/')}decisions/{b.by}.md)\n" if b.by else "")

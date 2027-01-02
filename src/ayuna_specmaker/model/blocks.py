"""The pages of docs/design/, the blocks they are made of, and how a page is read and written (design 3.6).

A block is a `###` heading with its text, in a group under a `##` heading. Its text is kept word for word. Lines
of the script at its end ("Known difference: ...", "Last changed by ...") are kept apart from it."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from typing import NamedTuple

from ..markdown import OPEN_BLOCK, Line, scan, unclosed
from ..util import ID_RE

INDEX = "index.md"                         # the overall design; <component>/index.md is the page of one component
NAME = r"[a-z0-9]+(?:-[a-z0-9]+)*"
PAGE_RE = re.compile(rf"({NAME})/({NAME}(?:/{NAME})*)\.md")
IMPLEMENTATIONS = "implementations.md"   # which implementation builds what; only where a component isn't simply one folder
RESERVED = ("areas", "decisions", "implementations", "index", "roadmap")       # no component: pages and folders of docs/design/, now or in 1.0
CONTRACTS = "contracts"                    # the folder of signed interface files in the folder of a component
GROUPS = {
    INDEX: ("Overview", "Structure", "Cross-cutting", "Technology and deployment", "Key decisions", "Not covered yet"),
    IMPLEMENTATIONS: ("Implementations",),
    "component": ("Component", "Overview", "Structure"),
    "capability": ("Overview", "Requirements", "Data", "Interfaces", "Flows and errors"),
}
LISTS = {INDEX: "Components", IMPLEMENTATIONS: "Who builds what", "component": "Pages"}        # the script's own list at the end of a page
LISTED_RE = re.compile(r"\|.*\||- \[.+\]\(.+\)")
CHANGES = ("added", "modified", "removed")
CHANGE_RE = re.compile(r"Change:\s*(\S*)\s*$")
KNOWN_RE = re.compile(r"Known difference: (\S.*)")
BY = ("Last changed by", "Signed, and not built yet:")           # a block that is built, and one that isn't
LAST_RE = re.compile(rf"({'|'.join(BY)}) \[([a-z0-9-]+)\]\((?:\.\./)*decisions/([a-z0-9-]+)\.md\)")
STATE_RE = re.compile(r"Signed: r(\d+)\. Built: (?:r(\d+)|not yet)\.(?: Rework: open, from (.+?)\.)?(?: Not finished in: (\S.*)\.)?")
KEY_RE = re.compile(r"Requirement:\s*\[(" + ID_RE + r")\]|(?:Component|Implementation):\s*`?([^`]*?)`?$")


class Block(NamedTuple):
    group: str
    text: str                       # the heading and all that follows, without lines of the script
    line: int = 0                   # where the heading is, counted from 1
    change: str = ""                # added, modified or removed; only in a record
    known: tuple[str, ...] = ()     # accepted departures of the code from this block
    by: str = ""                    # the change that added or last modified it
    built: bool = True              # false: only its design is signed

    @property
    def title(self) -> str:
        return scan(self.text.split("\n", 1)[0])[0].shape.title

    @property
    def key(self) -> str:
        """What stays the same when the block is modified: a requirement's ID, a component's name, else the heading."""
        m = KEY_RE.match(self.title)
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
    listed: tuple[str, ...] = ()    # the lines of the script's list
    state: str = ""                 # the page of a component: the script's line about its latest signed design and what is built

    @property
    def standing(self) -> tuple[int, int, bool]:
        """(revision signed, revision built or 0, is rework open). A page without the line is of a component that was there already."""
        m = STATE_RE.fullmatch(self.state)
        return (int(m[1]), int(m[2] or 0), bool(m[3])) if m else (1, 1, False)

    @property
    def unfinished(self) -> list[str]:
        """The implementations that this line names, because what is signed isn't built there."""
        m = STATE_RE.fullmatch(self.state)
        return m[4].split(", ") if m and m[4] else []


def kind_of(path: str) -> str:
    """index.md, implementations.md, "component", "capability", or "" when docs/design/ has no such page."""
    if path in (INDEX, IMPLEMENTATIONS):
        return path
    m = PAGE_RE.fullmatch(path)
    if not m or m[1] in RESERVED:
        return ""
    if m[2] == "index":
        return "component"
    return "" if m[2].split("/")[-1] == "index" or m[2].split("/")[0] == CONTRACTS else "capability"


def groups_of(path: str) -> tuple[str, ...] | None:
    """The groups that a page of the master has, in their order, or None when there is no such page."""
    return GROUPS.get(kind_of(path))


def capability(path: str) -> str | None:
    """'lib-a/parsing' for the page of a capability: two components can each have one of the same name."""
    return path[:-3] if kind_of(path) == "capability" else None


def component_of(path: str) -> str | None:
    """The component whose folder holds this page."""
    return path.split("/")[0] if kind_of(path) in ("component", "capability") else None


def component_page(name: str) -> str:
    return f"{name}/{INDEX}"


def holds_requirements(path: str) -> bool:
    """The page of a capability. A record from 1.0 names it areas/<capability>.md, and a signed text stays as it is."""
    return bool(capability(path)) or path.startswith("areas/")


def read_blocks(lines: Sequence[Line], marked: bool) -> tuple[list[Block], list[tuple[int, str]]]:
    """Blocks under group headings, and (line, problem) for text that is in none of them. `marked`: each block of a
    record says after its heading whether it is added, modified or removed."""
    blocks: list[Block] = []
    odd: list[tuple[int, str]] = []
    group, at = "", None
    for i, line in enumerate(lines):
        shape = line.shape
        if shape.level and line.seen[:1] == " ":     # it counts, and a page is written with headings at the beginning of the line
            odd.append((line.no, f"heading '{line.seen.strip()[:60]}' is indented: start it at the beginning of the line"))
        if not 0 < shape.level <= 3:
            # a comment there is fine in a record; the master is written again, and would lose it
            if at is None and (line.seen if marked else line.text).strip() and not (marked and line.kind == "comment"):
                odd.append((line.no, f"'{line.text.strip()[:60]}' is in no block: put it under a '###' heading"))
            continue
        if at is not None:
            blocks.append(_block(group, lines[at:i], marked, odd))
            at = None
        if shape.level == 3:
            at = i
            if not group:
                odd.append((line.no, f"block '{shape.title}' is in no group"))
        else:
            group = shape.title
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
    known, by, built = _take_script_lines(rest)
    if marked and (known or by):
        odd.append((first.no, f"'{first.text.strip()}' ends with a line that only the script writes: leave it out"))
    text = "\n".join([first.text, *(x.text for x in rest)]).rstrip() + "\n"
    return Block(group, text, first.no, change, known, by, built)


def _take_script_lines(lines: list[Line]) -> tuple[tuple[str, ...], str, bool]:
    """Removes the script's lines from the end of a block."""
    known: list[str] = []
    by, built = "", True
    while lines:
        last = lines[-1]
        if last.text.strip() and last.kind:
            break
        if not last.text.strip():
            lines.pop()
        elif not by and not known and (m := LAST_RE.fullmatch(last.text)) and m.group(2) == m.group(3):
            by, built = m.group(2), m.group(1) == BY[0]
            lines.pop()
        elif m := KNOWN_RE.fullmatch(last.text):
            known.insert(0, m.group(1))
            lines.pop()
        else:
            break
    return tuple(known), by, built


def read_page(path: str, text: str) -> tuple[Page, list[tuple[int, str]]]:
    """A page of the master and what is wrong with its form. A page without problems is written back as it was."""
    return read_form(text, groups_of(path) or (), LISTS.get(kind_of(path), ""))


def read_form(text: str, groups: Sequence[str], own_list: str) -> tuple[Page, list[tuple[int, str]]]:
    """`own_list`: the heading of the list that the script keeps at the end, or ""."""
    lines = scan(text)
    title = next((x for x in lines if x.text.strip()), None)
    heading = title.text.strip()[1:].strip() if title and title.shape.level == 1 and title.shape.title else ""
    odd = [] if heading else [(1, "must start with a '# ' title")]
    lines = lines[title.no:] if title and heading else lines
    first = next((k for k, x in enumerate(lines) if x.text.strip()), None)
    state = lines[first].text if own_list == LISTS["component"] and first is not None and STATE_RE.fullmatch(lines[first].text) else ""
    lines = lines[(first or 0) + 1:] if state else lines
    names: tuple[str, ...] = ()
    at = next((k for k, x in enumerate(lines) if x.shape.level == 2 and x.shape.title == own_list), None)
    if own_list and at is not None:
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
    return Page(heading, tuple(blocks), names, state), odd


def _group_problems(lines: Sequence[Line], groups: Sequence[str]) -> list[tuple[int, str]]:
    odd: list[tuple[int, str]] = []
    last = -1
    for x in lines:
        if x.shape.level not in (1, 2):
            continue
        name = x.shape.title
        at = groups.index(name) if name in groups and x.shape.level == 2 else None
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
        if LISTED_RE.fullmatch(x.text):
            names.append(x.text)
        elif x.text.strip():
            odd.append((x.no, f"'{x.text.strip()[:60]}' is not part of the list that the script keeps at the end of the page"))
    return tuple(names), odd


def write_page(path: str, page: Page) -> str:
    out = [f"# {page.title}\n", *([f"{page.state}\n"] if page.state else [])]
    for group in groups_of(path) or ():
        blocks = [b for b in page.blocks if b.group == group]
        if blocks:
            out.append(f"## {group}\n")
            out += [_with_script_lines(path, b) for b in blocks]
    if page.listed:
        out.append(f"## {LISTS[kind_of(path)]}\n")
        out.append("".join(f"{x}\n" for x in page.listed))
    return "\n".join(out)


def _with_script_lines(path: str, b: Block) -> str:
    out = b.text
    for known in b.known:
        out += f"\nKnown difference: {known}\n"
    return out + (f"\n{BY[not b.built]} [{b.by}]({'../' * path.count('/')}decisions/{b.by}.md)\n" if b.by else "")

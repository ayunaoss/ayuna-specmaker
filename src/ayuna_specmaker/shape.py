"""What a line of Markdown is: a heading, a row of a table, an entry of a list or part of a quote.

`markdown-it-py` decides it. Two kinds of lines it shows as plain text or as an example still count, because otherwise no check
would see them: a row of a table whose line of dashes doesn't fit, and a list entry that is indented too far.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from markdown_it import MarkdownIt
from markdown_it.rules_block.table import escapedSplit

NESTING = 100
_PARSER = MarkdownIt("commonmark", {"maxNesting": NESTING}).enable("table")
_PARSER.core.ruler.enableOnly(["normalize", "block"])
_RULE_RE = re.compile(r":?-+:?")
_ENTRY_RE = re.compile(r"\s*([-*+]|\d{1,9}[.)])(?:\s+|$)")
_BOX_RE = re.compile(r"\[([ xX~])\](?:\s+|$)")


class Shape(NamedTuple):
    level: int = 0                          # of a heading, else 0
    title: str = ""
    cells: tuple[str, ...] = ()             # of a row, with its pipes unescaped
    head: bool = False                      # the row that names the columns
    rule: bool = False                      # the line of dashes
    marker: str = ""                        # of a list entry: - * + or 1.
    entry: str = ""                         # its text on this line
    box: str = ""                           # the character in its checkbox
    indent: int = 0                         # of its marker, in columns
    quote: bool = False


PLAIN = Shape()


def _cells(line: str) -> tuple[str, ...]:
    """As the library splits a row, also when it has more cells than the columns, which the library leaves out."""
    found = escapedSplit(line.strip())
    found = found[1:] if found and found[0] == "" else found
    return tuple(x.strip() for x in (found[:-1] if found and found[-1] == "" else found))


def _row(line: str) -> Shape:
    cells = _cells(line)
    return Shape(cells=cells or ("",), rule=bool(cells) and all(_RULE_RE.fullmatch(x) for x in cells))


def _entry(line: str) -> Shape:
    m = _ENTRY_RE.match(line)
    if not m:
        return PLAIN
    text = line[m.end():].rstrip()
    box = _BOX_RE.match(text)
    return Shape(marker=m[1], entry=text, box=box[1] if box else "", indent=len(line[:m.start(1)].expandtabs(4)))


def shapes(lines: list[str]) -> list[Shape]:
    """One for each line. Lines that are code or a comment are given as empty ones."""
    out = [PLAIN] * len(lines)
    for t in _PARSER.parse("\n".join(lines)):
        if not t.map or t.map[0] >= len(lines):
            continue
        at, end = t.map[0], min(t.map[1], len(lines))
        if t.type == "heading_open" and t.level == 0 and t.markup.startswith("#"):       # a line of dashes under a text makes none here
            out[at] = Shape(level=len(t.markup))
        elif t.type == "inline" and out[at].level:
            out[at] = out[at]._replace(title=t.content.strip())
        elif t.type == "blockquote_open":
            out[at:end] = [Shape(quote=True)] * (end - at)
        elif t.type == "table_open" and not out[at].quote and not out[at].marker:
            out[at:end] = [_row(x) for x in lines[at:end]]
        elif t.type == "list_item_open" and not out[at].quote and not out[at].marker:
            out[at] = _entry(lines[at])
    for i, line in enumerate(lines):
        if out[i] == PLAIN:
            out[i] = _row(line) if line.lstrip().startswith("|") else _entry(line)
    for i in range(len(out) - 1):
        if out[i].cells and not out[i].rule and out[i + 1].rule:
            out[i] = out[i]._replace(head=True)
    return out

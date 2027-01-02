"""Reading Markdown: which lines are text, code or comment, and the sections they are in.

The library finds the blocks; every caller gets the original lines, so approved text stays word for word.
"""

from __future__ import annotations

import re
from bisect import bisect_left
from functools import lru_cache
from typing import NamedTuple

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline

from .shape import NESTING, PLAIN, Shape, shapes

# A comment as a browser reads it. The last form never ends. One that ends with the mistyped "--!>" counts as not
# closed, because browsers and Markdown disagree about what follows it.
_COMMENT_RE = re.compile(r"<!--(?:-?>|.*?--!?>)|<!--", re.DOTALL)


def _inline_comment(state: StateInline, silent: bool) -> bool:
    """Marks a comment inside a paragraph. One that the paragraph doesn't close is shown as text."""
    src, pos = state.src, state.pos
    if not src.startswith("<!--", pos):
        return False
    if "last" not in state.env:
        state.env["last"] = src.rfind("-->")
    if state.env["last"] <= pos:
        return False
    found = _COMMENT_RE.match(src, pos)
    clear = not found.group().endswith("--!>")
    state.pos = found.end() if clear else state.posMax
    if not silent:
        state.push("comment", "", 0).meta = {"span": (pos, state.pos if clear else len(src) + 1)}
    return True


_PARSER = MarkdownIt("commonmark", {"maxNesting": NESTING})
_PARSER.core.ruler.enableOnly(["normalize", "block"])
_PARSER.inline.ruler.before("html_inline", "comment", _inline_comment)
_PARSER.inline.ruler.enableOnly(["text", "newline", "escape", "backticks", "comment", "autolink", "html_inline"])


# what a check says about the line that `unclosed` names
OPEN_BLOCK = ("code block or comment is never closed, or not in the list entry or quote it starts in; "
              "what follows can't be read reliably")


def text_lines(text: str) -> list[str]:
    """Lines with their endings. Unlike str.splitlines, only a line feed ends one, so no other character gets lost."""
    return re.findall(r"[^\n]*\n|[^\n]+", text)


class Line(NamedTuple):
    no: int      # counted from 1
    text: str    # the original line
    kind: str    # "" for text (indented code too), "code" for a fenced block, "comment" when a longer one hides it all
    start: int   # first line of the block a code or comment line is in, else 0
    seen: str    # the line without comments
    shape: Shape = PLAIN        # what the line is, without its comments


def _comments(content: str, inline: bool) -> list[tuple[int, int]]:
    """Where comments start and end in one block. A last one without an end reaches past the block."""
    if "<!--" not in content:
        return []
    if inline:
        return [t.meta["span"] for t in _PARSER.inline.parse(content, _PARSER, {}, []) or [] if t.type == "comment"]
    spans = []
    for m in _COMMENT_RE.finditer(content):
        if m.group() == "<!--" or m.group().endswith("--!>"):
            return [*spans, (m.start(), len(content) + 1)]
        spans.append(m.span())
    return spans


@lru_cache(maxsize=512)  # most checks read the same few files several times
def _read(text: str) -> tuple[tuple[Line, ...], int | None]:
    texts = [*(x.rstrip("\n").removesuffix("\r") for x in text_lines(text)), "", "end"]           # if even this last line is in a code block, it never closes
    lines = [texts[0].removeprefix("\ufeff"), *texts[1:]]
    out: list[Line] = []
    unclear: list[int] = []                           # first lines of comments that their own block doesn't close
    while len(out) < len(lines):
        if len(unclear) > 10:
            raise SystemExit(f"specmaker: a Markdown file has too many comments like the one on line {unclear[0] + 1}: "
                             f"{OPEN_BLOCK}")
        top = len(out)
        code, hidden, first = _read_from(lines, top)
        for i in range(top, len(lines) if first is None else first + 1):
            if i in code:
                out.append(Line(i + 1, texts[i], "code", code[i] + 1, lines[i]))
                continue
            start, seen = hidden.get(i, (-1, lines[i]))
            if i == top and unclear and not seen.strip():
                start = unclear[-1]                   # the line on which the comment before this part ends
            out.append(Line(i + 1, texts[i], "comment" if start >= 0 else "", start + 1, seen))
        if first is not None:
            # A browser may hide more, but then real text could be lost: the comment ends at the next "-->",
            # and what follows is read afresh
            unclear.append(first)
            end = next((k for k in range(first + 1, len(lines)) if "-->" in lines[k]), len(lines))
            out += [Line(k + 1, texts[k], "comment", first + 1, "") for k in range(first + 1, end)]
            if end < len(lines):
                lines[end] = lines[end].split("-->", 1)[1]
    never = unclear[0] + 1 if unclear else out[-1].start if out[-1].kind else None
    out = out[:-2]
    found = shapes(["" if x.kind else x.seen for x in out])
    return tuple(x if s is PLAIN else x._replace(shape=s) for x, s in zip(out, found, strict=True)), never


def _read_from(lines: list[str], top: int) -> tuple[dict[int, int], dict[int, tuple[int, str]], int | None]:
    """From line `top` on: line -> first line of its fenced block; line with a comment -> `_what_is_left`;
    and the line of the first comment that its own block doesn't close, where this reading ends."""
    code: dict[int, int] = {}
    hidden: dict[int, tuple[int, str]] = {}
    for t in _PARSER.parse("\n".join(lines[top:])):
        if t.level >= NESTING - 1:                   # the library reads nothing after this point
            raise SystemExit("specmaker: a Markdown file nests lists or quotes too deeply to be read")
        if t.type == "fence":
            code.update(dict.fromkeys(range(top + t.map[0], top + t.map[1]), top + t.map[0]))
        elif t.type in ("inline", "html_block"):
            spans = _comments(t.content, t.type == "inline")
            if spans:
                hidden.update(_what_is_left(lines, top + t.map[0], t.content, spans))
                if spans[-1][1] > len(t.content):
                    return code, hidden, top + t.map[0] + t.content.count("\n", 0, spans[-1][0])
    return code, hidden, None


def _what_is_left(texts: list[str], top: int, content: str, spans: list[tuple[int, int]]) -> dict[int, tuple[int, str]]:
    """For each line of a block with comments: the first line of the longer comment that hides it, or -1,
    and the original line without its comments."""
    left = list(content)
    inside: dict[int, int] = {}                       # line in the block -> first line of its longer comment
    ends = [m.start() for m in re.finditer("\n", content)]
    for a, b in spans:
        left[a:b] = [ch if ch == "\n" else "" for ch in left[a:b]]
        first, last = bisect_left(ends, a), bisect_left(ends, b)
        if last > first:
            inside.update({k: first for k in range(first, last + 1) if k not in inside})
    rows: dict[int, tuple[int, str]] = {}
    lines = content.split("\n")
    start = 0
    for k, was in enumerate(lines):
        lead = len(was) - len(was.lstrip())
        now = "".join(left[start + lead:start + len(was.rstrip())])
        start += len(was) + 1
        line, was = texts[top + k] if top + k < len(texts) else "", was.strip()
        if now == was and k not in inside:
            continue
        at = line.rfind(was)                          # what stands before it belongs to a list, quote or heading
        seen = line[:at] + now + line[at + len(was):] if at >= 0 and was else ("" if k in inside else line)
        whole = k in inside and not now.strip() and (k > inside[k] or not seen.strip())
        rows[top + k] = (top + inside[k] if whole else -1, seen)
    return rows


def scan(text: str) -> tuple[Line, ...]:
    return _read(text)[0]


def unclosed(text: str) -> int | None:
    """The line where a code fence or comment opens that never closes, or a comment that its own block (such as
    a list entry) doesn't close. What follows can't be read reliably: whatever writes or signs must refuse."""
    return _read(text)[1]


def strip_comments(text: str) -> str:
    """Without comments, as a browser shows it. Line numbers stay the same."""
    if "<!--" not in text:
        return text
    if "\n" in text:
        return "\n".join(line.seen for line in scan(text))
    for a, b in reversed(_comments(text, inline=True)):
        text = text[:a] + text[b:]
    return text


_LINKS = MarkdownIt("commonmark", {"maxNesting": NESTING})
_LINKS.validateLink = lambda url: True            # list every link, also one that a browser would refuse
_HTML_LINK_RE = re.compile(r"""\b(?:href|src)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""", re.IGNORECASE)


def links(text: str) -> list[tuple[int, str]]:
    """(line, target) of every link and image. The line is where its paragraph starts."""
    out: list[tuple[int, str]] = []
    for block in _LINKS.parse(strip_comments(text)):
        todo = [block]
        while todo:
            t = todo.pop(0)
            todo = [*(t.children or []), *todo]
            found = ["".join(m) for m in _HTML_LINK_RE.findall(t.content)] if t.type in ("html_inline", "html_block") else []
            for target in [t.attrGet("href"), t.attrGet("src"), *found]:
                if target is not None:
                    out.append((block.map[0] + 1 if block.map else 0, str(target)))
    return out


def _name(shape: Shape, level: int) -> str:
    """The name of a heading of this level or above, in lower case without its number. One without a name ends no section, so
    nothing written after it goes unchecked."""
    return re.sub(r"^[\d.\s]+", "", shape.title).strip().lower() if 0 < shape.level <= level else ""


def sections(text: str, level: int = 2) -> dict[str, str]:
    """Heading name -> body without comments, for one heading level. Of several sections with one name, the last is kept."""
    found: dict[str, list[str]] = {}
    body: list[str] = []
    for line in scan(text):
        if name := _name(line.shape, level):
            body = [""]
            if line.shape.level == level:
                found[name] = body
        else:
            body.append(line.seen)
    return {name: "\n".join(lines) for name, lines in found.items()}


def placed(text: str) -> list[tuple[Line, str]]:
    """(line, name of the level-2 section it is in) without comments and headings of level 1 and 2. Unlike sections(), it
    keeps every section of a repeated name."""
    rows: list[tuple[Line, str]] = []
    name = ""
    for line in scan(text):
        if line.kind != "comment":
            if found := _name(line.shape, 2):
                name = found if line.shape.level == 2 else ""
            else:
                rows.append((line, name))
    return rows


def outline(text: str) -> list[tuple[str, bool, str]]:
    """(line, inside a code fence, section) of `placed`."""
    return [(x.seen, bool(x.kind), name) for x, name in placed(text)]


def rows(text: str) -> list[Shape]:
    """The rows of all tables, without their lines of dashes."""
    return [x.shape for x in scan(text) if x.shape.cells and not x.shape.rule]


def summary(text: str) -> str | None:
    """What the quote `> **TL;DR** ...` says, or None without one."""
    said: list[str] | None = None
    for x in scan(text):
        line = re.sub(r"^\s{0,3}>\s?", "", x.seen)
        if said is not None:
            if not x.shape.quote:
                break
            said.append(line)
        elif x.shape.quote and (m := re.match(r"\s*\**(?:TL;DR|Summary)\**:?\**[ \t]*(.*)", line, re.IGNORECASE)):
            said = [m[1]]
    return None if said is None else "\n".join(said)

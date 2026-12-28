"""Design document lint (HLD, LLD) and ADR checks."""

from __future__ import annotations

import re

from .files import guarded, path_named
from .markdown import OPEN_BLOCK, outline, sections, strip_comments, unclosed
from .util import TABLE_RULE_RE, Report, find_section, has_content, read, table_cells
from .workspace import Change

HLD_REQUIRED = {
    "full": ["problem", "goals", "non-goals", "success", "solution overview", "alternatives", "risks"],
    "lite": ["problem", "goals", "solution overview"],
}


LLD_REQUIRED = {
    "full": ["architecture", "data model", "interfaces", "error handling", "cross-cutting",
             "technology", "alternatives", "test strategy", "implementation phases", "file boundary", "risks"],
    "lite": ["architecture", "interfaces", "test strategy", "file boundary"],
}
PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME|XXX)\b|<[a-z][a-z \-]*>")
WORD_BUDGET = {"hld.md": 2500, "lld.md": 6000}


def lint_doc(change: Change, name: str, required: list[str]) -> Report:
    rep = Report()
    f = change.p(name)
    if not f.is_file():
        rep.err(name, "missing")
        return rep
    text = read(f)
    secs = sections(text, 2)
    for key in required:
        body = find_section(secs, key)
        if body is None:
            rep.err(name, f"missing section containing '{key}'")
        elif not has_content(body):
            rep.err(name, f"section '{key}' is empty (write 'N/A - <reason>' if it does not apply)")
    if unclosed(text):
        rep.err(name, f"line {unclosed(text)}: {OPEN_BLOCK}")
    for i, line in enumerate(strip_comments(text).splitlines(), 1):
        if PLACEHOLDER_RE.search(re.sub(r"`[^`]*`", "", line)):
            rep.warn(name, f"line {i} looks like an unresolved placeholder: {line.strip()[:80]}")
    words = len(strip_comments(text).split())
    budget = WORD_BUDGET.get(name)
    if budget and words > budget:
        rep.warn(name, f"{words} words (budget {budget}); people must be able to read this - cut or move detail to appendices")
    if not re.search(r"^>\s*\**(TL;DR|Summary)", text, re.MULTILINE | re.IGNORECASE):
        rep.warn(name, "no '> **TL;DR**' summary block near the top")
    oq = find_section(secs, "open question")
    if oq and re.search(r"^\s*[-*]\s+\[ \]", oq, re.MULTILINE):
        rep.warn(name, "has unchecked open questions")
    return rep


LINK_RE = re.compile(r"\[([^\[\]]+)\]\([^()\s]*\)")
BOLD_RE = re.compile(r"(?<![\w/*])\*\*(?=[^\s*/])(.+?)(?<![\s/])\*\*(?![\w/*])")
ACTION_RE = re.compile(r"^(?:creates?|created|modif(?:y|ies|ied)|deletes?|deleted|removes?|removed|updates?|updated|"
                       r"changes?|changed|adds?|added|renames?|renamed|moves?|moved|edits?|edited|new)(?:\s*:\s*|\s+)"
                       r"|^[CMD]\s*:\s*", re.IGNORECASE)
LABEL_RE = re.compile(r"^([A-Za-z][\w /()'-]*):\s+(?=\S)")
PATH_RE = re.compile(r"`([^`]+)`|([^\s`]+)")
NEXT_RE = re.compile(r"\s*(?:,\s*(?:and\s+)?|;|&|\+(?=\s)|->|\u2192|/(?=\s))\s*|\s+and\s+|\s+(?=`)")
NOTE_RE = re.compile(r"\s+\([^()]*\)\s*$")
DESCRIPTION_RE = re.compile(r"\s+[-#\u2013\u2014]+\s+|\s*:\s+")
FILE_RE = re.compile(r"`[^`]*[./][^`]*`|(?<![\w.])(?!(?:e\.g|i\.e)\b)[\w/-]*\w\.[A-Za-z]\w{0,9}\b")
# a subheading, group or introduction that lists files which are not to be changed
NOT_CHANGED = (r"\b(?:not|never|don't|won't)\s+(?:to\s+)?(?:be\s+)?(?:touch|chang|modif|edit|affect|includ|part\b|in\b|for\b)|"
               r"\bun(?:touched|changed|modified|edited|affected)\b|\bno changes?\b|\bout[ -]of[ -]\w+|\boff[ -]limits\b|"
               r"\b(?:exclud|ignor|forbid)\w*|\bread[ -]only\b|\breferences?\b|\bcontext\b|\bas (?:is|they are|it is)\b|"
               r"\b(?:leave|left) alone\b|\bexcept\w*\W*$")
NOT_CHANGED_RE = re.compile(NOT_CHANGED, re.IGNORECASE)
# the label of one entry can also say so in these ways: 'Based on: `x`'
OTHER_FILE_RE = re.compile(NOT_CHANGED + r"|\b(?:no|not|never|none|except|leave|see|uses?|used by|related|depends|based|mirrors|"
                           r"consumers?|callers?)\b", re.IGNORECASE)
# a note that says only that the file is left alone; 'never logs the token' or 'unchanged public API' describe a change
LEFT_ALONE_RE = re.compile(r"^\W*(?:(?:it|this|is|are|stays?|kept|must|should|will|remains?|left|to|file|reused|used|only),?\s+)*"
                           r"(?:not\s+(?:to\s+)?(?:be\s+)?(?:touched|changed|modified|edited|affected|in scope)|"
                           r"(?:do not|don't|never)\s+(?:touch|change|modify|edit)(?:\s+(?:it|this file|this))?|"
                           r"un(?:touched|changed|modified|edited|affected)|no (?:changes?|edits?)|out of scope|alone|"
                           r"as(?: it)?[ -]is|(?:for )?(?:reference|context)(?: only)?)"
                           r"\s*(?:$|[.;,()\u2013\u2014]|-\s|(?:here|(?:by|in) this change)\b)", re.IGNORECASE)
CMD_RE = re.compile(r"\W*C\s*/\s*M\s*/\s*D\W*", re.IGNORECASE)
CHANGE_RE = re.compile(r"[*_`(]*(?:[CMDR]\b|creat|modif|delet|remov|updat|chang|add|new\b|renam|mov|edit)", re.IGNORECASE)
BOLD_LINE_RE = re.compile(r"(?:\*\*|__)[^*_`]+(?:\*\*|__):?")
NO_PATH = {"", "-", "none", "n/a", "na"}


def list_entry(text: str, judge: bool = True) -> tuple[list[str], str]:
    """(paths a list entry opens with, why it cannot be read or ""). Form: [label:] path [(note)] {, path [(note)]}
    [- description]. A path the description mentions is not part of the list. `judge`: refuse a file that the entry
    says is not changed."""
    text = BOLD_RE.sub(r"\1", LINK_RE.sub(r"\1", re.sub(r"<br ?/?>", ", ", " ".join(text.split())))).strip()
    text = ACTION_RE.sub("", text)
    m = LABEL_RE.match(text)
    if m and not re.search(r"\s-\s", m.group(1)):
        if judge and OTHER_FILE_RE.search(m.group(1)):
            return [], "lists a file that is not changed"
        if not re.search(r"\.\w", m.group(1)):
            rest = ACTION_RE.sub("", text[m.end():])
            if re.match(r"`|[^\s`]*[./]\w", rest):
                text = rest
            elif not re.search(r"\s", rest):   # 'Build: Makefile' or 'Dockerfile: base'?
                return [], "does not show which word is the file"
    out: list[str] = []
    pos = 0
    while True:
        m = PATH_RE.match(text, pos)
        if not m:
            break
        path, end = m.group(1), m.end()
        if path is None:
            path = m.group(2).rstrip(",;:")
            end = m.start() + len(path)
            path = path.rstrip(".") if path != "." else ""
            rest = text[end:]
            if re.match(r"\s+`", rest):   # 'uses `x`': a word before the path, not a list
                break
            bare = not re.search(r"[./]", path)
            if not re.search(r"\w|\*", path) or (bare and rest.strip(" .") and not (
                    NEXT_RE.match(rest) or DESCRIPTION_RE.match(rest) or re.match(r"\s+\(", rest))):
                break
        elif re.search(r"\w\([^/]*\)$", path):   # `foo()` is code, not a file
            break
        out.append(path)
        pos = end
        note = re.match(r"\s+\(([^()]*)\)", text[pos:])
        if note:
            if judge and LEFT_ALONE_RE.match(note.group(1)):
                return [], "lists a file that is not changed"
            pos += note.end()
        sep = NEXT_RE.match(text, pos)
        if sep and not DESCRIPTION_RE.match(text, pos):
            pos = sep.end()
            continue
        gap = re.match(r"\s+(?=[^\s`]*[./][^\s`]*\w)", text[pos:])
        if not gap or not FILE_RE.match(text, pos + gap.end()):
            break
        pos += gap.end()
    if not out:
        return [], "does not open with a file path"
    rest = text[pos:]
    d = DESCRIPTION_RE.search(rest)
    if FILE_RE.search(rest[:d.start()] if d else rest):
        return [], "names another file in running text"
    if judge and (LEFT_ALONE_RE.match(rest) or (d and LEFT_ALONE_RE.match(rest[d.end():]))):
        return [], "lists a file that is not changed"
    return out, ""


def tidy_path(path: str) -> str:
    path = path.strip().strip("`'\"").rstrip(".").strip()
    while path.startswith("./"):
        path = path[2:]
    return path


def read_boundary(change: Change) -> tuple[list[str], list[tuple[str, str]]]:
    """(paths in the LLD's File Boundary, [(entry that cannot be read, why)]).

    A table's Path (or File) column, list entries, or, when there is neither, lines of prose in the same form.
    Prose beside a table or list explains it, and may name files that are not to be touched."""
    f = change.p("lld.md")
    lines = [(ln, fenced) for ln, fenced, name in outline(read(f)) if "file boundary" in name] if f.is_file() else []
    entries: list[tuple[str, bool]] = []   # (text, nested under an entry that names a path)
    prose: list[str] = []
    bad: list[tuple[str, str]] = []
    column: int | None = None           # path column of the last table
    action: int | None = None           # its C/M/D column
    parent: int | None = None           # indent of the last entry that names a path
    intro = ""                             # the last line of prose, which may introduce a table or list
    joining = paragraph = False
    def introduced() -> None:
        if (intro.rstrip("*_ ").endswith(":") or BOLD_LINE_RE.fullmatch(intro)) and NOT_CHANGED_RE.search(intro):
            bad.append((intro, "lists files that are not changed"))
    for k, (ln, fenced) in enumerate(lines):
        st = ln.strip()
        rule = k + 1 < len(lines) and TABLE_RULE_RE.fullmatch(lines[k + 1][0].strip()) and "|" in lines[k + 1][0]
        m = re.match(r"^(\s*)(?:[-*+]|\d+[.)])\s+(.*)$", ln)
        if not st:
            joining = paragraph = False
            continue
        if fenced:
            if not re.match(r"(?:[-*+]\s+)?[`~]{3,}", st):
                introduced()
                entries.append((st, False))
            joining, intro = False, ""
        elif st.startswith("|"):
            introduced()
            joining, intro = False, ""
            cells = table_cells(st)
            if rule or (column is None and not entries and any(re.fullmatch(r"\W*(?:paths?|files?)\W*", x, re.IGNORECASE) for x in cells)):
                exact = [n for n, x in enumerate(cells) if re.fullmatch(r"\W*(?:file )?(?:paths?|files?|file ?names?)\W*", x, re.IGNORECASE)]
                near = [n for n, x in enumerate(cells) if re.search(r"\b(?:paths?|files?)\b", x, re.IGNORECASE)]
                column = (exact or near or [0])[0]
                action = next((n for n, x in enumerate(cells) if CMD_RE.fullmatch(x)), None)
                if NOT_CHANGED_RE.search(cells[column]):
                    bad.append((st, "lists files that are not changed"))
            elif not TABLE_RULE_RE.fullmatch(st) and any(cells):
                at = column or 0
                what = cells[action] if action is not None and action < len(cells) else ""
                if not CHANGE_RE.match(what) and (what or any(LEFT_ALONE_RE.match(x) for n, x in enumerate(cells) if n != at)):
                    bad.append((st, "lists a file that is not changed"))
                else:
                    entries.append((cells[at] if at < len(cells) else "", False))
        elif m:
            introduced()
            intro = ""
            indent = len(m.group(1).expandtabs(4))
            nested = parent is not None and indent > parent
            entries.append((m.group(2).strip(), nested))
            if not nested:
                parent = indent if list_entry(m.group(2))[0] and not m.group(2).rstrip("*_ ").endswith(":") else None
            joining = True
        elif st.startswith("#") or BOLD_LINE_RE.fullmatch(st):
            joining = paragraph = False
            intro = ""
            if NOT_CHANGED_RE.search(st):
                bad.append((st, "lists files that are not changed"))
        elif joining or (entries and ln[0].isspace()):
            entries[-1] = (entries[-1][0] + " " + st, entries[-1][1])
        else:
            intro = st
            if paragraph:
                prose[-1] += " " + st
            else:
                prose.append(st)
            paragraph = True
    if not entries and not bad:
        entries = [(x, False) for x in prose]
    out: list[str] = []
    for text, nested in entries:
        label = text.rstrip("*_ ")
        if label.endswith(":") and not re.search(r"[./]\w", label):   # a group: 'Backend:'
            if NOT_CHANGED_RE.search(label):
                bad.append((text, "lists files that are not changed"))
            continue
        found, why = list_entry(text)
        if not why:
            out += found
        elif not nested or "not changed" in why:   # any other text under a path is a note about it
            bad.append((text or "(empty)", why))
    return [x for x in map(tidy_path, out) if x.lower() not in NO_PATH], bad


def boundary_paths(change: Change) -> list[str]:
    return read_boundary(change)[0]


def check_boundary_paths(change: Change) -> Report:
    """The File Boundary is what the plan and the sprint are held to, so it must name files, not folders."""
    rep = Report()
    f = change.p("lld.md")
    if not guarded(change) or change.state.get("docs_only") or not f.is_file():
        return rep
    if not has_content(find_section(sections(read(f), 2), "file boundary") or ""):
        return rep   # missing or empty: lint_doc reports it
    if unclosed(read(f)):
        rep.err("lld.md", "a code fence or comment is never closed, so the File Boundary cannot be read reliably")
    paths, unread = read_boundary(change)
    for text, why in unread:
        rep.err("lld.md", f"cannot read the File Boundary entry '{text[:80]}': it {why}; write '`path` - note', and "
                f"list only files the change creates, modifies or deletes")
    if not paths and not unread:
        rep.err("lld.md", "File Boundary names no file; list every file the change creates, modifies or deletes")
    for p in paths:
        on_disk = change.ws.project / p
        folder = on_disk.is_dir() and not on_disk.is_symlink() and not (on_disk / ".git").exists()   # git tracks a
        if p.endswith("/") or p.split("/")[-1] in ("*", "**") or folder:       # link or a submodule as one entry
            rep.err("lld.md", f"File Boundary names the folder '{p}', which would allow any file in it; list exact "
                    f"files (a pattern such as '{p.rstrip('/*') or 'gen'}/*.gen.go' only for generated output)")
    return rep


def outside_boundary(change: Change, paths: list[str]) -> list[str]:
    """Task paths the approved File Boundary does not contain."""
    allowed = boundary_paths(change)
    return [p for p in paths if NOTE_RE.sub("", p).lower() not in NO_PATH and not path_named(p, allowed)]


def check_adrs(change: Change) -> Report:
    rep = Report()
    nums = set()
    for f in change.adrs():
        where = change.rel(f)
        m = re.match(r"^(\d{4})-[a-z0-9-]+\.md$", f.name)
        if not m:
            rep.err(where, "ADR file name must be NNNN-kebab-title.md")
        elif m.group(1) in nums:
            rep.err(where, f"duplicate ADR number {m.group(1)}")
        else:
            nums.add(m.group(1))
        text = read(f)
        if not re.search(r"^\s*[-*]?\s*\**Status\**\s*:\s*\**\s*(Proposed|Accepted|Superseded|Deprecated|Rejected)", text, re.MULTILINE | re.IGNORECASE):
            rep.err(where, "needs 'Status: Proposed|Accepted|Superseded|Deprecated|Rejected'")
        if unclosed(text):
            rep.err(where, f"line {unclosed(text)}: {OPEN_BLOCK}")
        secs = sections(text, 2)
        for key in ("context", "options", "decision", "consequences"):
            body = find_section(secs, key)
            if body is None or not has_content(body):
                rep.err(where, f"missing or empty section containing '{key}'")
        opts = find_section(secs, "options")
        if opts is not None and len(re.findall(r"^###\s+", opts, re.MULTILINE)) < 2:
            rep.err(where, "'Options Considered' needs at least two '### Option' subsections")
    return rep

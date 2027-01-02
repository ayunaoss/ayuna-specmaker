"""The specmaker block in AGENTS.md and CLAUDE.md."""

from __future__ import annotations

import re

from ..model.workspace import Workspace

START = "<!-- specmaker:start -->"
END = "<!-- specmaker:end -->"
BLOCK = START + """
## Spec-driven workflow (specmaker)

This project uses Ayuna specmaker. Its workspace is `{root}/`, and its design is in `docs/design/`.

- Run `specmaker next` at the start, after any break or summary of the conversation, and at each
  phase change. Load the `specmaker` skill before you answer questions about `{root}/` or
  `docs/design/`, or change anything there.
- Before changing behaviour, check whether a page in `docs/design/` covers it. If one does,
  the change goes through specmaker.
- Never edit `{root}/changes/*/change.json` or `approvals/` by hand, and never run `specmaker sign`
  for a person.
- If you were started as a fresh-context reviewer with an instruction file, ignore this block and
  follow only that file.
""" + END
FOUND_RE = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)


def block(ws: Workspace) -> str:
    root = ws.root.relative_to(ws.project).as_posix()
    if not ws.linked:
        return BLOCK.format(root=root)
    text = BLOCK.replace("its design is in `docs/design/`.", "the design that it builds is in\n`{root}/design/`, a copy from the project `{design}`: only the script writes it.")
    return text.replace("`docs/design/`", "`{root}/design/`").replace("the change goes through specmaker.", "the change goes through specmaker, in the project `{design}`.").format(
        root=root, design=ws.design_project)


def problem(text: str) -> str:
    """Why the block can't be told from the rest of the file, or ""."""
    if text.count(START) > 1 or text.count(END) > 1 or len(FOUND_RE.findall(text)) != text.count(START) or text.count(START) != text.count(END):
        return f"has a start or an end of the specmaker block without the other, or two blocks ({START})"
    return ""


def written(text: str) -> str | None:
    """The block that is in the file, or None."""
    m = FOUND_RE.search(text)
    return m[0].replace("\r\n", "\n") if m else None


def with_block(text: str, new: str) -> str:
    """The text as it is in the file, with its own line endings, and with the block. Nothing else in it changes."""
    end = "\r\n" if 2 * text.count("\r\n") > text.count("\n") else "\n"
    new = new.replace("\n", end)
    if written(text) is not None:
        return FOUND_RE.sub(lambda _: new, text)
    if not text:
        return new + end
    return text + (end if text.endswith("\n") else 2 * end) + new + end


def without_block(text: str) -> str:
    """The text as it was before the block came, with one empty line less where the block stood."""
    before, after = text[:text.index(START)], text[text.index(END) + len(END):]
    after = re.sub(r"\A\r?\n", "", after)
    if not after or re.match(r"\r?\n", after):
        before = re.sub(r"(\A|\n)\r?\n\Z", r"\1", before)
    return before + after

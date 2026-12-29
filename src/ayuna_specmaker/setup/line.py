"""The version line that project.md records, such as 1.0, and the tools that `init` set up (design 11.4)."""

from __future__ import annotations

import json
import re

from ..approvals.statement import LINE
from ..model.master import has_master
from ..model.workspace import Workspace, project_setting, setting_line
from ..util import STATE_FILE, VERSION, die, read

TOOLS = ("claude", "opencode", "codex", "antigravity")
NAMES = {"claude": "Claude Code", "opencode": "OpenCode", "codex": "Codex", "antigravity": "Antigravity"}
OLDER = ("this workspace is in the format of specmaker 0.x, and there is no upgrade tool. Finish on 0.5.x, then start fresh: "
         "https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/from-0.5.md has the steps. Nothing was changed")
ANY_LINE = ("doctor", "guide", "approvers", "init", "update", "uninstall")       # they look at the line themselves, or don't need it
READERS = ("status", "audit")                                                    # they read the projects of an older line too


def recorded_line(ws: Workspace) -> str | None:
    said = project_setting(ws, "Version line") or ""
    return said if re.fullmatch(r"\d+\.\d+", said) else None


def recorded_tools(ws: Workspace) -> list[str]:
    said = re.split(r"[,\s]+", (project_setting(ws, "Tools") or "").lower())
    return [t for t in TOOLS if t in said]


def number(line: str) -> tuple[int, ...]:
    return tuple(map(int, line.split(".")))


def older_workspace(ws: Workspace) -> bool:
    """Is it one of 0.x? Those record no line, and have no master design."""
    if (ws.root / "specs").is_dir() or (ws.root / "system.md").is_file():
        return True
    for f in [*ws.changes.glob(f"*/{STATE_FILE}"), *ws.archive.glob(f"*/{STATE_FILE}")]:
        try:
            state = json.loads(read(f))
        except ValueError:
            continue
        if isinstance(state, dict) and "format" not in state:
            return True
    line = recorded_line(ws)
    return (ws.root / "project.md").is_file() and (line is not None and number(line) < (1, 0) or line is None and not has_master(ws))


def install(line: str) -> str:
    return f'uv tool install "ayuna-specmaker=={line}.*"'


def wrong_line(ws: Workspace) -> str:
    """Why this program must not write here, or ""."""
    line = recorded_line(ws)
    if line == LINE:
        return ""
    if line is None:
        return "project.md records no version line. A person runs `specmaker update`, which adds it"
    said = f"this project is on the version line {line}, and this is specmaker {VERSION} of line {LINE}. Install the right one: `{install(line)}`"
    return said if number(line) > number(LINE) else said + ". Or a person moves the project to the new line with `specmaker update`"


def check_line(command: str, root: str | None) -> None:
    """Stop a command that must not work on a project of another line."""
    if command in ANY_LINE:
        return
    ws = Workspace.locate(root)
    if not (ws.root / "project.md").is_file():
        return
    try:
        line = recorded_line(ws)
    except UnicodeDecodeError:
        if command == "audit":
            return                  # it names every file that is no text
        die("project.md is not UTF-8 text")
    if command in READERS and (line is None or number(line) <= number(LINE)):
        return
    if why := OLDER if older_workspace(ws) else wrong_line(ws):
        die(why)


def record(text: str, tools: list[str]) -> str:
    """project.md with this line and these tools."""
    for label, value in (("Version line", LINE), ("Tools", ", ".join(tools))):
        entry = f"- {label}: {value}".rstrip()
        # a line inside a comment is no setting, so only the first one outside counts
        spans = [m.span() for m in re.finditer(r"<!--.*?-->", text, re.DOTALL)]

        def first(pattern: str, text: str = text, spans: list = spans) -> re.Match | None:
            return next((m for m in re.finditer(pattern, text) if not any(a <= m.start() < b for a, b in spans)), None)

        hit = first(setting_line(label))
        if hit:
            text = text[:hit.start()] + entry + text[hit.end():]
        elif m := first(r"(?m)^## Specmaker[ \t]*(?:\n|\Z)(?:[ \t]*\n)*(?:[-*] .*(?:\n|\Z))*"):
            head, rest = m[0].rstrip(), text[m.end():].lstrip("\n")
            text = text[:m.start()] + head + ("\n" if "\n" in head else "\n\n") + entry + "\n" + (f"\n{rest}" if rest else "")
        else:
            text = text.rstrip() + f"\n\n## Specmaker\n\n{entry}\n"
    return text

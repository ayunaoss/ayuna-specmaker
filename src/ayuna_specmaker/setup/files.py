"""The files that `init`, `update` and `uninstall` write into a project: which change each needs, and why (design 11.4).
Nothing is written here before a person saw it, except what `init` creates new."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from ..model.workspace import Workspace
from ..util import read
from .block import block, problem, with_block, without_block, written
from .edits import Edit, Plan, inside, like, nearest, raw, removable, usable
from .rules import OPENCODE_SCHEMA, antigravity_lines, claude_settings, codex_rules, opencode_settings, shape_problem

SKILL = Path(__file__).resolve().parents[1] / "skill/SKILL.md"
SKILL_AT, LINK_AT = ".agents/skills/specmaker/SKILL.md", ".claude/skills/specmaker"
CODEX_AT, CLAUDE_AT, OPENCODE_AT = ".codex/rules/specmaker.rules", ".claude/settings.json", "opencode.json"


def plan_files(ws: Workspace, tools: list[str], mode: str) -> Plan:
    """What brings the files of these tools up to date."""
    plan = Plan([], [], [])
    if not tools:
        return plan
    _whole(plan, ws, SKILL_AT, read(SKILL), "the skill")
    if "claude" in tools:
        _link(plan, ws)
    for f in instruction_files(ws, tools):
        _block(plan, ws, f, block(ws))
    if "claude" in tools:
        _settings(plan, ws, "claude", CLAUDE_AT, mode)
    if "opencode" in tools:
        _settings(plan, ws, "opencode", OPENCODE_AT, mode)
    if "codex" in tools:
        _whole(plan, ws, CODEX_AT, codex_rules(mode), "command rules of Codex", settings=True)
    if "antigravity" in tools:
        plan.notes.extend(antigravity_lines(mode))
    return plan


def plan_removal(ws: Workspace, tools: list[str]) -> Plan:
    """What takes everything out again, whichever tools are recorded."""
    plan = Plan([], [], [])
    link = ws.project / LINK_AT
    if _same_folder(ws) or not inside(plan, ws, _entry(link)):
        pass                            # one skill for all, which is removed below, or not ours
    elif link.is_symlink():
        if removable(plan, ws, link):
            plan.edits.append(Edit(link, None, "the link to the skill", theirs=os.readlink(link) != _link_to(ws)))
    elif (link / "SKILL.md").is_file() and usable(plan, ws, link / "SKILL.md") and removable(plan, ws, link / "SKILL.md"):
        plan.edits.append(Edit(link / "SKILL.md", None, "the skill", theirs=read(link / "SKILL.md") != read(SKILL)))
    known = {SKILL_AT: ({read(SKILL)}, "the skill"), CODEX_AT: ({codex_rules(m) for m in ("signed", "unsigned")}, "command rules of Codex")}
    for at, (texts, what) in known.items():
        f = ws.project / at
        if inside(plan, ws, f) and f.is_file() and usable(plan, ws, f) and removable(plan, ws, f):
            plan.edits.append(Edit(f, None, what, theirs=read(f) not in texts))
    for f in instruction_files(ws, ["claude"]):
        _block(plan, ws, f, None)
    _settings(plan, ws, "claude", CLAUDE_AT, None)
    _settings(plan, ws, "opencode", OPENCODE_AT, None)
    if "antigravity" in tools or not tools:
        plan.notes.append("Antigravity: if you added rules with `specmaker` to your own settings, take them out: "
                          "~/.gemini/antigravity-cli/settings.json, or the settings screen of the app")
    return plan


def instruction_files(ws: Workspace, tools: list[str]) -> list[Path]:
    """AGENTS.md, and CLAUDE.md when it exists, because Claude Code reads AGENTS.md only without one."""
    agents, claude = ws.project / "AGENTS.md", ws.project / "CLAUDE.md"
    both = "claude" in tools and os.path.isfile(claude) and os.path.realpath(claude) != os.path.realpath(agents)
    return [agents, claude] if both else [agents]


def _same_folder(ws: Workspace) -> bool:
    """Someone linked the whole folder of Claude Code's skills to the common one, so there is nothing to link."""
    mine, common = (ws.project / LINK_AT).parent, (ws.project / SKILL_AT).parent.parent
    return os.path.realpath(mine) == os.path.realpath(common)


def _entry(link: Path) -> Path:
    """What must be reachable: the folder that holds the link, or the copy that stands in its place."""
    return link.parent if os.path.islink(link) else link / "SKILL.md"


def _link_to(ws: Workspace) -> str:
    """From where the link really stands: `.claude` or its skills folder may be links themselves."""
    return Path(os.path.relpath((ws.project.resolve() / SKILL_AT).parent, (ws.project / LINK_AT).parent.resolve())).as_posix()


def _whole(plan: Plan, ws: Workspace, at: str, want: str, what: str, settings: bool = False) -> None:
    f = ws.project / at
    if not usable(plan, ws, f):
        return
    if not f.is_file() or read(f) != want:
        plan.edits.append(Edit(f, want, what, theirs=f.is_file(), settings=settings))


def _link(plan: Plan, ws: Workspace) -> None:
    f = ws.project / LINK_AT
    if _same_folder(ws) or not inside(plan, ws, _entry(f)):
        return
    over, to = nearest(f), _link_to(ws)
    if not over.is_dir() or not os.access(over, os.W_OK | os.X_OK):
        plan.leave(f"{LINK_AT} can't be made, because {over.relative_to(ws.project).as_posix()} is no folder that can be written: correct that and run this again")
    elif f.is_symlink():
        if os.readlink(f) != to:
            plan.edits.append(Edit(f, "", "the link to the skill, for Claude Code", theirs=True, link=to, copy=read(SKILL)))
    elif not os.path.lexists(f):
        plan.edits.append(Edit(f, "", "the link to the skill, for Claude Code", link=to, copy=read(SKILL)))
    elif f.is_dir() and os.access(f, os.R_OK) and [x.name for x in f.iterdir()] == ["SKILL.md"]:       # where no link can be made
        _whole(plan, ws, f"{LINK_AT}/SKILL.md", read(SKILL), "the skill, for Claude Code")
    else:
        plan.leave(f"{LINK_AT} holds another copy of the skill or files of yours: move it away and run this again")


def _block(plan: Plan, ws: Workspace, f: Path, want: str | None) -> None:
    name = f.relative_to(ws.project).as_posix()
    if want is None and not os.path.lexists(f) or not usable(plan, ws, f):
        return
    text = raw(f)
    if why := problem(text):
        plan.leave(f"{name} {why}: repair it by hand and run this again")
        return
    there = written(text)
    if want is None:
        if there is not None:
            left = without_block(text)          # an empty file that a link leads to stays, and so does the link
            if left or f.is_symlink() or removable(plan, ws, f):
                plan.edits.append(Edit(f, left if left or f.is_symlink() else None, "the specmaker block", theirs=there != block(ws)))
    elif there != want:
        plan.edits.append(Edit(f, with_block(text, want), "the specmaker block", theirs=there is not None))


def _settings(plan: Plan, ws: Workspace, tool: str, at: str, mode: str | None) -> None:
    f = ws.project / at
    name = {"claude": "Claude Code", "opencode": "OpenCode"}[tool]
    if tool == "opencode" and os.path.lexists(ws.project / "opencode.jsonc"):
        said = (ws.project / "opencode.jsonc").read_bytes().decode("utf-8", "replace") if os.access(ws.project / "opencode.jsonc", os.R_OK) and (ws.project / "opencode.jsonc").is_file() else ""
        if mode or "specmaker" in said:
            plan.notes.extend(_by_hand(tool, "opencode.jsonc may hold comments, which a program would lose", mode))
        if not f.is_file():
            return
        if mode:
            return
    if not (os.path.lexists(f) or mode) or not usable(plan, ws, f):
        return
    text, why, old = read(f) if f.is_file() else "", "", {}
    try:
        old = json.loads(text) if text.strip() else {}
        why = shape_problem(tool, old)
    except ValueError:
        why = "it is no plain JSON"
    if why:
        if mode or "specmaker" in text:
            plan.notes.extend(_by_hand(tool, f"{at} was left alone: {why}", mode))
        return
    change = claude_settings if tool == "claude" else opencode_settings
    new = change(old, mode)
    if new == old:
        return
    empty = not mode and new in ({}, {"$schema": OPENCODE_SCHEMA})
    if empty and not removable(plan, ws, f):
        return
    plan.edits.append(Edit(f, None if empty else like(_dump(new, text), raw(f)), f"command rules of {name}", settings=True))


def _dump(data: dict[str, Any], like: str) -> str:
    """JSON with the indentation that the file has."""
    first = next((ln for ln in like.splitlines()[1:] if ln.strip()), "  ")
    lead = first[:len(first) - len(first.lstrip())] or "  "
    return json.dumps(data, indent="\t" if lead[0] == "\t" else len(lead), ensure_ascii=False) + "\n"


def _by_hand(tool: str, why: str, mode: str | None) -> list[str]:
    if not mode:
        return [f"{why}. Take out its rules with `specmaker` by hand"]
    rules = claude_settings({}, mode) if tool == "claude" else {"permissions": opencode_settings({}, mode)["permissions"]}
    return [f"{why}. Add these rules by hand" + (", as the last ones" if tool == "opencode" else "") + ":",
            *("  " + ln for ln in json.dumps(rules, indent=2).splitlines())]

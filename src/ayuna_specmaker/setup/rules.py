"""Which commands an agent may run, in the format of each tool (design 11.4, read in their documentation on 2026-12-29).
The rules match command text: they prevent accidents. The signing key is the control."""

from __future__ import annotations

import json
from typing import Any

from .line import NAMES

DENY = ("sign", "approvers add", "init", "update", "uninstall")
ASK = ("gates",)
ALLOW = ("new", "next", "check", "set", "phase", "ask", "amend", "cr", "impact", "sprint-start", "attempt", "ledger", "trace", "export", "archive", "complete",
         "design", "roadmap", "guide", "status", "audit", "doctor", "approvers list", "approvers check")
# `approvers end` has no rule, so the tool asks as it does for any other command
WORDS = {"claude": ("deny", "ask", "allow"), "opencode": ("deny", "ask", "allow"), "codex": ("forbidden", "prompt", "allow"),
         "antigravity": ("deny", "ask", "allow")}
OPENCODE_SCHEMA = "https://opencode.ai/config.json"


def effects(tool: str, mode: str) -> dict[str, str]:
    """command -> what the tool does with it, in the tool's own words."""
    no, ask, yes = WORDS[tool]
    out = {**dict.fromkeys(DENY, no), **dict.fromkeys(ASK, ask), **dict.fromkeys(ALLOW, yes)}
    if mode == "unsigned":
        out["sign"] = ask
    return out


def claude_settings(old: dict[str, Any], mode: str | None) -> dict[str, Any]:
    """The settings with our rules, or without them when `mode` is None. Everything else stays as it is and where it is."""
    want = effects("claude", mode) if mode else {}
    new, ours = dict(old), {f"Bash(specmaker {c} *)": c for c in effects("claude", "signed")}
    lists: dict[str, Any] = dict(new.get("permissions") or {})
    for name in WORDS["claude"]:
        was = lists.get(name, [])
        now = [x for x in was if not (isinstance(x, str) and x in ours) or want.get(ours[x]) == name]
        now += [x for x, c in ours.items() if want.get(c) == name and x not in now]
        if now or (name in lists and not was):
            lists[name] = now
        else:
            lists.pop(name, None)
    if lists or old.get("permissions") == {}:
        new["permissions"] = lists
    else:
        new.pop("permissions", None)
    return new


def opencode_settings(old: dict[str, Any], mode: str | None) -> dict[str, Any]:
    """The same for OpenCode, where the last rule that matches decides, so ours come last."""
    want = effects("opencode", mode) if mode else {}
    ours = {f"specmaker {c} *" for c in effects("opencode", "signed")}
    rest = [x for x in old.get("permissions", []) if not (isinstance(x, dict) and x.get("action") == "shell" and x.get("resource") in ours)]
    rules = rest + [{"action": "shell", "resource": f"specmaker {c} *", "effect": e} for c, e in want.items()]
    new = dict(old) if old else {"$schema": OPENCODE_SCHEMA}
    if rules or (old.get("permissions") == []):
        new["permissions"] = rules
    else:
        new.pop("permissions", None)
    return new


def shape_problem(tool: str, data: object) -> str:
    """Why the settings can't be changed by a program, or ""."""
    if not isinstance(data, dict):
        return "it holds no JSON object"
    said = data.get("permissions")
    if said is None:
        return ""
    if tool == "opencode":
        return "" if isinstance(said, list) else "its `permissions` is no list, as an older OpenCode has it"
    good = isinstance(said, dict) and all(isinstance(said.get(x, []), list) for x in WORDS["claude"])
    return "" if good else "its `permissions` has another form"


def codex_rules(mode: str) -> str:
    out = ["# Written by `specmaker init` and `specmaker update`. Codex reads it in trusted projects.", ""]
    for c, e in effects("codex", mode).items():
        words = ", ".join(f'"{w}"' for w in ("specmaker", *c.split()))
        why = ', justification="A person runs this command"' if e == "forbidden" else ""
        out.append(f'prefix_rule(pattern=[{words}], decision="{e}"{why})')
    return "\n".join(out) + "\n"


def antigravity_lines(mode: str) -> list[str]:
    """What the user adds by hand, because Antigravity keeps it in their own settings."""
    lists: dict[str, list[str]] = {x: [] for x in WORDS["antigravity"]}
    for c, e in effects("antigravity", mode).items():
        lists[e].append(f"command(specmaker {c})")
    return [("Antigravity: its rules are in your own settings, not in the project. For the CLI add this to ~/.gemini/antigravity-cli/settings.json; "
            "in the app, use its settings screen:"), *("  " + ln for ln in json.dumps({"permissions": lists}, indent=2).splitlines())]


def sandbox_lines(tools: list[str]) -> list[str]:
    """What a tool's sandbox must allow. Specmaker needs no network, and writes only in the project."""
    said = {
        "claude": "start `claude` once in this folder and accept that you trust it, on each computer: until then it ignores the rules that allow "
                  "commands, also in runs without a person. With its sandbox on, commands can write only in the project, which "
                  "is enough. If you deny reads, allow ~/.config/specmaker and the folder that `uv tool dir` prints (sandbox.filesystem.allowRead)",
        "opencode": "it has no sandbox; nothing to allow",
        "codex": "its sandbox keeps .git read-only, so it asks before each commit. Trust the project, or its rules file isn't read",
        "antigravity": "its sandbox hides ~/.config, so signatures can't be checked there: allow reading ~/.config/specmaker and the folder that "
                       "`uv tool dir` prints",
    }
    return ["What each tool and its sandbox need from you (taken from their documentation and our trials):", *(f"  {NAMES[t]}: {said[t]}" for t in tools)] if tools else []

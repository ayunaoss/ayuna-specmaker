"""Copies of specmaker's skills that `init` and `update` don't manage, and that an agent may load instead."""

from __future__ import annotations

import os
from pathlib import Path

from .files import LINK_AT, SKILL, SKILL_AT

NAMES = ("specmaker", "specmaker-ideate", "specmaker-propose", "specmaker-accredit", "specmaker-scrum", "specmaker-sprint", "specmaker-retro")


def old_copies(project: Path) -> list[str]:
    """The skill folders of 0.x: installed with `npx skills`, `install.sh` or as a plugin, in the project or for this user."""
    home = Path.home()
    cfg = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    plain = [project / ".opencode/skills", project / ".agents/skills", project / ".claude/skills",
             project / ".agent/skills", cfg / "opencode/skills", home / ".agents/skills", home / ".claude/skills",
             home / ".gemini/config/skills", home / ".gemini/antigravity/skills",
             home / ".gemini/antigravity-cli/skills", home / ".gemini/skills", home / ".codex/skills"]
    globs = [(project / ".agents/plugins", "*/skills"), (home / ".gemini/config/plugins", "*/skills"),
             (Path(os.environ.get("CLAUDE_CODE_PLUGIN_CACHE_DIR") or home / ".claude/plugins") / "cache", "*/specmaker/*/skills"),
             (home / ".codex/plugins/cache", "*/specmaker/*/skills")]
    ours = {project / SKILL_AT, project / LINK_AT / "SKILL.md"}
    out = []
    for d in dict.fromkeys([*plain, *(d for base, pattern in globs if os.path.isdir(base) for d in sorted(base.glob(pattern)))]):
        found = [n for n in NAMES if (f := d / n / "SKILL.md") not in ours and os.path.isfile(f) and os.access(f, os.R_OK)
                 and f.read_bytes().replace(b"\r\n", b"\n") != SKILL.read_bytes()]
        if found:
            out.append(f"{d}: {', '.join(found)}")
    return out

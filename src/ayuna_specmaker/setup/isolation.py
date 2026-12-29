"""Whether a reviewer starts without this conversation: the probe, and what it found."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from ..model.workspace import Workspace
from ..util import read

INSTRUCTION_FILES = ["AGENTS.md", "CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md"]
CANARY_RE = re.compile(r"\bSMK-[0-9a-f]{16}\b")


def probe_state_file(project: Path) -> Path:
    """Outside the repository, so a reviewer reading files cannot find the canary (only its hash is kept)."""
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "specmaker"
    return base / f"probe-{hashlib.sha256(str(project).encode()).hexdigest()[:16]}.json"


def probe_answer_file(ws: Workspace) -> Path:
    return (ws.root if ws.root.is_dir() else ws.project) / ".isolation-probe.md"


def isolation_rows(ws: Workspace) -> list[tuple[str, str, str]]:
    seen = [n for n in INSTRUCTION_FILES if (ws.project / n).is_file()]
    rows = [("PASS", "isolation", "no project instruction files for reviewers to inherit") if not seen else
            ("WARN", "isolation", "reviewers may inherit " + ", ".join(seen) + ": expect 'partial' isolation")]
    sf = probe_state_file(ws.project)
    last = json.loads(read(sf)) if sf.is_file() else {}
    if last.get("result"):
        status = {"full": "PASS", "partial": "WARN"}.get(last["result"], "FAIL")
        rows.append((status, "isolation", f"last probe {last['at']}: {last['result']}"))
    else:
        rows.append(("WARN", "isolation", "no probe recorded: `doctor --isolation start`, then run the printed probe"))
    return rows

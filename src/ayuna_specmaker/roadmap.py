"""The optional roadmap: milestones that group changes.

Optional specmaker/roadmap.md: milestones, in order, that group changes (see references/roadmap.md).
Planning only: nothing is gated on it. It is edited directly and reviewed, like the map's settings.
"""

from __future__ import annotations

import json
import re

from .markdown import OPEN_BLOCK, scan, strip_comments, unclosed
from .system.map import COMP_NAME_RE, NONE_VALUES
from .util import CHANGE_ID_RE, STATE_FILE, Report, read
from .workspace import Workspace

ROADMAP_FILE = "roadmap.md"
MILESTONE_LOOSE_RE = re.compile(r"^#{1,6}\s+\**Milestone\**\s*:", re.IGNORECASE)
MILESTONE_RE = re.compile(r"^##\s+Milestone:\s*`?([^`]*?)`?\s*$")
MILESTONE_FIELD_RE = re.compile(r"^[-*]\s+\**(Goal|Changes)\**\s*:\s*(.*?)\s*$", re.IGNORECASE)


# one or two words then a colon, as a field would be; a URL ('See https://...') is prose
FIELD_LIKE_RE = re.compile(r"^[-*]\s+\**([A-Za-z]+(?: [A-Za-z]+)?)\**\s*:(?!//)")
ARCHIVE_DIR_RE = re.compile(r"\d{4}-\d{2}-\d{2}-(.+)")


class Milestone:
    def __init__(self, name: str, line_no: int) -> None:
        self.name = name
        self.line_no = line_no
        self.fields: dict[str, str] = {}

    @property
    def goal(self) -> str:
        return strip_comments(self.fields.get("goal", "")).strip()

    @property
    def changes(self) -> list[str]:
        v = strip_comments(self.fields.get("changes", "")).strip()
        if v.lower() in NONE_VALUES:
            return []
        return [x.strip(" `") for x in v.split(",") if x.strip(" `")]


def parse_roadmap(text: str) -> tuple[list[Milestone], Report]:
    """Milestone blocks: '## Milestone: <name>' followed by '- Goal:' and '- Changes:' bullets.
    Other headings and prose are allowed; field-like bullets that are not fields are errors."""
    rep = Report()
    out: list[Milestone] = []
    cur: Milestone | None = None
    field = ""
    for i, _, kind, _, line in scan(text):
        if kind:
            continue
        if MILESTONE_LOOSE_RE.match(line):
            if not line.startswith("## "):
                rep.err(f"line {i}", f"'{line.strip()[:60]}' must read '## Milestone: <name>' (level-2 heading), "
                        f"or the milestone is not read")
                cur, field = None, ""
                continue
            m = MILESTONE_RE.match(line)
            cur, field = Milestone(m.group(1).strip() if m else "", i), ""
            out.append(cur)
            continue
        if re.match(r"^#{1,6}\s", line):
            if cur and re.match(r"^#{3,6}\s", line):
                rep.err(f"line {i}", f"heading '{line.strip()[:60]}' inside milestone '{cur.name}' would be "
                        f"hidden from checks; use '- Goal:' and '- Changes:' bullets")
            cur, field = None, ""
            continue
        if not cur:
            continue
        m = MILESTONE_FIELD_RE.match(line)
        if m:
            field = m.group(1).lower()
            if field in cur.fields:
                rep.err(f"line {i}", f"milestone '{cur.name}' sets '{m.group(1)}' twice")
            cur.fields[field] = m.group(2)
            continue
        nested = re.match(r"^\s+[-*]\s+(.*?)\s*$", line)
        if field and nested:
            # '- Changes:' with one '  - <id>' per line, as the system map lists Gates and Contracts
            sep = ", " if field == "changes" and strip_comments(cur.fields[field]).strip() else " "
            cur.fields[field] += sep + nested.group(1)
            continue
        if field and line.strip() and re.match(r"^\s+\S", line):
            cur.fields[field] += " " + line.strip()  # a wrapped field value
            continue
        field = ""
        m = FIELD_LIKE_RE.match(line)
        if m:
            rep.err(f"line {i}", f"'{m.group(1).strip()}' in milestone '{cur.name}' is not a milestone field "
                    f"(Goal, Changes)")
    if never := unclosed(text):
        rep.err(f"line {never}", OPEN_BLOCK)
    return out, rep


def archived_ids(ws: Workspace) -> dict[str, str]:
    """Change id -> archive folder name of its latest archived change. The id comes from change.json
    (a folder may have been renamed); an unreadable one falls back to the YYYY-MM-DD-<id> folder name."""
    out: dict[str, str] = {}
    if ws.archive.is_dir():
        for d in sorted(ws.archive.iterdir()):
            if not (d / STATE_FILE).is_file():
                continue
            try:
                cid = json.loads(read(d / STATE_FILE)).get("id")
            except (OSError, ValueError, AttributeError):
                cid = None
            m = ARCHIVE_DIR_RE.fullmatch(d.name)
            cid = cid if isinstance(cid, str) and cid else (m.group(1) if m else None)
            if cid:
                out[cid] = d.name
    return out


def living_roadmap(ws: Workspace) -> tuple[list[Milestone], Report]:
    if not (ws.root / ROADMAP_FILE).is_file():
        return [], Report()
    return parse_roadmap(read(ws.root / ROADMAP_FILE))


def roadmap_progress(ws: Workspace, ms: list[Milestone]) -> list[dict]:
    """Per milestone: its changes with their state (planned | active | archived), done and current flags.
    An active change wins over an archived one with the same id."""
    if not ms:
        return []
    active = {cid: ws.change(cid).phase for cid in ws.change_ids()}
    archived = archived_ids(ws)
    out: list[dict] = []
    current_seen = False
    for m in ms:
        rows = []
        for cid in m.changes:
            if cid in active:
                rows.append({"id": cid, "state": "active", "phase": active[cid]})
            elif cid in archived:
                rows.append({"id": cid, "state": "archived", "folder": archived[cid]})
            else:
                rows.append({"id": cid, "state": "planned"})
        n = sum(r["state"] == "archived" for r in rows)
        done = bool(rows) and n == len(rows)
        current = not done and not current_seen
        current_seen = current_seen or current
        out.append({"name": m.name, "goal": m.goal, "changes": rows, "archived": n, "total": len(rows),
                    "done": done, "current": current})
    return out


def check_roadmap(ws: Workspace) -> Report:
    """Lint roadmap.md: structure, names, change ids, one milestone per change; warn about
    work that runs ahead of an open milestone and active changes in no milestone."""
    ms, rep = living_roadmap(ws)
    where = ROADMAP_FILE
    names: dict[str, int] = {}
    owner: dict[str, str] = {}
    for m in ms:
        here = f"{where} line {m.line_no}"
        if not COMP_NAME_RE.fullmatch(m.name):
            rep.err(here, f"milestone name '{m.name}' must be kebab-case (m1-identity)")
        elif m.name in names:
            rep.err(here, f"milestone '{m.name}' is also defined on line {names[m.name]}")
        names.setdefault(m.name, m.line_no)
        if not m.goal or m.goal.lower() in NONE_VALUES:
            rep.err(here, f"milestone '{m.name}' needs a '- Goal: ...' line")
        if not m.changes:
            rep.warn(here, f"milestone '{m.name}' lists no changes yet, so it is never done")
        for cid in m.changes:
            if not CHANGE_ID_RE.fullmatch(cid) or len(cid) > 64:
                rep.err(here, f"'{cid}' in milestone '{m.name}' is not a change id (kebab-case, at most 64 chars)")
            elif owner.get(cid) == m.name:
                rep.err(here, f"change '{cid}' is listed twice in milestone '{m.name}'")
            elif cid in owner:
                rep.err(here, f"change '{cid}' is listed in milestone '{owner[cid]}' and in '{m.name}'; "
                        f"keep it in one")
            else:
                owner[cid] = m.name
    if not ms and (ws.root / ROADMAP_FILE).is_file():
        rep.warn(where, "no '## Milestone: <name>' blocks found")
    progress = roadmap_progress(ws, ms)
    archived = archived_ids(ws)
    for k, p in enumerate(progress):
        for r in p["changes"]:
            if r["state"] == "active" and r["id"] in archived:
                rep.warn(where, f"change '{r['id']}' is active and an archived change ({archived[r['id']]}) used the "
                         f"same id; the roadmap counts the active one")
            if r["state"] != "active":
                continue
            for e in progress[:k]:
                if not e["done"]:
                    still = [x["id"] + (" planned" if x["state"] == "planned" else f" {x.get('phase', '')}")
                             for x in e["changes"] if x["state"] != "archived"] or ["no changes listed"]
                    rep.warn(where, f"change '{r['id']}' ({p['name']}) is active while earlier milestone "
                             f"'{e['name']}' is open ({', '.join(still)}); if work there was dropped, "
                             f"remove it from roadmap.md")
                    break
    if ms:
        for cid in ws.change_ids():
            if cid not in owner:
                rep.warn(where, f"active change '{cid}' is in no milestone")
    return rep


def milestone_of(progress: list[dict], cid: str) -> dict | None:
    return next((p for p in progress if any(r["id"] == cid for r in p["changes"])), None)

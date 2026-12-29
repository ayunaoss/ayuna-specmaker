"""The backlog: stories, tasks and the sprint plan, as they are written."""

from __future__ import annotations

import re

from ..files import SCENARIO_ID_RE
from ..markdown import OPEN_BLOCK, scan, strip_comments, unclosed
from ..sizing import POINTS_SIZE, SIZE_POINTS
from ..util import ID_RE, Report
from .named import split_names

EPIC_RE = re.compile(r"^##\s+(E\d+)\s*[-:—–]\s*(.+?)\s*$")
FEAT_RE = re.compile(r"^###\s+(F\d+)\s*[-:—–]\s*(.+?)\s*$")
STORY_RE = re.compile(r"^####\s+(S\d+)\s*[-:—–]\s*(.+?)\s*$")
TASK_RE = re.compile(r"^\s*[-*]\s+\[([ xX~])\]\s+(T(\d+)\.(\d+))\b\s*(.*)$")
FIELD_RE = re.compile(r"^\s*[-*]\s+\*\*(Points|Priority|Depends|Covers|Removes|Type|Repairs|Size|Design)\*\*\s*:\s*(.*)$", re.IGNORECASE)
H2_RE = re.compile(r"^##\s+")


class Story:
    def __init__(self, sid: str, title: str, line: int, epic: str | None, feature: str | None) -> None:
        self.id = sid
        self.title = title
        self.line = line
        self.epic = epic
        self.feature = feature
        self.fields: dict[str, str] = {}
        self.tasks: list[tuple[str, bool, str, int]] = []  # (id, done, text, line)

    @property
    def covers(self) -> list[str]:
        return SCENARIO_ID_RE.findall(self.fields.get("covers", ""))

    @property
    def removes(self) -> list[str]:
        return re.findall(r"\b(" + ID_RE + r")\b(?!\.\d)", self.fields.get("removes", ""))

    @property
    def repairs(self) -> list[str]:
        """Scenarios that are broken today, and work from this story on."""
        return SCENARIO_ID_RE.findall(self.fields.get("repairs", ""))

    @property
    def size(self) -> str:
        """The stated size, or the one its points stand for."""
        size, pts = self.fields.get("size", "").upper(), self.fields.get("points", "")
        return size if size in SIZE_POINTS else POINTS_SIZE.get(int(pts), "") if pts.isdigit() else ""

    @property
    def points(self) -> int:
        """The stated points, or the ones its size stands for."""
        pts = self.fields.get("points", "")
        return int(pts) if pts.isdigit() else SIZE_POINTS.get(self.size, 0)

    @property
    def depends(self) -> list[str]:
        return re.findall(r"\bS\d+\b", self.fields.get("depends", ""))

    @property
    def design(self) -> list[str]:
        """The parts of the design it builds; `next` prints them."""
        return split_names(self.fields.get("design", ""))

    @property
    def wont(self) -> bool:
        return self.fields.get("priority", "").lower() in ("won't", "wont")

    @property
    def done(self) -> bool:
        return bool(self.tasks) and all(t[1] for t in self.tasks)


class Backlog:
    def __init__(self) -> None:
        self.epics: dict[str, str] = {}
        self.features: dict[str, tuple[str, str | None]] = {}
        self.stories: dict[str, Story] = {}
        self.plan: dict[int, list[str]] = {}
        self.plan_goals: dict[int, str] = {}


class _Reader:
    """Reads the file line by line, and knows the epic, feature and story it is in."""

    def __init__(self) -> None:
        self.rep, self.b = Report(), Backlog()
        self.epic: str | None = None
        self.feat: str | None = None
        self.story: Story | None = None
        self.in_plan = False
        self.task_ids: set[str] = set()

    def line(self, i: int, line: str) -> None:
        if re.match(r"^##\s+Sprint Plan\b", line, re.IGNORECASE):
            self.in_plan, self.story = True, None
        elif self.in_plan and not H2_RE.match(line):
            self._plan_row(i, line)
        else:
            self.in_plan = False
            if not self._heading(i, line) and self.story:
                self._in_story(i, line, self.story)

    def _plan_row(self, i: int, line: str) -> None:
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else []
        if not cells or not re.fullmatch(r"\d+", cells[0]):
            return
        n = int(cells[0])
        if n in self.b.plan:
            self.rep.err(f"line {i}", f"sprint {n} listed twice in the Sprint Plan")
        found = [ids for c in cells[1:] if (ids := re.findall(r"\bS\d+\b", c))]
        self.b.plan[n] = found[-1] if found else []
        self.b.plan_goals[n] = cells[1] if len(cells) > 1 else ""

    def _heading(self, i: int, line: str) -> bool:
        b = self.b
        if m := EPIC_RE.match(line):
            self.epic, self.feat, self.story = m.group(1), None, None
            if self.epic in b.epics:
                self.rep.err(f"line {i}", f"duplicate epic {self.epic}")
            b.epics[self.epic] = m.group(2)
        elif m := FEAT_RE.match(line):
            self.feat, self.story = m.group(1), None
            if self.feat in b.features:
                self.rep.err(f"line {i}", f"duplicate feature {self.feat}")
            b.features[self.feat] = (m.group(2), self.epic)
        elif m := STORY_RE.match(line):
            sid = m.group(1)
            if sid in b.stories:
                self.rep.err(f"line {i}", f"duplicate story {sid}")
            b.stories[sid] = self.story = Story(sid, m.group(2), i, self.epic, self.feat)
        elif H2_RE.match(line) or re.match(r"^###\s", line):
            self.story = None
        else:
            return False
        return True

    def _in_story(self, i: int, line: str, story: Story) -> None:
        if m := FIELD_RE.match(line):
            story.fields[m.group(1).lower()] = strip_comments(m.group(2)).strip()
        elif m := TASK_RE.match(line):
            tid = m.group(2)
            if tid in self.task_ids:
                self.rep.err(f"line {i}", f"duplicate task {tid}")
            self.task_ids.add(tid)
            if f"S{m.group(3)}" != story.id:
                self.rep.err(f"line {i}", f"task {tid} sits under story {story.id}; number it T{story.id[1:]}.n")
            story.tasks.append((tid, m.group(1).lower() == "x", strip_comments(m.group(5)).strip(), i))


def parse_backlog(text: str) -> tuple[Backlog, Report]:
    reader = _Reader()
    for i, _, kind, _, line in scan(text):
        if not kind:
            reader.line(i, line)
    if never := unclosed(text):
        reader.rep.err(f"line {never}", OPEN_BLOCK)
    return reader.b, reader.rep

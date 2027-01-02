"""The backlog: stories, tasks and the sprint plan, as they are written."""

from __future__ import annotations

import re

from ..files import SCENARIO_ID_RE
from ..markdown import OPEN_BLOCK, scan, strip_comments, unclosed
from ..shape import Shape
from ..sizing import POINTS_SIZE, SIZE_POINTS
from ..util import ID_RE, Report
from .named import split_names

NAMED_RE = re.compile(r"([EFS])(\d+)\s*[-:—–]\s*(.+)")
LEVELS = {2: "E", 3: "F", 4: "S"}            # of an epic, a feature and a story
TASK_RE = re.compile(r"\[([ xX~])\]\s+(T(\d+)\.(\d+))\b\s*(.*)")
FIELD_RE = re.compile(r"\*\*(Points|Priority|Depends|Covers|Removes|Type|Repairs|Size|Design)\*\*\s*:\s*(.*)", re.IGNORECASE)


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

    def line(self, i: int, x: Shape) -> None:
        if x.level == 2 and re.match(r"Sprint Plan\b", x.title, re.IGNORECASE):
            self.in_plan, self.story = True, None
        elif self.in_plan and x.level != 2:
            self._plan_row(i, x.cells)
        else:
            self.in_plan = False
            if not self._heading(i, x) and self.story:
                self._in_story(i, x.entry, self.story)

    def _plan_row(self, i: int, cells: tuple[str, ...]) -> None:
        if not cells or not re.fullmatch(r"\d+", cells[0]):
            return
        n = int(cells[0])
        if n in self.b.plan:
            self.rep.err(f"line {i}", f"sprint {n} listed twice in the Sprint Plan")
        found = [ids for c in cells[1:] if (ids := re.findall(r"\bS\d+\b", c))]
        self.b.plan[n] = found[-1] if found else []
        self.b.plan_goals[n] = cells[1] if len(cells) > 1 else ""

    def _heading(self, i: int, x: Shape) -> bool:
        b, m = self.b, NAMED_RE.fullmatch(x.title)
        kind, name, title = (m[1], m[1] + m[2], m[3]) if m and m[1] == LEVELS.get(x.level) else ("", "", "")
        if kind == "E":
            self.epic, self.feat, self.story = name, None, None
            if name in b.epics:
                self.rep.err(f"line {i}", f"duplicate epic {name}")
            b.epics[name] = title
        elif kind == "F":
            self.feat, self.story = name, None
            if name in b.features:
                self.rep.err(f"line {i}", f"duplicate feature {name}")
            b.features[name] = (title, self.epic)
        elif kind == "S":
            if name in b.stories:
                self.rep.err(f"line {i}", f"duplicate story {name}")
            b.stories[name] = self.story = Story(name, title, i, self.epic, self.feat)
        elif x.level in (2, 3):
            self.story = None
        else:
            return False
        return True

    def _in_story(self, i: int, entry: str, story: Story) -> None:
        if m := FIELD_RE.fullmatch(entry):
            story.fields[m.group(1).lower()] = strip_comments(m.group(2)).strip()
        elif m := TASK_RE.fullmatch(entry):
            tid = m.group(2)
            if tid in self.task_ids:
                self.rep.err(f"line {i}", f"duplicate task {tid}")
            self.task_ids.add(tid)
            if f"S{m.group(3)}" != story.id:
                self.rep.err(f"line {i}", f"task {tid} sits under story {story.id}; number it T{story.id[1:]}.n")
            story.tasks.append((tid, m.group(1).lower() == "x", strip_comments(m.group(5)).strip(), i))


def parse_backlog(text: str) -> tuple[Backlog, Report]:
    reader = _Reader()
    for x in scan(text):
        if not x.kind:
            reader.line(x.no, x.shape)
    if never := unclosed(text):
        reader.rep.err(f"line {never}", OPEN_BLOCK)
    return reader.b, reader.rep

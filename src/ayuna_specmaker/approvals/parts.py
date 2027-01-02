"""What the parts of a statement hold, one for each kind of decision (design 6.3)."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from ..model.state import Code, Commit, Name, Places, Point, Rework, Row, Strict


class Settings(Strict):
    track: str
    kind: str
    preset: str
    mode: Literal["signed", "unsigned"]
    skip_specs: bool
    appetite: int


class Grown(Strict):
    """The ledger so far. Later it may only grow."""

    size: int
    sha256: str


class Accepted(Strict):
    type: Literal["weaker", "gap", "finding", "unchanged", "security", "early-code"]
    name: str
    reason: str


class Revision(Strict):
    """The signed design of a component. Its number is counted, because two branches could both take the next one."""

    fingerprint: str
    new: bool                           # the component itself is new


class Implements(Strict):
    """The design of a component that a `build` change builds."""

    revision: int
    fingerprint: str
    at: dict[str, list[str]]            # implementation, or the Path -> the `design` changes it comes from, and those whose rework is done

    @property
    def designs(self) -> set[str]:
        return {x for ids in self.at.values() for x in ids}


class DesignPart(Strict):
    """What approving a design covers. On lite, the signature of the sprint holds it too."""

    amendments: int                     # how many there were: an older approval can't pass for the current one
    reviewed: list[str]                 # fingerprints of the reviewed versions; the last one is approved
    lock: dict[str, str]
    base: dict[str, str]
    requirements: dict[str, str]
    plan: str | None
    sprints: dict[str, list[str]]
    sizes: dict[str, str]
    gates: list[str]                    # the lines of the quality gates
    impact: str                         # the ledger entry in which the user confirmed section 2
    row: Row | None                     # its own row of the roadmap
    early: Code
    changed: list[str]                  # what is new since the last signature: design, plan, appetite
    wording_only: bool = False
    revisions: dict[str, Revision] = Field(default_factory=dict)             # the components whose design it changes
    rework: list[Rework] = Field(default_factory=list)           # the answered table of section 2
    implements: dict[str, Implements] = Field(default_factory=dict)          # a `build` change: component -> what it builds
    replaced: str | None = None         # the fingerprint of replaced.json: the text of docs/design/ that this design takes the place of
    builds: list[str] = Field(default_factory=list)              # the components that the tasks of the plan change
    places: Places = Field(default_factory=dict)                 # the named implementations of each component that has them
    items: dict[str, str] = Field(default_factory=dict)          # each decision, block and contract, and what the stories name -> fingerprint


class LinkedPart(Strict):
    """Which state of a design in another repository this project works from, and the revisions that the change builds."""

    project: Name                       # this project's name in the design
    design: Commit                      # the root commit of the design's repository
    commit: Commit                      # its commit that the copy of the design was made from
    components: dict[str, int]          # component -> the revision that is built


class RoadmapPart(Strict):
    """What a signature changes in the roadmap. A drop holds its row as it is."""

    rows: dict[str, Row | None]         # feature -> its row; None: taken out
    goals: dict[str, str | None]        # milestone -> its goal; None: taken out
    milestones: list[str]               # all of them, in order
    order: list[str]                    # all features, in the order the script worked out
    total: int                          # sprints of the whole roadmap
    before: int                         # the same before this signature


class Departure(Strict):
    """An accepted difference between the code and section 8, which the master shows once the change is archived."""

    page: str
    key: str
    text: str


class SprintPart(Strict):
    n: int
    run: int
    began: Point
    stories: list[str]
    deviations: list[str]
    code_read: list[str]
    requirements: dict[str, str]        # those that its stories cover, with their fingerprints
    scenarios: dict[str, str]           # scenario -> outcome of its tests
    checks: dict[str, str]              # what must keep working -> outcome of its tests
    answer: str | None = None           # a spike: the fingerprint of its Answer section
    departures: list[Departure]         # all that are still open, also from earlier sprints
    early: Code
    items: dict[str, dict[str, str]] = Field(default_factory=dict)           # story -> the parts of the design it names -> fingerprint


class RequestPart(Strict):
    ids: list[str]
    outcome: Literal["reject", "defer", "backlog", "amend"]
    cls: int | None
    pre_lock: bool


class RewindPart(Strict):
    to: str
    sprint: int | None
    request: str | None
    backup: str
    began: Point | None


class ModePart(Strict):
    origin: str
    to: str

"""What change.json may hold (design 6.3, 11.5). It is a convenience copy: where a statement says otherwise, the
statement wins. Strict: no type is converted and no unknown field is accepted, so a hand edit doesn't go unseen."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

FORMAT = 1
Kind = Literal["code", "design", "build", "docs", "roadmap", "spike"]
CODE = ("code", "build")                # the kinds that change product code
DESIGNS = ("code", "design")            # those that decide how components are made
NO_PLAN = ("docs", "design")            # signed once, without a plan
Commit = Annotated[str, Field(pattern=r"^[0-9a-f]{40,64}$")]
Name = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
Sprint = Annotated[str, Field(pattern=r"^[1-9]\d*$")]       # JSON has only text as the name of a field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, validate_default=True)


class Kept(Strict):
    """The content of a file as Git keeps it. A submodule has the ID of its commit and no SHA-256."""

    mode: Literal["100644", "100755", "120000", "160000"]
    id: str
    sha256: str | None = None


Code = dict[str, Kept | None]           # None: the file is deleted


class Point(Strict):
    """A starting point (design 8.1)."""

    commit: str
    on_main: bool
    sprint_on_main: bool | None = None
    ahead: Code = {}


class Began(Strict):
    commit: str
    on_main: bool


class Event(Strict):
    at: str
    event: str
    detail: str = ""


class Row(Strict):
    """A feature of the roadmap, as a person signed it."""

    milestone: str
    gives: str
    priority: str
    needs: list[str]
    because: str
    risk: str
    sprints: int


class Rework(Strict):
    """A row of the table in section 2: what a change of the design means for one place where a component is built."""

    component: str
    where: str                          # its Path, the name of an implementation, `change <id>` for one that is being built, or a story such as S2
    because: str
    outcome: Literal["rework", "not affected"]
    why: str
    here: bool = False                  # this change does it: its plan has tasks there
    settles: list[str] = []             # changes whose open rework this row answers
    unbuilt: bool = False               # nothing of it is built there yet: the script wrote the row, and nobody was asked
    design: str | None = None           # `change <id>`: the fingerprint of the design that it has to amend


Places = dict[str, dict[str, bool]]     # component with named implementations -> each of them -> does the plan change it


def left_at(name: str, rows: list[Rework], places: Places) -> list[str]:
    """Where a design has to be built that its own change doesn't build: the implementations that need rework by its table; without a
    row, or with none that needs it, all of them. "" stands for the one place of a component without named implementations."""
    mine = [r for r in rows if r.component == name and r.where in places.get(name, {})]
    return [r.where for r in mine if r.outcome == "rework"] or [r.where for r in mine] or list(places.get(name, {})) or [""]


def same_place(left: str, done: str, places: dict[str, bool]) -> bool:
    """Does work that was done in `done` answer what was left in `left`? Also when that place is gone. `places`: those of the component when
    it was done."""
    return left == done or left not in places


class Approval(Strict):
    """The design in force: approved with a signature, or agreed in chat on the lite track."""

    status: Literal["approved", "agreed"]
    by: str                             # a display name; "" for an agreement in chat
    at: str
    source: str                         # its statement, or the ledger entry of the agreement
    lock: dict[str, str]                # design file -> fingerprint
    base: dict[str, str]                # block of the master that it changes -> fingerprint
    requirements: dict[str, str]        # requirement -> fingerprint
    plan: str | None                    # fingerprint of the backlog without its ticks; None for a docs change
    appetite: int
    row: Row | None = None              # its row of the roadmap
    early: Code = {}                    # code that was there before
    rework: list[Rework] = []           # the answered table of section 2
    items: dict[str, str] = {}          # each decision, block and contract, and what the stories name -> fingerprint
    places: Places = {}


class Failure(Strict):
    at: str
    what: str


class Work(Strict):
    """What the stop rule counts for one story, for `gates` or for `verifier`."""

    started: str | None = None
    failed: list[Failure] = []
    stopped: str | None = None
    resumed: int | None = None
    waited: float | int | None = None
    waiting: Failure | None = None
    in_a_row: dict[str, int] = {}
    counted: list[str] = []             # reports of the verifier that count as a failed attempt already


class Run(Strict):
    """One run of a sprint."""

    status: Literal["active", "interrupted", "signed-off", "reopened", "rewound"]
    run: int
    started: str
    stories: list[str]
    sizes: dict[str, str] = {}
    base_sha: str
    began: Point
    work: dict[str, Work] = {}
    early: Code = {}                    # accepted when it started
    carried: list[str] = []             # its own files from before it was interrupted
    by: str | None = None
    at: str | None = None
    statement: str | None = None
    reopened_at: str | None = None
    reopen_scenarios: list[str] = []
    rewound_at: str | None = None
    backup: str | None = None


class SprintState(Run):
    history: list[Run] = []


class Decision(Strict):
    outcome: Literal["reject", "defer", "backlog", "amend"]
    reason: str
    cls: int | None
    pre_lock: bool
    by: str
    at: str
    statement: str


class Request(Strict):
    title: str
    requested_by: str
    reason: str
    blocker: bool
    received: str
    phase: str
    sprint: str | None
    status: Literal["parked", "rejected", "deferred", "backlog", "amend", "applying", "applied"]
    decision: Decision | None = None


class Amendment(Strict):
    at: str
    origin: str                         # the phase it left
    to: str
    reason: str
    requests: list[str] = []
    requirements: dict[str, str]        # as they were before
    permits: list[str] = []             # statements that allowed it


class Rewound(Strict):
    to: str
    sprint: int | None
    by: str
    at: str
    backup: str
    statement: str


class Dropped(Strict):
    reason: str
    by: str
    at: str
    statement: str


class Seen(Strict):
    fail: list[str]
    findings: list[str]
    weaker: list[str]
    corrected: bool


class State(Strict):
    format: Literal[1]
    id: str
    title: str
    track: Literal["full", "lite"]
    kind: Kind
    preset: Literal["quick", "standard", "deep"] | None = None
    mode: Literal["signed", "unsigned"]
    phase: Literal["ideate", "propose", "accredit", "scrum", "sprint", "retro", "archived"]
    created: str
    change_uid: str
    specmaker: str
    epic: str | None = None
    attempt_of: str | None = None
    skip_specs: bool = False
    appetite: int
    ideate_first: bool = False
    ideate_done: bool = False
    start: Began | None = None          # where the code stood at `new`
    point: Point | None = None          # the starting point in force
    first_commit: str | None = None     # the first starting point: what a person reads starts there
    approval: Approval | None = None
    sprints: dict[Sprint, SprintState] = {}
    requests: dict[str, Request] = {}
    amendments: list[Amendment] = []
    rewinds: list[Rewound] = []
    accepted_code: Code = {}            # accepted after the last signature, at retro or archive
    dropped: Dropped | None = None
    seen: dict[str, Seen] = {}          # report -> what counted against the work when the script first read it
    rounds: dict[str, str] = {}         # design-rN.json -> its fingerprint
    history: list[Event] = []


def first_problem(e: ValidationError) -> str:
    p = e.errors()[0]
    return f"{'.'.join(str(x) for x in p['loc']) or 'the file'}: {p['msg']}"


def complete(state: dict) -> dict:
    """A valid state with every optional field written out, so that no reader has to allow for a missing one."""
    return State.model_validate(state).model_dump()


def check_state(state: object) -> str:
    """What is wrong with the content of change.json, or ""."""
    if not isinstance(state, dict):
        return "it must hold one JSON object"
    if "format" not in state:
        return "it is in the format of specmaker 0.x: finish that change with the version it was started with"
    try:
        State.model_validate(state)
    except ValidationError as e:
        return first_problem(e)
    return ""

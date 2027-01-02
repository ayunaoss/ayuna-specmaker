"""The statement a person signs: what it holds, and the chain of all statements of a change (design 6.3)."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Literal, NamedTuple

from pydantic import ValidationError

from ..git.compare import Signed, Start
from ..git.states import Content
from ..model.shown import FILE
from ..model.state import Code, Kept, Point, Strict, first_problem
from ..model.workspace import Change, Workspace, git
from ..util import die
from .parts import Accepted, DesignPart, Grown, LinkedPart, ModePart, RequestPart, RewindPart, RoadmapPart, Settings, SprintPart
from .signature import sig_file
from .unfinished import interrupted

LINE = "1.1"                            # the version line. Statements of one line are read by all its releases
READABLE = ("1.0", LINE)                # a statement stays as it was signed; those of 1.0 hold the same fields
NAME_RE = re.compile(r"(\d{3,})-([a-z]+)\.json")
ACTIONS = Literal["design", "sprint", "request", "rewind", "amend", "mode", "baseline", "drop"]


class Statement(Strict):
    format: Literal[1]
    line: str
    release: str
    seq: int
    prev: str | None                    # SHA-256 of the previous statement
    repo: str
    change: str
    change_uid: str
    epic: str | None
    feature: str
    settings: Settings
    ledger: Grown | None
    action: ACTIONS
    verdict: Literal["approved", "rejected"]
    wrong: Literal["design", "plan", "code"] | None = None      # what a rejection sends back
    reason: str
    what: str
    by: str                             # the approver's ID; "" in unsigned mode
    name: str
    at: str
    agents: list[str]                   # programs around the command that hint at an AI agent
    accepted: list[Accepted]
    files: dict[str, str]               # evidence that never changes later -> SHA-256
    design: DesignPart | None = None
    sprint: SprintPart | None = None
    roadmap: RoadmapPart | None = None
    request: RequestPart | None = None
    rewind: RewindPart | None = None
    amendment: int | None = None        # `ask amend`: the index of the one it allows
    mode: ModePart | None = None
    record: str | None = None           # `ask drop`: the fingerprint of the record below its header
    code: Code | None = None
    start: Point | None = None
    linked: LinkedPart | None = None    # in a project whose design is in another repository


NEEDS = {"design": ("design", "start"), "sprint": ("sprint", "code", "start"), "request": ("request",),
         "rewind": ("rewind", "code"), "amend": ("amendment",), "mode": ("mode",), "baseline": ("start",), "drop": ("code", "record")}


class Link(NamedTuple):
    """A statement in its place in the chain. `said` is None when it can't be read."""

    seq: int
    file: Path
    name: str                           # approvals/001-design.json
    sha: str
    said: Statement | None
    problem: str = ""

    @property
    def signed(self) -> bool:
        return sig_file(self.file).is_file()


def read_statement(data: bytes) -> tuple[Statement | None, str]:
    try:
        s = Statement.model_validate_json(data)
    except ValidationError as e:
        return None, first_problem(e)
    if s.line not in READABLE:
        return None, f"it belongs to version line {s.line}, and this is {LINE}"
    if lacks := [f for f in NEEDS[s.action] if getattr(s, f) is None]:
        return None, f"a statement for '{s.action}' needs {', '.join(lacks)}"
    return s, ""


def chain(c: Change) -> list[Link]:
    """All statements of a change, in order. Whether they hold is checked in verify.py."""
    return chain_in(c.dir)


def chain_in(change: Path) -> list[Link]:
    """The same for a folder that holds only the statements of a change."""
    out, folder = [], change / "approvals"
    for f in sorted(folder.iterdir()) if folder.is_dir() else []:
        m = NAME_RE.fullmatch(f.name)
        if m and f.is_file():
            data = f.read_bytes()
            said, problem = read_statement(data)
            out.append(Link(int(m.group(1)), f, f.relative_to(change).as_posix(), hashlib.sha256(data).hexdigest(), said, problem))
    return sorted(out)


def approved(c: Change, action: str = "") -> list[tuple[str, Statement]]:
    """(name, statement) of every approval, the oldest first."""
    return [(x.name, x.said) for x in chain(c) if x.said and x.said.verdict == "approved" and action in ("", x.said.action)]


def last_statement(c: Change) -> Statement | None:
    return next((x.said for x in reversed(chain(c)) if x.said), None)


def covered_by_sprint(said: list[Statement], n: int) -> dict[str, str]:
    """Requirement -> fingerprint, for the last signature of a sprint. A wording fix since then counts as signed too."""
    out: dict[str, str] = {}
    for s in said:
        if s.sprint and s.sprint.n == n:
            out = dict(s.sprint.requirements)
        elif s.design and s.design.wording_only:
            out |= {r: h for r in out if (h := s.design.requirements.get(r))}
    return out


def not_committed(c: Change) -> list[str]:
    """Statements that Git doesn't have yet. More work waits until they are committed."""
    if interrupted(c):
        die(f"a signature was interrupted before it was recorded: a person runs `sign {c.id}`, which clears it away and asks again")
    there = [str(x) for x in (c.p("approvals"), c.p(FILE)) if x.exists()]
    said = git(c.ws, "status", "--porcelain", "--untracked-files=all", "--", *there) if there else ""
    return [ln[-len(ln.strip().split(maxsplit=1)[1]):] for ln in (said or "").splitlines()]


def root_commits(ws: Workspace) -> set[str]:
    return set((git(ws, "rev-list", "--max-parents=0", "HEAD") or "").split())


def repo_identity(ws: Workspace, before: str) -> str:
    """The repository's root commit: binds statements to this repository. Merging another history adds roots, so what
    the statement before says goes on."""
    roots = root_commits(ws)
    return before if before in roots else min(roots, default="")


# ---- between statements and the comparison of Git states

def content(kept: Kept | dict | None) -> Content | None:
    k = kept.model_dump() if isinstance(kept, Kept) else kept
    return Content(k["mode"], k["id"]) if k else None


def start_of(p: Point | dict) -> Start:
    d = p.model_dump() if isinstance(p, Point) else {"ahead": {}, "sprint_on_main": None, **p}
    return Start(d["commit"], {f: content(k) for f, k in d["ahead"].items()}, d["on_main"], d["sprint_on_main"])


def point_of(s: Start) -> dict:
    return {"commit": s.commit, "on_main": s.on_main, "sprint_on_main": s.sprint_on_main,
            "ahead": {f: {"mode": x.mode, "id": x.id, "sha256": None} if x else None for f, x in sorted(s.ahead.items())}}


def signed_code(c: Change) -> list[Signed]:
    """The signatures of a change that cover code. The path says where the statement is now; archiving moves it."""
    folder = c.dir.relative_to(c.ws.project).as_posix()
    return [Signed(f"{folder}/{name}", {f: content(k) for f, k in s.code.items()}, s.at, s.action != "sprint")
            for name, s in approved(c) if s.code is not None]


def signed_work(c: Change) -> list[Signed]:
    """The signed sprints that are still in force: without those that were rewound and, after a drop, only with the
    files that stay."""
    code, out = {s.statement.rsplit("/", 1)[-1]: s for s in signed_code(c)}, list[tuple[int, Signed]]()
    for name, s in approved(c):
        if s.sprint:
            out.append((s.sprint.n, code[name.rsplit("/", 1)[-1]]))
        elif s.rewind and s.rewind.sprint:
            out = [(n, x) for n, x in out if n < s.rewind.sprint]
        elif s.action == "drop":
            out = [(n, x._replace(code={f: y for f, y in x.code.items() if f not in (s.code or {})})) for n, x in out]
    return [x for _, x in out]

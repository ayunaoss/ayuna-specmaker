"""The parts that every question to a person shares: what was asked, and what it takes to sign it (design 6.1)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError

from ..approvals.statement import ACTIONS, Accepted, Statement
from ..git.states import Repo
from ..model.state import NO_PLAN, Strict, first_problem
from ..model.workspace import Change, decided
from ..util import Report, die, read, write_text

PENDING = "pending.json"
ACCEPTS = {"design": ("weaker", "early-code"), "sprint": ("weaker", "gap", "finding", "unchanged", "security"), "drop": ("unchanged",),
           "early": ("early-code",), "agreed": ("weaker", "early-code")}


class Ask(Strict):
    """What was asked. `sign` repeats every check with it, so nothing that was checked before is taken on trust."""

    format: Literal[1] = 1
    action: ACTIONS
    at: str
    reason: str = ""
    accept: list[Accepted] = Field(default_factory=list)
    sprint: int | None = None
    wording_only: bool = False
    requests: list[str] = Field(default_factory=list)   # `request`: those to decide; `rewind`: the one it serves
    outcome: Literal["reject", "defer", "backlog", "amend"] | None = None
    cls: int | None = None
    to: str | None = None

    def names(self, kind: str) -> dict[str, str]:
        """Name -> reason, of what is accepted of one type."""
        return {a.name: a.reason for a in self.accept if a.type == kind}


def one_at_a_time(c: Change, repo: Repo) -> Report:
    """Directly on main nothing keeps the code of two changes apart, so only one is built there at a time (design 8.5)."""
    rep = Report()
    if not decided(c) and repo.on_main() and c.kind not in ("spike", *NO_PLAN):          # these build nothing, so they run beside any other
        for cid in c.ws.change_ids():
            if cid != c.id and decided(c.ws.change(cid)) and c.ws.change(cid).kind not in ("spike", *NO_PLAN):
                rep.err("main", f"'{cid}' is approved and not archived yet, and directly on main only one change is built at a time: finish it, "
                        "or work in a branch")
    return rep


def early_message(files: list[str], command: str) -> str:
    return ("this code was changed, and no signature covers it:\n    " + "\n    ".join(files[:20])
            + ("\n    ..." if len(files) > 20 else "")
            + f"\n  Revert it, or the user accepts it: `{command} --accept early-code:all \"<their words>\"`")


@dataclass
class Prepared:
    """A question after its checks: what a person sees, what the statement covers, and what follows from a yes."""

    what: str                                               # "sprint 2 of add-export"
    report: Report
    show: list[str] = field(default_factory=list)
    parts: dict = field(default_factory=dict)               # the fields of the statement that belong to this kind
    accepted: dict[str, str] = field(default_factory=dict)  # weaker items that were accepted earlier, with the go-ahead on lite
    files: list[str] = field(default_factory=list)          # evidence in the change folder that it covers
    to_read: list[tuple[str, str]] = field(default_factory=list)    # stories whose code a person must have read
    wrong: tuple[str, ...] = ()                             # what a rejection can send back
    carry_out: Callable[[Statement, str], list[str]] = lambda _s, _name: []      # what follows, as lines to print
    rejected: Callable[[Statement, str], list[str]] = lambda _s, _name: []
    needs_commit: bool = True                               # all but a rewind need the code committed
    act: Callable[[], dict] | None = None                   # a rewind changes the files before it is signed ...
    undo: Callable[[], None] = lambda: None                 # ... puts them back when the signature fails ...
    commit: Callable[[], None] | None = None                # ... and commits its statement itself
    finish: Callable[[Statement, str], list[str]] | None = None     # a drop moves the change folder, last of all


def read_accepts(pairs: list[list[str]] | None, kind: str) -> list[dict]:
    """--accept <type>:<name> "<reason>", as given on the command line."""
    out: list[dict] = []
    for what, why in pairs or []:
        of, _, name = what.partition(":")
        if of not in ACCEPTS.get(kind, ()) or not name.strip() or not why.strip():
            allowed = ", ".join(f"{t}:<name>" for t in ACCEPTS.get(kind, ())) or "nothing here"
            die(f"--accept takes {allowed}, and the reason: --accept <type>:<name> \"<reason>\" (got '{what}')")
        if not name.isprintable():
            die("--accept can't record a name with characters that aren't text: rename the file first")
        if any((x["type"], x["name"]) == (of, name.strip()) for x in out):
            die(f"--accept {what} is given twice")
        out.append({"type": of, "name": name.strip(), "reason": " ".join(why.split())})
    return out


def pending_file(c: Change) -> Path:
    return c.p(PENDING)


def write_pending(c: Change, ask: Ask) -> None:
    write_text(pending_file(c), ask.model_dump_json(indent=2) + "\n")


def read_pending(c: Change) -> Ask:
    f = pending_file(c)
    if not f.is_file():
        die(f"nothing waits for a decision on '{c.id}': the agent runs `ask {c.id} ...` first")
    try:
        return Ask.model_validate_json(read(f))
    except (ValidationError, UnicodeDecodeError) as e:
        why = first_problem(e) if isinstance(e, ValidationError) else str(e)
        die(f"{PENDING} can't be read ({why}): run `ask` again")


def odd_names(repo: Repo) -> list[str]:
    """File names that a statement can't hold, because they aren't text."""
    out = []
    for f in repo.files("HEAD"):
        try:
            f.encode("utf-8")
        except UnicodeEncodeError:
            out.append(f.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace"))
    return out

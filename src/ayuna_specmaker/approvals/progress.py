"""How far the work on each component is, from signed statements alone: those in this checkout, and those on main that it doesn't
have yet (design 4.7). With several repositories, also those that were reported or taken in from another one (design 4.10). Nobody keeps a
list of it by hand."""

from __future__ import annotations

import re
from collections.abc import Container, Iterable, Iterator
from pathlib import Path
from typing import NamedTuple

from ..git.history import blobs
from ..git.states import Repo
from ..model.archived import archived_changes
from ..model.completions import completion_folders
from ..model.state import DESIGNS, Rework, left_at, same_place
from ..model.workspace import Workspace
from ..util import digest
from .parts import DesignPart, Revision
from .statement import NAME_RE, Statement, read_statement

CHANGE_RE = re.compile(r"change\s+([a-z0-9-]+)")       # in the column Implementation: work in progress, not code that is there
STORY_RE = re.compile(r"S\d+")


class Work(NamedTuple):
    """A change whose design was signed."""

    id: str
    uid: str
    finished: bool
    dropped: bool
    kind: str
    designs: tuple[tuple[str, DesignPart], ...]         # (when, what) of each signed design, the oldest first

    @property
    def now(self) -> DesignPart:
        return self.designs[-1][1]

    @property
    def design(self) -> str:
        return digest(self.now.lock)

    @property
    def open(self) -> bool:
        return not (self.finished or self.dropped)

    @property
    def rework(self) -> list[Rework]:
        """Its rows about code that is there: not about work in progress, and not about its own stories."""
        return [r for r in self.now.rework if not CHANGE_RE.fullmatch(r.where) and not STORY_RE.fullmatch(r.where)]


Works = dict[str, Work]


Folders = list[tuple[bool, Path]]       # (is the change finished, its folder)


def _own(ws: Workspace) -> Folders:
    return [(False, ws.change(x).dir) for x in ws.change_ids()] + [(True, ws.archive / folder) for _, folder, _ in archived_changes(ws)]


def _taken_in(ws: Workspace) -> Folders:
    """What came from other repositories: the copy of the design, and what was reported as built."""
    tops = [(False, ws.copy / "changes"), (True, ws.copy / "archive")] if ws.linked else []
    return [(finished, d) for finished, top in tops if top.is_dir() for d in sorted(top.iterdir())] + [(True, d) for d in completion_folders(ws)]


def _statements(folders: Folders) -> Iterator[tuple[bool, bytes]]:
    for finished, d in folders:
        for f in sorted((d / "approvals").glob("*.json")):
            if NAME_RE.fullmatch(f.name):
                yield finished, f.read_bytes()


def _on_main(ws: Workspace, repo: Repo) -> Iterator[tuple[bool, bytes]]:
    top = ws.root.relative_to(ws.project).as_posix()
    of = re.compile(rf"{re.escape(top)}/(?:design/)?(changes|archive|completions/[^/]+)/[^/]+/approvals/([^/]+)")
    files = repo.files(repo.main())
    found = {path: m for path in files if (m := of.fullmatch(path)) and NAME_RE.fullmatch(m[2])}
    wanted = {path: m for path, m in found.items() if not (ws.project / path).is_file()}
    texts = blobs(repo, [files[path].id for path in wanted]) if wanted else {}
    for path, m in wanted.items():
        yield m[1] != "changes", texts[files[path].id]


def works(ws: Workspace, repo: Repo | None = None) -> Works:
    """Change -> its signed work. `repo`: main is read too."""
    return _works([*_statements([*_own(ws), *_taken_in(ws)]), *(_on_main(ws, repo) if repo else ())])


def works_taken_in(ws: Workspace) -> Works:
    """Only those that came from other repositories."""
    return _works(_statements(_taken_in(ws)))


def _works(statements: Iterable[tuple[bool, bytes]]) -> Works:
    said, finished = dict[str, dict[int, Statement]](), set[str]()
    for done, data in statements:
        s = read_statement(data)[0]
        if s:
            said.setdefault(s.change_uid, {}).setdefault(s.seq, s)
            finished |= {s.change_uid} if done else set()
    out = Works()
    for uid, by_number in said.items():
        mine = [s for _, s in sorted(by_number.items()) if s.verdict == "approved"]
        if designs := tuple((s.at, s.design) for s in mine if s.design):
            dropped = any(s.action == "drop" for s in mine)
            out[uid] = Work(mine[0].change, uid, uid in finished and not dropped, dropped, mine[-1].settings.kind, designs)
    return out


class Step(NamedTuple):
    """One signed design of a component."""

    number: int
    work: Work


def steps(found: Works, name: str) -> list[Step]:
    """The signed designs of a component, the oldest first. A component that was there already begins with 1. A number is counted and not
    signed, because two branches could both take the next one. Wording keeps the number, and no number is used twice."""
    signed = sorted(((at, uid, k) for uid, w in found.items() for k, (at, part) in enumerate(w.designs) if name in part.revisions))
    out, last, n = list[Step](), dict[str, Revision](), 0
    for _, uid, k in signed:
        part = found[uid].designs[k][1]
        r = part.revisions[name]
        was, last[uid] = last.get(uid), r
        if part.wording_only or (was and was.fingerprint == r.fingerprint):
            continue
        n = 1 if r.new and not n else max(n, 1) + 1
        out.append(Step(n, found[uid]))
    return out


def revisions(found: Works, names: Iterable[str]) -> dict[str, int]:
    """Component -> the number of its latest signed design. A design that was dropped is no longer in force."""
    return {name: max((s.number for s in steps(found, name) if not s.work.dropped), default=1) for name in names}


Left = dict[str, list[str]]             # change -> where the work it asks for isn't done: implementations, the Path, or "" (see `left_at`)


def is_left(places: list[str], where: str, now: Iterable[str]) -> bool:
    """Is work left in this implementation? What was left in one that is gone is left in every one that is there `now`."""
    return where in places or any(x not in now for x in places)


def _built(found: Works, name: str, design: str, where: str) -> bool:
    """Has a finished `build` change built this design of the component there?"""
    return any(w.finished and name in w.now.implements and any(design in ids and same_place(where, x, w.now.places.get(name, {}))
                                                               for x, ids in w.now.implements[name].at.items()) for w in found.values())


def to_build(found: Works, name: str) -> Left:
    """Finished `design` changes that changed this component, and where no finished change has built that, the oldest first."""
    out = Left()
    for w in _by_age(found):
        asks = left_at(name, w.rework, w.now.places) if w.kind == "design" and w.finished and name in w.now.revisions else []
        if left := [x for x in asks if not _built(found, name, w.id, x)]:
            out[w.id] = left
    return out


def _by_age(found: Works) -> list[Work]:
    return sorted(found.values(), key=lambda w: (w.designs[-1][0], w.id))


def open_rework(found: Works, name: str) -> Left:
    """Finished changes that left rework of this component to a later one, and where none has done it or found it unnecessary."""
    answered = [(x, r.where, w.now.places.get(name, {})) for w in found.values() if w.finished for r in w.rework
                if r.component == name and (r.here or r.outcome == "not affected") for x in r.settles]
    out = Left()
    for w in (x for x in _by_age(found) if x.finished):
        if left := [r.where for r in w.rework if r.component == name and r.outcome == "rework" and not r.here
                    and not any(x == w.id and same_place(r.where, done, then) for x, done, then in answered) and not _built(found, name, w.id, r.where)]:
            out[w.id] = left
    return out


def for_build(found: Works, name: str, designs: Container[str]) -> list[tuple[str, list[str]]]:
    """(change, where) that a `build` change of this component takes in: what waits, the rework that `designs` left, and what any change asked
    of it before it was built at all."""
    return [*to_build(found, name).items(), *((x, at) for x, at in open_rework(found, name).items()
                                              if x in designs or any(r.unbuilt and r.component == name for w in found.values() if w.id == x for r in w.rework))]


def unbuilt(found: Works, name: str, where: str) -> bool:
    """Is nothing of this component built there, as far as signed statements say? Then only `design` changes have touched it since it was
    added, and no `build` change works on it there. Code that was there before specmaker has no such first design."""
    first = next(iter(steps(found, name)), None)
    return first is not None and first.number == 1 and not any(
        (name in w.now.revisions or name in w.now.builds) and w.kind not in ("design", "build")
        or name in w.now.implements and any(same_place(where, x, w.now.places.get(name, {})) for x in w.now.implements[name].at) for w in found.values())


def _again(found: Works, name: str) -> Left:
    """The open rework of what is built. What isn't built yet is simply built to the latest design."""
    left = {x: [p for p in at if not unbuilt(found, name, p)] for x, at in open_rework(found, name).items()}
    return {x: at for x, at in left.items() if at}


def _asked(found: Works, w: Work, name: str) -> bool:
    return any(r.component == name and r.outcome == "rework" and not unbuilt(found, name, r.where) for r in w.rework)


def unfinished(found: Works, name: str, but: str = "") -> list[str]:
    """Why a component isn't complete: what its latest signed design asks for isn't all built. `but`: the change that asks."""
    out, known = [], {x for w in found.values() for x in w.now.places.get(name, {})}
    def where(places: list[str]) -> str:
        return f" in {', '.join(named)}" if (named := [x for x in places if x in known]) else ""
    for w in found.values():
        if not w.open or w.uid == but:
            continue
        if name in w.now.revisions:
            out.append(f"'{w.id}' changes its design, and isn't finished")
        elif _asked(found, w, name):
            out.append(f"'{w.id}' has rework for it, and isn't finished")
    out += [f"the design '{x}' isn't built{where(at)}: a change of kind `build` comes first" for x, at in to_build(found, name).items()]
    return out + [f"rework from '{x}' is open{where(at)}: a change that builds it comes first" for x, at in _again(found, name).items()]


def awaited(found: Works, name: str, but: str = "") -> list[str]:
    """The changes that have to be finished or built before this component is complete. Rework that a finished change left isn't among them:
    that one is done, and somebody else builds it."""
    return [*(w.id for w in _by_age(found) if w.open and w.uid != but and (name in w.now.revisions or _asked(found, w, name))), *to_build(found, name)]


class State(NamedTuple):
    """How far a component is."""

    signed: int
    built: int                  # 0: nothing of it
    rework: tuple[str, ...]     # changes whose signed design makes work here necessary
    places: tuple[str, ...]     # the named implementations where what is signed isn't all built


def _done(found: Works, w: Work, name: str) -> bool:
    return w.kind == "docs" or w.finished and (w.kind != "design" or w.id not in to_build(found, name))


def state_of(found: Works, name: str, now: Iterable[str] = ()) -> State:
    """`now`: the named implementations that the component has."""
    mine = [s for s in steps(found, name) if not s.work.dropped]
    first = next(iter(steps(found, name)), None)
    built = 0 if first and first.number == 1 else 1
    for s in mine:
        if not _done(found, s.work, name):
            break
        built = s.number
    asks = [w for w in _by_age(found) if w.open and _asked(found, w, name)]
    begun = [w for w in _by_age(found) if w.open and name in w.now.revisions]
    now, left = list(now), [*to_build(found, name).values(), *open_rework(found, name).values(), *(left_at(name, w.rework, w.now.places) for w in (*begun, *asks))]
    return State(max((s.number for s in mine), default=1), built, tuple(dict.fromkeys([*_again(found, name), *(w.id for w in asks if name not in w.now.revisions)])),
                 tuple(x for x in now if any(is_left(at, x, now) for at in left)))


def waiting_designs(found: Works) -> dict[str, set[str]]:
    """Change -> the components of its signed design that aren't built yet."""
    return {w.id: {x for x in w.now.revisions if not _done(found, w, x)} for w in found.values() if not w.dropped and w.kind in DESIGNS and (w.open or w.kind == "design")}


def as_finished(found: Works, uid: str, dropped: bool = False) -> Works:
    """As it will be once this change is archived."""
    return {k: w._replace(finished=not dropped, dropped=dropped) if k == uid else w for k, w in found.items()}


def asked_to_amend(found: Works, uid: str) -> list[str]:
    """Changes whose signed table says that this change has to amend its design, as it is now."""
    mine = found.get(uid)
    return [w.id for w in found.values() if mine and not w.dropped and w.uid != uid and any(
        (m := CHANGE_RE.fullmatch(r.where)) and m[1] == mine.id and r.outcome == "rework" and r.design == mine.design for r in w.now.rework)]


def next_revision(found: Works, uid: str, name: str, fingerprint: str, new: bool) -> int:
    """The number that a component gets with the signature that is asked for."""
    mine = [d.revisions[name].fingerprint for _, d in found[uid].designs if name in d.revisions] if uid in found else []
    numbers = [s.number for s in steps(found, name)]
    if mine and mine[-1] == fingerprint:
        return max(numbers)
    return max(numbers) + 1 if numbers else 1 if new else 2

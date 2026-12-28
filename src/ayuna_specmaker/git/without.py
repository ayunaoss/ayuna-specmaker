"""What each file would be if a change had never been made. Dropping a change needs it (design 3.6)."""

from __future__ import annotations

import tempfile
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

from .compare import Signed, Start, differ, latest, not_on
from .states import Content, Files, NoComparison, Repo


class Step(NamedTuple):
    """One signed sprint: where it started from, what was signed, and the starting point recorded with it."""

    start: Start
    signed: Signed
    after: Start


def left_over(repo: Repo, first: Start | None, steps: Sequence[Step] = (), others: Iterable[Signed] = ()) -> list[str]:
    """Files on disk that differ from what they would be without the change. `first` is the starting point recorded
    when its design was approved. What another change has signed is not this one's. A file whose lines both this
    change and a teammate edited is listed whatever it holds, because only a person can judge it."""
    now, signed = repo.files_on_disk(), latest(others)
    want, unclear = without(repo, first, steps)
    return sorted({f for f in differ(repo, now, want) if f not in signed or signed[f] != now.get(f)} | unclear)


def merged_steps(repo: Repo, sprints: Iterable[tuple[str, str, str, dict]]) -> list[Step]:
    """Steps of sprints that were built on a branch, given as (path of its record, commit where the sprint began,
    commit where the branch met main when its gates ran, the sprint's own files with their content). The record
    stands in for the signed statement: main has it once the work is merged."""
    out = []
    for path, began, met, own in sprints:
        start = Start(began if repo.ask("cat-file", "-e", f"{began}^{{commit}}") is not None else met, {})
        out.append(Step(start, Signed(path, {f: Content(*c) if c else None for f, c in own.items()}), Start(met, {})))
    return out


def without(repo: Repo, first: Start | None, steps: Sequence[Step]) -> tuple[Files, set[str]]:
    """(the files without the change, those that can't be told)."""
    here = repo.on_main()
    if here:                                # what was done after the last signature may be the revert itself
        last = steps[-1].after if steps else first
        base = last.commit if last and last.on_main else repo.commit("HEAD")
    else:
        base = repo.meets_main()
    want = dict(repo.files(base))
    pending = {s.statement for s in not_on(repo, repo.files(repo.meets_main()), [s.signed for s in steps])}
    unclear: set[str] = set()
    for step in reversed([s for s in steps if s.signed.statement not in pending]):
        for f, ours in step.signed.code.items():
            try:
                back = _undo(repo, want.get(f), ours, _before(repo, step, f))
            except NoComparison:
                unclear.add(f)
                continue
            if back:
                want[f] = back
            else:
                want.pop(f, None)
    return want, unclear


def _before(repo: Repo, step: Step, f: str) -> Content | None:
    """A file as the sprint found it, with what teammates changed while it ran."""
    start, base = step.start, repo.files(step.start.commit)
    mine = start.ahead[f] if f in start.ahead else base.get(f)
    if start.on_main or step.after.on_main:
        return mine
    main = repo.files(step.after.commit).get(f)
    # if the branch was merged before it was signed, main holds the sprint's own work
    return main if main not in (base.get(f), step.signed.code[f]) else mine


def _undo(repo: Repo, now: Content | None, ours: Content | None, before: Content | None) -> Content | None:
    """`now` without the step from `before` to `ours`. Raises NoComparison when both changed the same lines."""
    if now in (ours, before):
        return before
    if not (now and ours and before) or any(c.mode in ("120000", "160000") for c in (now, ours, before)):
        raise NoComparison("a teammate changed a file that the change created, deleted or linked")
    with tempfile.TemporaryDirectory(prefix="specmaker-") as d:
        names = []
        for name, content in (("now", now), ("ours", ours), ("before", before)):
            p = Path(d) / name
            p.write_bytes(repo.run("cat-file", "blob", content.id).encode("utf-8", "surrogateescape"))
            names.append(str(p))
        merged = repo.run("merge-file", "-p", *names)       # fails on a conflict
    mode = before.mode if now.mode == ours.mode else now.mode
    return Content(mode, repo.run("hash-object", "--stdin", given=merged).strip())

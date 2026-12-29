"""`ask <id> drop`: end a change that was signed or agreed. The master stays as it is (design 3.6)."""

from __future__ import annotations

import shlex

from ..approvals.statement import Statement, approved, signed_code, start_of
from ..commands.finish import finish, saved, taken
from ..evidence.code import kept, signed_by_others
from ..git.compare import Start
from ..git.states import NoComparison, Repo
from ..git.without import Step, left_over
from ..model.design_files import design_digests, lock_drift
from ..model.record import WHERE, record_path
from ..rows import dependents, own_row, roadmap_part, row_text, signed_plan, started
from ..util import Report, today
from ..workspace import Change
from .common import Ask, Prepared
from .decisions import needs_reason


def steps_of(c: Change) -> list[Step]:
    """Each statement with code: where its work began, what was signed, and the starting point after it."""
    code, out = {s.statement.split("/approvals/")[-1]: s for s in signed_code(c)}, []
    for name, s in approved(c):
        began = s.sprint.began if s.sprint else s.rewind.began if s.rewind else None
        if began and s.start:
            out.append(Step(start_of(began)._replace(sprint_on_main=None), code[name.split("/")[-1]], start_of(s.start)))
    return out


def first_point(c: Change) -> Start | None:
    """The first starting point, also when the design was reopened since."""
    for _, s in approved(c):
        if s.sprint:
            return start_of(s.sprint.began)._replace(sprint_on_main=None, ahead={})
        if s.start:
            return start_of(s.start)
    return start_of(c.state["point"]) if c.state["point"] else None


def decided(c: Change) -> bool:
    """A person signed or agreed something, so the change stays on record."""
    return c.p("approvals").is_dir() and any(c.p("approvals").iterdir()) or bool(c.state["approval"] or c.state["amendments"])


def prepare_drop(c: Change, ask: Ask, repo: Repo) -> Prepared:
    rep, accepted = Report(), ask.names("unchanged")
    needs_reason(ask, rep)
    if not decided(c):
        rep.err("drop", f"nothing was signed or agreed yet: `archive {c.id} --dropped \"<reason>\"` deletes the draft")
    if not record_path(c.ws, c.id).is_file():
        rep.err("record", "is missing: restore it from Git")
    if drift := lock_drift(c):
        rep.err("design", f"was changed after its approval: {', '.join(drift)}; put it back, or `amend` first")
    dest = c.ws.archive / f"{today()}-{c.id}"
    if taken(dest):
        rep.err("archive", f"{dest.relative_to(c.ws.project)} exists already; rename or remove it first")
    steps: list[Step] = []
    try:
        steps = steps_of(c)
        own = {(f, x) for s in steps for f, x in s.signed.code.items()}
        # a rewind or a drop of another change that put this one's content back doesn't make it the other's
        others = [s._replace(code={f: x for f, x in s.code.items() if not (s.put_back and (f, x) in own)})
                  for s in signed_by_others(c)]
        left = left_over(repo, first_point(c), steps, others)
    except NoComparison as e:
        rep.err("drop", f"can't tell which files this change touched: {e}")
        left = []
    if open_files := [f for f in left if f not in accepted]:
        rep.err("drop", "these files differ from what they would be without the change:\n    " + "\n    ".join(open_files[:40])
                + f"\n  Take back what belongs to this change (`ask {c.id} rewind --to change`, or by hand once it is merged). Never undo "
                  "work of another change or a teammate: a person accepts such a file as it is with --accept unchanged:<file> \"<reason>\"")
    if extra := sorted(accepted.keys() - set(left)):
        rep.err("--accept", f"{', '.join(extra)} is as it would be without the change")
    now = repo.files("HEAD")
    back = sorted({f for s in steps for f in s.signed.code} - accepted.keys())
    before = saved(c)
    need, row = dependents(c.ws, c.feature), own_row(c)
    rows = [x for x, by in signed_plan(c.ws).by.items() if by == c.id and x != c.feature and not started(c.ws, x)] if c.kind in ("roadmap", "spike") else []
    diff = [f"git diff {c.state['first_commit']} -- {' '.join(map(shlex.quote, back))}"] if back and c.state["first_commit"] else []

    def end(s: Statement, name: str) -> list[str]:
        c.state["dropped"] = {"reason": s.reason, "by": s.name, "at": s.at, "statement": name}
        finish(c, {}, dest, "drop", s.reason, before, f"change dropped by {s.name}: {s.reason}"
               + "".join(f"; {f} accepted as it is: {why}" for f, why in accepted.items()))
        return [f"archived to {dest.relative_to(c.ws.project)}; its record stays, marked Dropped"]
    return Prepared(
        what=f"DROPPING {c.id}", report=rep, finish=end, parts={"code": kept(repo, {f: now.get(f) for f in back}), "record": design_digests(c).get(WHERE),
                                                             "roadmap": roadmap_part(c, {c.feature: row}) if row else None},
        show=[*(f"needs this one: {x}" for x in need), *([f"its row of the roadmap stays: {'; '.join(row_text(row).splitlines())}"] if row else []), *([f"rows of the roadmap that stay signed: {', '.join(rows)}; a new change of kind `roadmap` takes them out"] if rows else []),
              *(f"taken back: {x}" for x in diff),
              *(f"stays as it is: {f} - {why}" for f, why in accepted.items())])



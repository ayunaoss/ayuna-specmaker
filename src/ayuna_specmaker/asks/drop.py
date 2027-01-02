"""`ask <id> drop`: end a change that was signed or agreed. docs/design/ gets back the text that its design replaced
(design 3.7)."""

from __future__ import annotations

import shlex

from ..approvals.statement import Statement, approved, signed_code, start_of
from ..evidence.code import kept, signed_by_others
from ..git.compare import Start
from ..git.states import NoComparison, Repo
from ..git.without import Step, left_over
from ..model.design_files import design_digests, lock_drift
from ..model.record import WHERE, record_file
from ..model.workspace import Change
from ..rework import dependents, signed_works
from ..rows import dependents as features_after
from ..rows import own_row, roadmap_part, row_text, signed_plan, started
from ..system.page import living_system
from ..util import Report, today
from .common import Ask, Prepared
from .decisions import needs_reason
from .finish import finish, saved, taken
from .showing import dropped_texts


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


def relying(c: Change) -> list[str]:
    """Other components, and changes that design or build them, that relate to what this change designed."""
    found = signed_works(c.ws)
    mine = found.get(c.state["change_uid"])
    names = set(mine.now.revisions) if mine else set()
    others = dependents(names, living_system(c.ws)[0]) if names else {}
    return [f"{x}: {', '.join(why)}" + "".join(f"; change '{w.id}' works on it" for w in found.values() if w.open and w is not mine and x in {*w.now.revisions, *w.now.builds})
            for x, why in others.items() if x not in names]


def prepare_drop(c: Change, ask: Ask, repo: Repo) -> Prepared:
    rep, accepted = Report(), ask.names("unchanged")
    needs_reason(ask, rep)
    if not decided(c):
        rep.err("drop", f"nothing was signed or agreed yet: `archive {c.id} --dropped \"<reason>\"` deletes the draft")
    if not record_file(c).is_file():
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
    texts, later, back_again = dropped_texts(c)
    if later:
        rep.err("docs/design", f"a later design changed what this one signed: {', '.join(later)}. Write the design that is right now as a change of its own, and sign that; then this one has nothing left to take out")
    need, row = features_after(c.ws, c.feature), own_row(c)
    rows = [x for x, by in signed_plan(c.ws).by.items() if by == c.id and x != c.feature and not started(c.ws, x)] if c.kind in ("roadmap", "spike") else []
    diff = [f"git diff {c.state['first_commit']} -- {' '.join(map(shlex.quote, back))}"] if back and c.state["first_commit"] else []

    def end(s: Statement, name: str) -> list[str]:
        c.state["dropped"] = {"reason": s.reason, "by": s.name, "at": s.at, "statement": name}
        finish(c, texts, dest, "drop", s.reason, before, f"change dropped by {s.name}: {s.reason}"
               + "".join(f"; {f} accepted as it is: {why}" for f, why in accepted.items()))
        return [f"archived to {dest.relative_to(c.ws.project)}; its record stays, marked Dropped"]
    return Prepared(
        what=f"DROPPING {c.id}", report=rep, finish=end, parts={"code": kept(repo, {f: now.get(f) for f in back}), "record": design_digests(c).get(WHERE),
                                                             "roadmap": roadmap_part(c, {c.feature: row}) if row else None},
        show=[*(f"goes back to the text before this design: {x}" for x in back_again), *(f"was designed with it, so check: {x}" for x in relying(c)),
              *(f"needs this one: {x}" for x in need), *([f"its row of the roadmap stays: {'; '.join(row_text(row).splitlines())}"] if row else []), *([f"rows of the roadmap that stay signed: {', '.join(rows)}; a new change of kind `roadmap` takes them out"] if rows else []),
              *(f"taken back: {x}" for x in diff),
              *(f"stays as it is: {f} - {why}" for f, why in accepted.items())])



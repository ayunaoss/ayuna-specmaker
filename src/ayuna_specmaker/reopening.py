"""What a changed design means for the stories that are built and signed (design 4.7, 8.2): which ones are open again, and what the
table of section 2 says instead."""

from __future__ import annotations

import hashlib
import re
from typing import NamedTuple

from .approvals.statement import Statement, approved, covered_by_sprint
from .model.backlog import Backlog, Story, parse_backlog
from .model.blocks import INDEX, kind_of
from .model.building import load_record
from .model.named import find_part
from .model.record import decisions
from .model.state import CODE, Rework
from .model.workspace import Change
from .rework import is_story, read_rows
from .system.contracts import change_contracts
from .util import Report, read

# blocks that explain or repeat what other parts decide, so no story has to build a change of one
TOLD = ("Overview", "Key decisions", "Not covered yet")


def _print(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def design_items(c: Change) -> dict[str, str]:
    """Each decision, block of section 8 and changed contract -> its fingerprint. Requirements are compared on their own."""
    record = load_record(c)
    out = {d.id: _print(d.text.strip()) for d in decisions(record)}
    out |= {f"{page}#{b.key}": _print(f"{b.change}\n{b.text.strip()}") for page, b in record.changes if b.group != "Requirements"}
    for key in change_contracts(c)[1]:
        part = find_part(c, key)
        out[key] = _print(part.text if part else "")
    return out


def story_items(c: Change, s: Story) -> dict[str, str]:
    """What its line Design names -> fingerprint. Not `Build`: an edit of the File boundary would open every story again."""
    return {x: _print(part.text) for x in s.design if x.lower() != "build" and (part := find_part(c, x))}


def all_items(c: Change, b: Backlog | None) -> dict[str, str]:
    named = {x: h for s in (b.stories.values() if b else ()) for x, h in story_items(c, s).items()}
    return {**named, **design_items(c)}


def builds_item(c: Change, s: Story, item: str) -> bool:
    """Does its line Design name this part, by itself or with its group?"""
    if item in s.design:
        return True
    page, _, key = item.partition("#")
    group = next((b.group for p, b in load_record(c).changes if p == page and b.key == key), "")
    short = {page.removesuffix(".md"), page.removesuffix(f"/{INDEX}") if kind_of(page) == "component" else page.removesuffix(".md")}
    names = {f"{x}#{key}" for x in short} | {f"{x} {group}".lower() for x in short}
    return any(x in names or x.lower() in names or re.sub(r"\.md(?=#| )", "", x).lower() in names for x in s.design)


def last_design(c: Change, but: str = "") -> Statement | None:
    """The newest signed design, before the statement `but`."""
    return next((s for name, s in reversed(approved(c)) if s.design and name != but), None)


def unplanned(c: Change, b: Backlog) -> list[str]:
    """Parts that are new or changed since the last signed design, and that no story builds: what nobody plans must not count as built."""
    was = last_design(c)
    before = was.design.items if was and was.design else {}
    if c.kind not in CODE or before is None:
        return []
    # all stories of a new component build it, so its own description needs no name of its own
    told = {f"{page}#{x.key}" for page, x in load_record(c).changes if x.group in TOLD or (x.group == "Component" and x.change == "added")}
    live = [s for s in b.stories.values() if not s.wont]
    return [x for x, h in design_items(c).items() if before.get(x) != h and x not in told and not any(builds_item(c, s, x) for s in live)]


class Hit(NamedTuple):
    """Why a story is open again."""

    requirements: tuple[str, ...] = ()
    items: tuple[str, ...] = ()
    after: tuple[str, ...] = ()         # stories that it depends on

    def __str__(self) -> str:
        return ", ".join([*self.requirements, *self.items, *(f"{x} (it depends on that story)" for x in self.after)])


def signed_items(said: list[Statement], n: int) -> dict[str, dict[str, str]]:
    """Story -> the parts it was signed with, for the last signature of a sprint. A wording fix since then counts as signed too."""
    out = dict[str, dict[str, str]]()
    for s in said:
        if s.sprint and s.sprint.n == n:
            out = {sid: dict(x) for sid, x in s.sprint.items.items()}
        elif s.design and s.design.wording_only:
            out = {sid: {x: s.design.items.get(x, h) for x, h in mine.items()} for sid, mine in out.items()}
    return out


def _answered(rows: list[Rework], sid: str, what: str) -> bool:
    return any(r.where == sid and r.outcome == "not affected" and re.search(rf"(?<![\w./#-]){re.escape(what)}(?![\w/#-])", r.because) for r in rows)


def _fresh(c: Change, rows: list[Rework], now: dict[str, str], but: str) -> list[Rework]:
    """Without answers that were given for an earlier text of the same part."""
    was = last_design(c, but)
    if not was or not was.design:
        return rows
    old, before = {(r.where, r.because, r.why) for r in was.design.rework}, was.design.items
    moved = [x for x, h in now.items() if x in before and before[x] != h]
    return [r for r in rows if (r.where, r.because, r.why) not in old or not any(_answered([r], r.where, x) for x in moved)]


def hits(c: Change, new: dict[str, str], but: str = "", asking: bool = True) -> dict[int, dict[str, Hit]]:
    """Signed sprint -> the stories in it that are open again under the design as it is now ("" for the sprint as a whole). `new`: requirement -> fingerprint;
    `but`: the statement that is just being carried out; `asking`: an answer must be newer than the text it is about."""
    f = c.p("backlog.md")
    b = parse_backlog(read(f))[0] if f.is_file() else Backlog()
    said, signed = [s for _, s in approved(c)], {int(n): s for n, s in c.state["sprints"].items() if s["status"] == "signed-off"}
    a = c.state["approval"]
    rows = [Rework.model_validate(r) for r in a["rework"]] if a else [r for r in read_rows(load_record(c)) if isinstance(r, Rework)]
    now = {sid: story_items(c, s) for sid, s in b.stories.items()}
    answers = [r for r in rows if is_story(r)]
    if asking:
        answers = _fresh(c, answers, {x: h for mine in now.values() for x, h in mine.items()}, but)
    alone = dict[int, Hit]()
    found, built = dict[str, Hit](), {sid: n for n, sprint in signed.items() for sid in sprint["stories"]}
    for n in signed:
        changed, items = {r for r, h in covered_by_sprint(said, n).items() if new.get(r) != h}, signed_items(said, n)
        for sid in (x for x, k in built.items() if k == n and x in b.stories):
            s = b.stories[sid]
            mine = sorted(({sc.rsplit(".", 1)[0] for sc in s.covers} | set(s.removes)) & changed)
            # what it named when it was signed counts too: a name that is taken out of the plan hides no change
            then = items.get(sid)
            named = {**{x: _print(part.text) if (part := find_part(c, x)) else "" for x in then or ()}, **now[sid]}
            parts = [x for x, h in named.items() if then is not None and then.get(x) != h and not _answered(answers, sid, x)]
            if mine or parts:
                found[sid] = Hit(tuple(mine), tuple(parts))
        # it was signed with a requirement that changed or went, and no story of it names that any more
        if lost := sorted(changed - {r for sid in signed[n]["stories"] if sid in found for r in found[sid].requirements}):
            alone[n] = Hit(tuple(lost))
    again = _spread(b, signed, found, answers)
    return {n: {**again.get(n, {}), **({"": alone[n]} if n in alone else {})} for n in sorted({*again, *alone})}


def _spread(b: Backlog, signed: dict[int, dict], found: dict[str, Hit], answers: list[Rework]) -> dict[int, dict[str, Hit]]:
    """Also the stories that depend on one that is open again, directly or not."""
    todo = list(found)
    while todo:
        x = todo.pop()
        for sid in (i for s in signed.values() for i in s["stories"] if i in b.stories):
            if x in b.stories[sid].depends and not _answered(answers, sid, x):
                if sid not in found:
                    todo.append(sid)
                was = found.get(sid, Hit())
                found[sid] = was._replace(after=tuple(dict.fromkeys([*was.after, x])))
    return {n: mine for n, s in sorted(signed.items()) if (mine := {sid: found[sid] for sid in s["stories"] if sid in found})}


def check_answers(c: Change, b: Backlog) -> Report:
    """The rows about stories name one that is signed, and a part that changed."""
    rep = Report()
    for r in (x for x in read_rows(load_record(c)) if isinstance(x, Rework) and is_story(x)):
        if r.where not in b.stories:
            rep.err("record", f"section 2: the row of {r.where} is about no story of the plan")
    for x in unplanned(c, b):
        rep.err("backlog.md", f"{x} is new or changed, and no story names it in its line **Design**: the story that builds it names it")
    return rep


def moved_items(c: Change) -> list[str]:
    """What stories name, and what reads differently now than when the design was approved. The record is locked, so the master moved."""
    a, f = c.state["approval"], c.p("backlog.md")
    if not a or not a["items"] or not f.is_file():
        return []
    now = {x: h for s in parse_backlog(read(f))[0].stories.values() for x, h in story_items(c, s).items()}
    return sorted(x for x, h in a["items"].items() if x in now and now[x] != h)


def outdated(c: Change, said: list[Statement], n: int) -> list[str]:
    """Parts that changed after a signed sprint built them, and no signed row says that it isn't affected."""
    a = c.state["approval"]
    rows = [Rework.model_validate(r) for r in a["rework"]] if a else []
    return sorted({x for sid, mine in signed_items(said, n).items() for x, h in mine.items()
                   if a and a["items"].get(x, h) != h and not _answered(rows, sid, x)})

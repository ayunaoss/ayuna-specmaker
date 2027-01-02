"""A signed design goes into docs/design/ at once, and a drop takes it out again (design 3.7). The files are written as one unit: a note
in the change folder holds what was there, until the signature is recorded."""

from __future__ import annotations

import base64
import json
from pathlib import Path

from ..approvals.marks import marked
from ..approvals.progress import Works, as_finished, works
from ..checks.changes import open_departures, updated_master
from ..model.blocks import CONTRACTS
from ..model.building import before, load_record
from ..model.master import apply_changes
from ..model.record import OF_KIND
from ..model.shown import FILE, Design, Replaced, as_text, on_disk, read_replaced, replaced_by, texts, undo
from ..model.workspace import Change, Workspace
from ..setup.site import site_edits
from ..util import die, read, write_text

NOTE = "writing.json"
Texts = dict[Path, str | None]              # what to write; None deletes the file


def changes_design(c: Change) -> bool:
    return 8 in OF_KIND[c.kind]


def replaces(c: Change) -> Replaced | None:
    """What replaced.json will hold once the design is signed as it is now."""
    if not changes_design(c):
        return None
    was = before(c)
    after = updated_master(c.ws, was, load_record(c), c.id, drafts=c.p(CONTRACTS))[0]
    return replaced_by(was, after, list(load_record(c).changes))


def design_texts(ws: Workspace, want: Design, found: Works, done: str = "") -> Texts:
    """The files of docs/design/ and of the website for this design. `done`: a record that is being finished now."""
    want = Design(marked(want.pages, want.files, found), want.files)
    out: Texts = {ws.design / p: t for p, t in texts(ws, want).items()}
    for e in site_edits(ws, want.pages, done):
        out[e.path] = (e.new or "").replace("\r\n", "\n")         # it is written with the line endings that the file has
    return out


def signed_texts(c: Change) -> Texts:
    """After a signature on a design: its blocks, and the lines about each component that its statement changes."""
    found = works(c.ws)
    if c.ws.linked:                     # its copy of the design changes only with `design --from`
        return {}
    if not changes_design(c):
        return design_texts(c.ws, on_disk(c.ws), found)
    want, _, problems = updated_master(c.ws, before(c), load_record(c), c.id, drafts=c.p(CONTRACTS))
    if problems:
        die("docs/design/ would not be right; it was not changed:\n  " + "\n  ".join(problems))
    replaced = replaces(c)
    return {**design_texts(c.ws, want, found), **({c.p(FILE): as_text(replaced)} if replaced else {})}


def finished_texts(c: Change) -> tuple[Texts, list[str]]:
    """When a change is archived: what was accepted as different, and that it is built. Returns the files and a line per block."""
    found, log = as_finished(works(c.ws), c.state["change_uid"]), list[str]()
    want = on_disk(c.ws)
    if c.ws.linked:
        return {}, [f"noted    {d.page}: {d.key}: known difference, which the design project shows once the work is reported" for d in open_departures(c)]
    if not changes_design(c):
        pages, log, _ = apply_changes(c.ws, want.pages, (), c.id, open_departures(c), want.files)
        want = Design(pages, want.files)
    else:
        want, log, problems = updated_master(c.ws, before(c), load_record(c), c.id, open_departures(c), c.p(CONTRACTS))
        if problems:
            die("the updated master would not be right; nothing was written:\n  " + "\n  ".join(problems))
    return design_texts(c.ws, want, found, c.id), log


def dropped_texts(c: Change) -> tuple[Texts, list[str], list[str]]:
    """(the files without this design, what a later design changed since, the blocks and files that go back)."""
    if c.ws.linked:
        return {}, [], []
    was = read_replaced(c.dir)
    want, later = undo(c.ws, on_disk(c.ws), was)
    back = [f"{w.page}: {w.key}" for w in was.blocks] + list(was.files) if was else []
    return design_texts(c.ws, want, as_finished(works(c.ws), c.state["change_uid"], dropped=True)), later, back


def write_signed(c: Change) -> list[str]:
    """Writes what the signature changes. Returns the files, as Git names them. `settled` ends it."""
    todo = signed_texts(c)
    if not todo:
        return []
    old = {f.relative_to(c.ws.project).as_posix(): base64.b64encode(f.read_bytes()).decode() if f.is_file() else None for f in todo}
    write_text(c.p(NOTE), json.dumps(old))
    for f, text in todo.items():
        if text is None:
            f.unlink(missing_ok=True)
        else:
            f.parent.mkdir(parents=True, exist_ok=True)
            write_text(f, text)
    return sorted(old)


def settled(c: Change) -> None:
    """The signature is recorded, so nothing is put back any more."""
    c.p(NOTE).unlink(missing_ok=True)


def put_back(c: Change) -> bool:
    """A signature that was cut off before it was recorded leaves docs/design/ as it was."""
    if not c.p(NOTE).is_file():
        return False
    for name, data in json.loads(read(c.p(NOTE))).items():
        f = c.ws.project / name
        f.with_name(f"{f.name}.specmaker-tmp").unlink(missing_ok=True)          # half written
        if data is None:
            f.unlink(missing_ok=True)
        else:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(base64.b64decode(data))
    settled(c)
    return True

"""The copy of the design in a linked project, specmaker/design/ (design 4.10): the overall design, the folders of the components that are built
here and of what they need, and the signed statements about them. It is laid out as the design project has it, so the same code reads both."""

from __future__ import annotations

from typing import NamedTuple

from pydantic import ValidationError

from ..approvals.marks import marked
from ..approvals.progress import Work, Works, revisions, works, works_taken_in
from ..model.archived import archived_changes
from ..model.blocks import IMPLEMENTATIONS, INDEX, component_of, kind_of, write_page
from ..model.building import targets
from ..model.completions import FOLDER as COMPLETIONS
from ..model.completions import completions
from ..model.record import own_record, record_path
from ..model.shown import FILE as REPLACED
from ..model.shown import Design, on_disk, same_design
from ..model.state import Commit, Strict, first_problem
from ..model.workspace import Change, Workspace
from ..system.order import components, needs
from ..system.places import read_places
from ..util import STATE_FILE, Report, die, digest, sha256

FILE = "copy.json"
TAKE = "`specmaker design --from <checkout of the design project>`"


class Copy(Strict):
    """Where the copy comes from, and the fingerprint of each of its files."""

    format: int = 1
    design: str                 # the design project, as project.md names it
    project: str                # this project
    repo: Commit                # the root commit of the design's repository
    commit: Commit
    date: str
    release: str
    components: list[str]
    files: dict[str, str]


class Content(NamedTuple):
    components: list[str]
    design: Design
    files: dict[str, bytes]
    works: Works


def wanted_components(design: Design, name: str) -> list[str]:
    """The components that a project builds, and everything that they need."""
    comps = components(design.pages)
    todo, out = [x for p in read_places(design.pages) if p.project == name for x in p.covers if x in comps], set[str]()
    while todo:
        if (x := todo.pop()) not in out:
            out.add(x)
            todo += [y for y in needs(comps[x]) if y in comps]
    return sorted(out)


def _about(w: Work, names: set[str]) -> bool:
    return any(names & {*part.revisions, *part.implements, *part.builds, *(r.component for r in part.rework)} for _, part in w.designs)


def content(ws: Workspace, name: str) -> Content:
    """What the project `name` needs of this design project."""
    now = on_disk(ws)
    names = set(wanted_components(now, name))
    found = {uid: w for uid, w in works(ws).items() if _about(w, names)}
    pages = {p: page for p, page in now.pages.items() if kind_of(p) in (INDEX, IMPLEMENTATIONS) or component_of(p) in names}
    signed = {f: text for f, text in now.files.items() if f.split("/")[0] in names}
    design = Design(marked(pages, signed, found), signed)
    files = {f"pages/{p}": write_page(p, page).encode() for p, page in design.pages.items()} | {f"pages/{f}": (ws.design / f).read_bytes() for f in signed}
    for cid in sorted({b.by for page in pages.values() for b in page.blocks if b.by} | {w.id for w in found.values() if not w.dropped}):
        if (f := record_path(ws, cid)).is_file():
            files[f"pages/decisions/{cid}.md"] = f.read_bytes()
    folders = [(ws.archive / folder, f"archive/{folder}", (STATE_FILE, REPLACED)) for _, folder, state in archived_changes(ws) if state.get("change_uid") in found]
    folders += [(ws.change(x).dir, f"changes/{x}", ()) for x in ws.change_ids() if ws.change(x).state["change_uid"] in found]
    folders += [(r.folder, f"{COMPLETIONS}/{r.folder.parent.name}/{r.folder.name}", ("completion.json",)) for r in completions(ws) if r.said.uid in found]
    for folder, to, more in folders:
        for f in (*(folder / x for x in more), *sorted((folder / "approvals").glob("*"))):
            if f.is_file():
                files[f"{to}/{f.relative_to(folder).as_posix()}"] = f.read_bytes()
    return Content(sorted(names), design, files, found)


def read_copy(ws: Workspace) -> tuple[Copy | None, str]:
    """(what the copy says about itself, or why it can't be read)."""
    f = ws.copy / FILE
    if not f.is_file():
        return None, f"this project has no copy of the design yet: {TAKE}"
    try:
        return Copy.model_validate_json(f.read_bytes()), ""
    except ValidationError as e:
        return None, f"{f.relative_to(ws.project).as_posix()} can't be read ({first_problem(e)}): restore it from Git, or {TAKE}"


def check_locked(ws: Workspace) -> Report:
    """Nobody edits the copy. What a component must do changes in the design project."""
    rep, (said, problem) = Report(), read_copy(ws)
    if not said:
        rep.err("design", problem)
        return rep
    if (said.project, said.design) != (ws.name, ws.design_project):
        rep.err("design", f"the copy was made for '{said.project}' of '{said.design}', and project.md says '{ws.name}' of '{ws.design_project}': {TAKE}")
    now = {f.relative_to(ws.copy).as_posix(): sha256(f) for f in sorted(ws.copy.rglob("*")) if f.is_file() and f != ws.copy / FILE}
    if edited := sorted(f for f in now.keys() | said.files.keys() if now.get(f) != said.files.get(f)):
        rep.err("design", f"{ws.copy.relative_to(ws.project).as_posix()}/ is a copy that only the script writes, and it was edited ({', '.join(edited[:5])}"
                f"{' ...' if len(edited) > 5 else ''}): restore it from Git. A change of the design is made in the project '{ws.design_project}'")
    return rep


def moved_on(ws: Workspace, there: Content) -> list[str]:
    """What the design project has signed since the copy was made, as far as this project needs it. Progress elsewhere is no change of the design."""
    was, mine, out = on_disk(ws), works_taken_in(ws), list[str]()
    old, new = ({x: n for x, n in revisions(found, components(d.pages)).items()} for found, d in ((mine, was), (there.works, there.design)))
    for x in sorted(old.keys() | new.keys()):
        if old.get(x) != new.get(x):
            out.append(f"{x}: r{new[x]} is signed, and the copy has " + (f"r{old[x]}" if x in old else "none of it") if x in new else f"{x}: isn't needed any more")
    named = {x.split(":")[0] for x in out}
    for p in sorted(was.pages.keys() | there.design.pages.keys()):
        if component_of(p) not in named and not (p in was.pages and p in there.design.pages and same_design(p, write_page(p, was.pages[p]), write_page(p, there.design.pages[p]))):
            out.append(f"{p} changed")
    out += [f"{f} changed" for f in sorted(was.files.keys() | there.design.files.keys()) if f.split("/")[0] not in named and was.files.get(f) != there.design.files.get(f)]
    return out or [f"'{x}' was signed, amended or dropped" for x in _decided(mine, there.works)]


def _decided(a: Works, b: Works) -> list[str]:
    """Changes whose signed designs differ."""
    def of(found: Works) -> dict[str, str]:
        return {w.id: digest({"designs": [(at, part.model_dump()) for at, part in w.designs], "dropped": w.dropped}) for w in found.values()
                if any(part.revisions or part.rework for _, part in w.designs)}
    was, now = of(a), of(b)
    return sorted(x for x in was.keys() | now.keys() if was.get(x) != now.get(x))


def linked_part(c: Change) -> dict | None:
    """What a statement of a linked project says about the design that it builds."""
    if not c.ws.linked:
        return None
    said, problem = read_copy(c.ws)
    if not said:
        die(problem)
    return {"project": said.project, "design": said.repo, "commit": said.commit, "components": {t.component: t.revision for t in targets(own_record(c))[0]}}

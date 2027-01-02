"""The move of a 1.0 project: a folder for each component, the roadmap beside the design, and the website (design 11.4).
A person names the component of each page that has none, sees all files, and signs once for the whole."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from ..approvals.mode import project_mode
from ..approvals.moved import MOVED, Moved, moved_file
from ..approvals.signature import agents_around, make_signature, sig_file, verify_signature
from ..approvals.signers import Approver, who_signs
from ..approvals.statement import LINE, repo_identity
from ..checks.master import check_pages
from ..markdown import scan
from ..model.blocks import NAME, RESERVED
from ..model.layout10 import README, ROADMAP, capabilities, is_old, new_charter, new_layout, old_files, owners
from ..model.master import read_pages
from ..model.record import record_ids, record_path
from ..model.workspace import Workspace
from ..system.charter import SHARED_PATH_RE, SHARED_PATHS
from ..system.guarded import GATES
from ..system.map import KIND_PATH, inside, norm_path, path_problem
from ..system.order import components, needs
from ..util import VERSION, die, find_cycle, now, read, sha256, today, write_text
from .edits import Edit, Plan, removable, usable
from .site import plan_site, website_note

Ask = Callable[[str], str]
Signer = tuple[Approver, Path, Path]


class Move(NamedTuple):
    charter: str                        # project.md after it, without the version line
    said: dict                          # what the statement holds besides who signed it


def plan_move(ws: Workspace, plan: Plan, charter: str, ask: Ask) -> Move | None:
    """Adds the files of the move to the plan, or returns None when the project has the new layout."""
    if not is_old(ws):
        return None
    texts = {p: read(ws.design / p) for p in old_files(ws)}
    chosen, described = _components(ws, texts, ask)
    new = new_layout(texts, chosen, described)
    problems = new.problems or check_pages(new.pages, {f"decisions/{cid}.md": read(record_path(ws, cid)) for cid in record_ids(ws)}, set()).errors
    heads = [(x.shape.level, x.shape.title.lower()) for x in scan(charter) if x.shape.level]
    if (2, SHARED_PATHS) in heads and new.shared:
        problems.append("project.md has a section 'Shared Paths' already, and the shared paths of the design go there: rename it")
    gates = next((k for k, (level, name) in enumerate(heads) if level == 2 and name.startswith(GATES)), len(heads))
    end = next((k for k, (level, _) in enumerate(heads) if k > gates and level <= 2), len(heads))
    if any(level == 3 for level, _ in heads[gates + 1:end]):
        problems.append("project.md has '###' headings in its Quality Gates, and those name components now: take them out")
    for x in problems:
        plan.leave(x)
    roadmap = ws.root / ROADMAP
    moved = {ws.design / p: text for p, text in new.pages.items()}
    if roadmap.is_file():
        moved[ws.design / ROADMAP] = read(roadmap)
    gone = [*(ws.design / p for p in texts), *([roadmap] if roadmap.is_file() else [])]
    for f, text in moved.items():
        if f.exists():
            plan.leave(f"{f.relative_to(ws.project).as_posix()} is there already, and a page of the design goes there: move it away")
        elif usable(plan, ws, f):
            plan.edits.append(Edit(f, text, "the design, in the folder of its component" if "/" in f.relative_to(ws.design).as_posix() else "the design"))
    plan.edits.extend(Edit(f, None, "its text is in the new layout") for f in gone if removable(plan, ws, f))
    after = read_pages(new.pages).pages
    graph = {n: needs(c) for n, c in components(after).items()}
    if cycle := find_cycle(graph):
        plan.notes.append(f"these components need each other: {' -> '.join(cycle)}. Nothing can be built first then, so the website lists them by what their "
                          "code depends on. Plan a change that takes one direction out")
    site = plan_site(ws, after, roadmap.is_file())
    plan.edits.extend(site.edits)
    plan.notes.extend([*site.notes, website_note()])
    plan.stuck.extend(site.stuck)
    if linked := [cid for cid in record_ids(ws) if f"](../{README}" in read(record_path(ws, cid))]:
        plan.notes.append(f"these records link to {README}, which is index.md now, and a signed text stays as it is. On the website that link leads nowhere: {', '.join(linked)}")
    name = lambda f: f.relative_to(ws.project).as_posix()
    return Move(new_charter(charter, new), {
        "chosen": chosen, "described": described, "before": {name(f): sha256(f) for f in gone},
        "after": {name(f): hashlib.sha256(text.encode()).hexdigest() for f, text in moved.items()}})


def _components(ws: Workspace, texts: dict[str, str], ask: Ask) -> tuple[dict[str, str], dict[str, str]]:
    """(capability -> component, for those that no component lists; the block of each component that is new)."""
    listed, names = owners(texts)
    todo = [cap for cap in capabilities(texts) if cap not in listed]
    chosen, described = dict[str, str](), dict[str, str]()
    there = new_layout(texts, dict.fromkeys(todo, names[0]), {}) if names else None
    taken = {n: c.path for n, c in components(read_pages(there.pages).pages).items()} if there else {}
    taken |= {f"the shared path {x}": x for ln in scan("\n".join(there.shared)) if (m := SHARED_PATH_RE.fullmatch(ln.shape.entry)) and not path_problem(x := norm_path(m[1]))} if there else {}
    last = names[0] if len(names) == 1 else "" if names else re.sub(r"[^a-z0-9]+", "-", ws.project.name.lower()).strip("-")
    last = last if re.fullmatch(NAME, last) and last not in RESERVED else ""
    if todo:
        print("Every page of the design belongs to a component now: an application, a library, a tool or a script."
              + (f"\nThere are: {', '.join(names)}." if names else "\nThis project describes none yet. If it is one program, one name for all pages is enough."))
    for cap in todo:
        last = _answer(ask, f"Component of the page '{cap}'", last, _bad_name)
        chosen[cap] = last
        if last not in names and last not in described:
            kind = _answer(ask, f"  What is '{last}': {', '.join(KIND_PATH)}", "application", lambda x: "" if x in KIND_PATH else f"is none of {', '.join(KIND_PATH)}")
            path = _answer(ask, "  Its file in this repository" if KIND_PATH[kind] == "file" else "  Its folder in this repository (. is all of it)",
                           "" if taken or KIND_PATH[kind] == "file" else ".", lambda x: _bad_path(ws, x, kind, taken))      # noqa: B023 - used at once
            taken[last] = norm_path(path)
            described[last] = f"### Component: {last}\n\n- Kind: {kind}\n- Path: {norm_path(path)}\n- Depends on: none\n"
    return chosen, described


def _answer(ask: Ask, question: str, default: str, bad: Callable[[str], str]) -> str:
    while why := bad(said := ask(question + (f" [{default}]" if default else "") + ": ").strip() or default):
        print(f"'{said}' {why}")
    return said


def _bad_name(x: str) -> str:
    return "must be kebab-case, such as app-b" if not re.fullmatch(NAME, x) else "is the name of a page or folder in docs/design/" if x in RESERVED else ""


def _bad_path(ws: Workspace, x: str, kind: str, taken: dict[str, str]) -> str:
    path, f = norm_path(x), ws.project / norm_path(x)
    if why := path_problem(path):
        return why.removeprefix(f"'{x}' ")
    if not (f.is_file() if KIND_PATH[kind] == "file" else f.is_dir()):
        return f"is no {KIND_PATH[kind]} here"
    return next((f"overlaps {name} ({p}), and a path belongs to one component" for name, p in taken.items() if p and (inside(path, p) or inside(p, path))), "")


def signer_of_move(ws: Workspace, at_terminal: bool) -> Signer | None:
    """Who confirms the move. Found before anything is asked, so that nobody answers in vain."""
    if project_mode(ws) != "signed":
        return None
    if not at_terminal:
        die("the move to the new layout is signed here: a person runs `specmaker update` in a terminal of their own", code=3)
    return who_signs(None, today())


def sign_move(ws: Workspace, move: Move, was: str, signer: Signer | None, name: str) -> dict[Path, str]:
    """`name`: who confirms it in unsigned mode. Returns the statement, and its signature in signed mode, ready to be written."""
    said = Moved.model_validate({
        "format": 1, "was": was, "line": LINE, "release": VERSION, "repo": repo_identity(ws, ""), "mode": "signed" if signer else "unsigned",
        "by": signer[0].id if signer else "", "name": signer[0].name if signer else name, "at": now(), "agents": agents_around(), **move.said})
    f = moved_file(ws)
    with TemporaryDirectory(prefix="specmaker-move-") as d:
        new = Path(d) / f.name
        write_text(new, json.dumps(said.model_dump(), indent=2, ensure_ascii=False) + "\n")
        if signer:
            who, key, signers = signer
            print(f"Signing with {key}" + (" (touch your key when it blinks)" if who.hardware else ""))
            if not make_signature(new, key) or not verify_signature(new, who.id, signers)[0]:
                die(f"{MOVED} was not signed, so nothing was changed", code=3)
        return {f: read(new), **({sig_file(f): read(sig_file(new))} if signer else {})}

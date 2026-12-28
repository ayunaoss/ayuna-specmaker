"""Commands: new, list, set, phase."""

from __future__ import annotations

import argparse
import json
import uuid

from ..approvals.mode import project_mode
from ..approvals.statement import chain
from ..asks.agreed import agree
from ..checks.closing import check_unsigned, note_accepted
from ..checks.reviews import PRESETS, project_preset
from ..evidence.code import open_repo
from ..git.compare import first_start
from ..git.states import NoComparison, Repo
from ..model.attempts import Attempt, attempts
from ..model.blocks import README
from ..model.header import refresh_head
from ..model.oldrecords import drop_old
from ..model.record import record_path, split_record
from ..model.state import FORMAT, State
from ..phases import gate, next_step
from ..roadmap import living_roadmap, milestone_of, roadmap_progress
from ..sizing import DEFAULT_APPETITE, whole_number
from ..util import CHANGE_ID_RE, STATE_FILE, TEMPLATES, TRACKS, VERSION, die, now, read
from ..workspace import Change, Workspace


def cmd_new(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    cid = a.id
    if not CHANGE_ID_RE.fullmatch(cid) or len(cid) > 64:
        die("change id must be kebab-case, at most 64 chars (e.g. add-sso-login)")
    appetite = DEFAULT_APPETITE[a.track] if a.appetite is None else a.appetite
    if appetite < 1:
        die("--appetite must be at least 1 sprint")
    last = None
    if a.again:
        of, last, cid = next_attempt(ws, cid)
    d = ws.changes / cid
    if d.exists():
        die(f"change '{cid}' already exists")
    used = next((a for found in attempts(ws).values() for a in found if a.id == cid), None)
    if used or record_path(ws, cid).exists():
        die(f"'{cid}' was used before, and an ID is used once: pick another one"
            + (f", or start the dropped feature again: `new {cid} --again`" if used and used.state in ("dropped", "old") else ""))
    if not (ws.design / README).is_file():
        die("docs/design/README.md is missing: run `specmaker init`")
    for sub in ("reviews", "sprints"):
        (d / sub).mkdir(parents=True)
    state = {
        "format": FORMAT, "id": cid, "title": a.title or (of if last else cid).replace("-", " ").capitalize(), "track": a.track,
        "kind": a.kind, "mode": project_mode(ws), "phase": "ideate" if a.track == "full" else "propose", "created": now(),
        "change_uid": uuid.uuid4().hex, "specmaker": VERSION, "appetite": appetite,
        "attempt_of": of if last else None, "start": starting_point(ws),
        "ideate_first": a.track == "full",      # sections 6 to 8 wait until ideate is finished
    }
    state = State.model_validate(state).model_dump()
    (d / STATE_FILE).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    ch = Change(ws, d)
    ch.log("created", f"track={a.track}")
    f = record_path(ws, cid)
    f.parent.mkdir(parents=True, exist_ok=True)
    body = split_record(read(TEMPLATES / f"record-{a.track}.md"))[1]
    f.write_text(f"# {cid}\n\n{body}", encoding="utf-8")
    save_with_head(ch)
    if last and last.state == "old":
        drop_old(ws, last.id, f"started again as {cid}", cid)
    print(f"created {d.relative_to(ws.project)}/ (track={a.track}, phase={ch.phase})\n"
          f"record: {f.relative_to(ws.project)}")
    print(f"appetite: at most {appetite} sprint(s)" + (" (the default)" if a.appetite is None else "")
          + f"; agree it with the user before the design is approved (`set {cid} appetite <sprints>`)")
    return 0


def next_attempt(ws: Workspace, name: str) -> tuple[str, Attempt, str]:
    """(feature, its last attempt, the new ID) for a dropped feature, or one never built in a former workspace, that is started again."""
    found = attempts(ws)
    feature = next((f for f, tries in found.items() if f == name or any(x.id == name for x in tries)), None)
    if not feature:
        die(f"'{name}' was never started: `new {name}`")
    last = found[feature][-1]
    if last.state not in ("dropped", "old"):
        die(f"'{last.id}' is {last.state}; only a dropped feature is started again")
    n = 1 + max([1, *(x.number for x in found[feature] if x.id != feature)])
    while record_path(ws, f"{feature}-{n}").exists() or (ws.changes / f"{feature}-{n}").exists():
        n += 1
    return feature, last, f"{feature}-{n}"


def save_with_head(c: Change) -> None:
    """Save the state, and show it in the header of the record."""
    ms = milestone_of(roadmap_progress(c.ws, living_roadmap(c.ws)[0]), c.feature)
    c.state["epic"] = ms["name"] if ms else None
    c.save()
    refresh_head(c)


def cmd_list(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    ids = ws.change_ids()
    if a.json:
        print(json.dumps([{"id": i, "phase": ws.change(i).phase, "track": ws.change(i).track} for i in ids], indent=2))
        return 0
    if not ids:
        print("no active changes")
    for i in ids:
        c = ws.change(i)
        print(f"{i:40s} {c.phase:9s} {c.track:5s} {c.state['title']}")
    arch = sorted(p.name for p in ws.archive.iterdir() if p.is_dir()) if ws.archive.is_dir() else []
    if arch and not a.json:
        print(f"\n{len(arch)} archived: " + ", ".join(arch[-5:]) + (" ..." if len(arch) > 5 else ""))
    return 0


def cmd_set(a: argparse.Namespace) -> int:
    c = Workspace.locate(a.root).change(a.id)
    SETTERS.get(a.key, _unknown)(c, a.value.strip())
    c.log("set", f"{a.key}={a.value}")
    save_with_head(c)
    print(f"{a.id}: {a.key} = {a.value}")
    return 0


def _unknown(_c: Change, _value: str) -> None:
    die(f"settable keys: {', '.join(SETTERS)}")


def _before_approval(c: Change, key: str) -> None:
    if c.state["approval"] or c.state["sprints"]:
        die(f"{key} can't change after the design was approved or agreed: `amend` first")


def _set_kind(c: Change, value: str) -> None:
    if value not in ("code", "docs"):
        die("kind must be code or docs")
    _before_approval(c, "kind")
    c.state["kind"] = value


def _set_skip(c: Change, value: str) -> None:
    _before_approval(c, "skip_specs")
    c.state["skip_specs"] = value.lower() in ("1", "true", "yes")


def _set_mode(c: Change, value: str) -> None:
    if value == "unsigned":
        die(f"loosening is a person's decision: `ask {c.id} mode unsigned --reason \"...\"`")
    if value != "signed":
        die("mode must be signed (or unsigned, with `ask`)")
    if chain(c) and c.state["mode"] == "unsigned":
        die("earlier decisions on this change aren't signed; write 'Human gates: signed' into project.md, and the next ones are")
    c.state["mode"] = "signed"


def _set_preset(c: Change, value: str) -> None:
    order = list(PRESETS)
    least = "quick" if c.track == "lite" else project_preset(c)
    if value not in order or order.index(value) < order.index(least):
        die(f"preset must be {' or '.join(order[order.index(least):])}: a change may only get a stronger review than its default ({least})")
    c.state["preset"] = value


def _set_appetite(c: Change, value: str) -> None:
    if whole_number(value) is None or value != str(whole_number(value)):
        die("appetite is a whole number of sprints, at least 1")
    c.state["appetite"] = int(value)
    if c.state["approval"] and c.state["approval"]["appetite"] != int(value):
        print(f"it was {c.state['approval']['status']} with {c.state['approval']['appetite']}: `ask {c.id} design`, then a person signs")


def _set_depends(c: Change, value: str) -> None:
    deps = [x.strip() for x in value.split(",") if x.strip()]
    if c.id in deps:
        die("a change cannot depend on itself")
    c.state["depends_on"] = deps


def _set_title(c: Change, value: str) -> None:
    c.state["title"] = value


def _set_track(c: Change, value: str) -> None:
    if value not in TRACKS:
        die("track must be full or lite")
    if c.state["approval"]:
        die("the track can't change after the design was approved or agreed: `amend` first")
    if value == "lite" and chain(c):
        die("a change with signed decisions stays on the full track")
    if c.state["appetite"] == DEFAULT_APPETITE[c.track] != DEFAULT_APPETITE[value]:   # still the old track's default
        c.state["appetite"] = DEFAULT_APPETITE[value]
        print(f"appetite: now {c.state['appetite']} sprint(s), the {value} track's default; `set {c.id} appetite <sprints>` changes it")
    c.state["track"] = value
    # the full track opens with ideate, the lite track has none. What is written stays, and is reviewed again
    to = ("ideate" if value == "full" and c.phase in ("propose", "accredit", "scrum") and not c.state["ideate_done"]
          else "propose" if value == "lite" and c.phase == "ideate" else None)
    if to:
        c.log("phase", f"{c.phase} -> {to} (track {value})")
        print(f"{c.id}: phase {c.phase} -> {to}, because the {value} track "
              + ("opens with sections 1 to 5 (skill: specmaker-ideate)" if to == "ideate" else "has no ideate phase"))
        c.state["phase"] = to
    c.state["ideate_first"] = False


SETTERS = {"title": _set_title, "track": _set_track, "kind": _set_kind, "preset": _set_preset, "appetite": _set_appetite,
           "depends_on": _set_depends, "skip_specs": _set_skip, "mode": _set_mode}


def cmd_phase(a: argparse.Namespace) -> int:
    c = Workspace.locate(a.root).change(a.id)
    lines: list[str] = []
    accepted: dict = {}
    if a.agreed is not None:
        if a.target != "sprint" or c.phase != "scrum":
            die(f"--agreed goes with `phase {c.id} sprint`, from scrum (the change is in {c.phase})")
        try:
            rep, lines = agree(c, " ".join(a.agreed.split()), a.accept, open_repo(c.ws))
        except NoComparison as e:
            die(f"Git can't tell what changed: {e}")
        if rep.ok:
            rep.extend(gate(c, a.target))
    else:
        rep = gate(c, a.target)
        if a.target == "retro" and rep.ok:
            unsigned, accepted = check_unsigned(c, a.accept, f"phase {c.id} retro")
            rep.extend(unsigned)
        elif a.accept:
            die("--accept goes with --agreed, or with retro")
    print(rep.render(f"gate {c.phase} -> {a.target}"))
    if not rep.ok:
        return 1
    note_accepted(c, accepted)
    prev = c.phase
    c.state["phase"] = a.target
    if prev == "ideate":
        c.state.update(ideate_done=True, ideate_first=False)
    c.log("phase", f"{prev} -> {a.target}")
    save_with_head(c)
    print("\n".join([*lines, f"{c.id}: phase {prev} -> {a.target}", f"next: {next_step(c).replace('<id>', c.id)}"]))
    return 0


def starting_point(ws: Workspace) -> dict | None:
    """Where the code stood when the change began."""
    try:
        start = first_start(Repo(ws))
    except NoComparison:
        return None
    return {"commit": start.commit, "on_main": start.on_main}

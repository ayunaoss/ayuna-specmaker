"""Command: set, which changes a setting of a change."""

from __future__ import annotations

import argparse

from ..approvals.statement import chain, last_statement
from ..checks.reviews import PRESETS, project_preset
from ..kinds import TRACK_OF, add_spike_row, reshape
from ..model.header import refresh_head
from ..model.record import OF_KIND
from ..model.roadmap import ROADMAP_FILE, epic_of
from ..model.state import DESIGNS
from ..model.workspace import Change, Workspace
from ..rows import signed_plan, uncovered
from ..sizing import DEFAULT_APPETITE
from ..util import TRACKS, die, whole_number


def save_with_head(c: Change) -> None:
    """Save the state, and show it in the header of the record. Once there is a statement, the epic is what it says."""
    said = last_statement(c)
    c.state["epic"] = said.epic if said else epic_of(c.ws, c.feature)
    c.save()
    refresh_head(c)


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
    if value not in OF_KIND:
        die(f"kind must be {', '.join(OF_KIND)}")
    _before_approval(c, "kind")
    if value == c.kind:
        die(f"it is {value} already")
    if "build" in (value, c.kind):
        die("a `build` change has a build file instead of a record, so no other kind becomes one, and it becomes no other: start a new change")
    track = TRACK_OF.get(value, c.track)
    if track == "lite" and chain(c):
        die("a change with signed decisions stays on the full track, and a spike is lite")
    was, aside = c.kind, reshape(c, value, track)
    c.state.update(kind=value, **({"ideate_done": False} if value in DESIGNS and was not in DESIGNS else {}))      # no challenger has seen it as code or a design
    if track != c.track:
        _switch_track(c, track)
    # a full design begins with the challenger, unless it had one as another kind
    to = "ideate" if value == "roadmap" or (value in DESIGNS and was not in DESIGNS and track == "full") else "propose" if c.phase in ("accredit", "scrum") else c.phase
    if to != c.phase:
        c.log("phase", f"{c.phase} -> {to} (kind {value})")
        c.state.update(phase=to, **({"ideate_done": False} if to == "ideate" else {}))
    print(f"the record has the sections of a {value} change now" + (f"; what it has no place for is in {', '.join(aside)}" if aside else ""))
    if was == "roadmap" and (left := uncovered(c.ws)):
        print(f"note: {ROADMAP_FILE} still has edits that nobody signed: {', '.join(left)}; take them out, or a change of kind `roadmap` signs them")
    if value == "spike" and (added := add_spike_row(c)):
        print(added)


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


def _set_title(c: Change, value: str) -> None:
    c.state["title"] = value


def _set_track(c: Change, value: str) -> None:
    if value not in TRACKS:
        die("track must be full or lite")
    if c.kind in TRACK_OF:
        die(f"a {c.kind} change is always on the {TRACK_OF[c.kind]} track")
    if c.state["approval"]:
        die("the track can't change after the design was approved or agreed: `amend` first")
    if value == "lite" and chain(c):
        die("a change with signed decisions stays on the full track")
    _switch_track(c, value)


def _switch_track(c: Change, value: str) -> None:
    planned = c.feature in signed_plan(c.ws).rows           # then the figure comes from its row
    if not planned and c.state["appetite"] == DEFAULT_APPETITE[c.track] != DEFAULT_APPETITE[value]:   # still the old track's default
        c.state["appetite"] = DEFAULT_APPETITE[value]
        print(f"appetite: now {c.state['appetite']} sprint(s), the {value} track's default; `set {c.id} appetite <sprints>` changes it")
    c.state["track"] = value
    # the full track opens with ideate, the lite track has none. What is written stays, and is reviewed again
    to = ("ideate" if value == "full" and c.phase in ("propose", "accredit", "scrum") and not c.state["ideate_done"]
          else "propose" if value == "lite" and c.phase == "ideate" else None)
    if to:
        c.log("phase", f"{c.phase} -> {to} (track {value})")
        print(f"{c.id}: phase {c.phase} -> {to}, because the {value} track "
              + ("opens with sections 1 to 5" if to == "ideate" else "has no ideate phase"))
        c.state["phase"] = to


SETTERS = {"title": _set_title, "track": _set_track, "kind": _set_kind, "preset": _set_preset, "appetite": _set_appetite,
           "skip_specs": _set_skip, "mode": _set_mode}

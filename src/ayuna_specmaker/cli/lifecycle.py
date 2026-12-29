"""Command: new, which starts a change."""

from __future__ import annotations

import argparse
import json
import uuid

from ..approvals.mode import project_mode
from ..git.compare import first_start
from ..git.states import NoComparison, Repo
from ..kinds import TRACK_OF, add_spike_row, row_refused, template
from ..model.attempts import Attempt, archived_changes, attempts
from ..model.blocks import README
from ..model.ledger import kept
from ..model.oldrecords import drop_old
from ..model.record import record_path
from ..model.state import FORMAT, State
from ..model.workspace import Change, Workspace, append_ledger
from ..rows import plan_now, signed_plan, statements
from ..sizing import DEFAULT_APPETITE
from ..spikes import kind_of
from ..util import CHANGE_ID_RE, STATE_FILE, VERSION, die, now
from .settings import save_with_head


def cmd_new(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    cid = a.id
    if not CHANGE_ID_RE.fullmatch(cid) or len(cid) > 64:
        die("change id must be kebab-case, at most 64 chars (e.g. add-sso-login)")
    last, of = None, cid
    if a.again:
        of, last, cid = next_attempt(ws, cid)
    a.kind = a.kind or kind_of(ws, of, plan_now(ws).rows) or "code"
    track = a.track or TRACK_OF.get(a.kind, "full")
    if track != TRACK_OF.get(a.kind, track):
        die(f"a {a.kind} is always on the {TRACK_OF[a.kind]} track")
    if why := row_refused(ws, of):
        die(why)
    row = signed_plan(ws).rows.get(of)
    appetite = a.appetite if a.appetite is not None else row.sprints if row else DEFAULT_APPETITE[track]
    if appetite < 1:
        die("--appetite must be at least 1 sprint")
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
        "format": FORMAT, "id": cid, "title": a.title or of.replace("-", " ").capitalize(), "track": track,
        "kind": a.kind, "mode": project_mode(ws), "phase": "ideate" if track == "full" else "propose", "created": now(),
        "change_uid": uuid.uuid4().hex, "specmaker": VERSION, "appetite": appetite,
        "attempt_of": of if last else None, "start": starting_point(ws),
        "ideate_first": track == "full",      # sections 6 to 8 wait until ideate is finished
    }
    state = State.model_validate(state).model_dump()
    (d / STATE_FILE).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    ch = Change(ws, d)
    ch.log("created", f"track={track}")
    f = record_path(ws, cid)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f"# {cid}\n\n{template(a.kind, track)}", encoding="utf-8")
    added = add_spike_row(ch) if a.kind == "spike" else ""
    copied = copy_kept(ch)
    save_with_head(ch)
    if last and last.state == "old":
        drop_old(ws, last.id, f"started again as {cid}", cid)
    print(f"created {d.relative_to(ws.project)}/ ({'' if a.kind == 'code' else f'kind={a.kind}, '}track={track}, phase={ch.phase})\n"
          f"record: {f.relative_to(ws.project)}")
    for line in (added, f"ledger: copied {copied} decision(s) to keep something, from the roadmap change that planned this" if copied else ""):
        print(line, end="\n" if line else "")
    if a.kind == "roadmap":
        return 0
    print(f"appetite: at most {appetite} sprint(s)" + ("" if a.appetite is not None else " (from its row of the roadmap)" if row else " (the default)")
          + f"; agree it with the user before the design is approved (`set {cid} appetite <sprints>`)")
    return 0


def copy_kept(c: Change) -> int:
    """What the user kept against a challenge when the roadmap was made isn't argued again (design 4.1)."""
    signed = {s.change for s in statements(c.ws) if s.roadmap and s.roadmap.rows.get(c.feature)}
    folders = [*(c.ws.archive / folder for cid, folder, _ in archived_changes(c.ws) if cid in signed), *(c.ws.changes / x for x in c.ws.change_ids() if x in signed)]
    said = [(of.id, x) for d in folders if (of := Change(c.ws, d)).kind == "roadmap" for x in kept(of)]
    for of_id, x in said:
        append_ledger(c, "kept", f"{x} (from {of_id})")
    return len(said)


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


def starting_point(ws: Workspace) -> dict | None:
    """Where the code stood when the change began."""
    try:
        start = first_start(Repo(ws))
    except NoComparison:
        return None
    return {"commit": start.commit, "on_main": start.on_main}

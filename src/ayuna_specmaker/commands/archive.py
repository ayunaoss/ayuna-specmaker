"""Command: archive, which updates the master design with a finished change, or drops an unfinished one."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from ..approvals.statement import approved, not_committed
from ..approvals.verify import check_approvals
from ..asks.common import PENDING
from ..asks.drop import decided
from ..checks.changes import check_changes, updated_master
from ..checks.closing import check_unsigned, note_accepted
from ..git.compare import differ
from ..git.states import NoComparison, Repo
from ..git.without import left_over
from ..model.attempts import unmet_needs
from ..model.blocks import README
from ..model.design_files import unapproved
from ..model.header import read_head, superseded, write_head
from ..model.master import Known, base_hashes, load_master
from ..model.oldrecords import drop_old, load_old, never_built
from ..model.record import decisions, load_record, record_path, split_record
from ..phases import OPEN
from ..roadmap import living_roadmap, milestone_of, roadmap_progress
from ..specs import check_removals
from ..system.check import check_system
from ..util import Report, die, read, today
from ..workspace import Change, Workspace
from .finish import Texts, finish, saved, taken


def cmd_archive(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    if a.dropped is not None:
        return drop(ws, a)
    c = ws.change(a.id)
    if c.phase != "retro":
        die(f"change is in phase '{c.phase}'; archive happens after retro")
    if not c.p("retro.md").is_file() and not a.dry_run:
        die("retro.md is missing (a --dry-run works without it)")
    dest = ws.archive / f"{today()}-{c.id}"
    rep = archive_problems(c)
    unsigned, accepted = check_unsigned(c, a.accept, f"archive {c.id}")
    rep.extend(unsigned)
    if taken(dest) and not a.dry_run:
        rep.err("archive", f"{dest.relative_to(ws.project)} already exists; rename or remove it first (nothing was changed)")
    if not rep.ok:
        print(rep.render("archive preconditions"))
        return 1
    texts, log = master_update(c)
    print("\n".join(log) or "no design changes")
    ms = milestone_of(roadmap_progress(ws, living_roadmap(ws)[0]), c.feature)
    completes = ms and all(r["state"] == "archived" for r in ms["changes"] if r["id"] != c.feature)
    if a.dry_run:
        print("dry run: nothing written" + (f"; this would complete milestone '{ms['name']}'" if completes else ""))
        return 0
    before = saved(c)
    note_accepted(c, accepted)
    finish(c, texts, dest, "archive", f"{len(log)} design block(s)", before)
    print(f"archived to {dest.relative_to(ws.project)}")
    if completes:
        print(f"milestone '{ms['name']}' complete")
    return 0


def archive_problems(c: Change) -> Report:
    rep = check_changes(c)
    if not (c.ws.design / README).is_file():
        rep.err(README, "is missing: restore it from Git")
    rep.extend(check_approvals(c))
    rep.extend(check_removals(c))
    rep.extend(check_system(c, disk=True))
    rep.extend(unapproved(c))
    if c.p(PENDING).is_file():
        rep.err(PENDING, f"a question still waits for a decision: a person runs `sign {c.id}`, or delete the file")
    if waiting := not_committed(c):
        rep.err("approvals", f"commit the last decision first ({', '.join(waiting)})")
    for cid, r in sorted(c.state["requests"].items()):
        if r["status"] in OPEN:
            rep.err("requests", f"{cid} is still '{r['status']}'; decide or apply it before archiving")
    for _, why in unmet_needs(c):
        rep.err("depends_on", why)
    base, now_base = (c.state["approval"] or {}).get("base", {}), base_hashes(c)
    for name, old in base.items():
        if now_base.get(name) != old:
            page, _, block = name.partition("#")
            rep.err("base drift", f"'{block}' on {page} changed since the design was approved (another change archived?); "
                    f"take it in as a request (`cr add`, `ask {c.id} request ... --outcome amend`), `amend`, and "
                    f"update section 8 against the current text")
    for page, odd in load_master(c.ws).odd.items():
        rep.err(page, f"line {odd[0][0]}: {odd[0][1]}; repair the master first")
    return rep


def master_update(c: Change) -> tuple[Texts, list[str]]:
    """The master and the headers after this change, checked but not written."""
    ws = c.ws
    pages, log, problems = updated_master(ws, load_record(c), c.id, open_departures(c))
    if problems:
        die("the updated master would not be right; nothing was written:\n  " + "\n  ".join(problems))
    texts: Texts = {ws.design / p: t for p, t in pages.items()}
    texts |= {f: write_head(title, rows) + split_record(read(f))[1] for f, title, rows in superseded_heads(c)}
    return texts, log


def open_departures(c: Change) -> list[Known]:
    """Accepted differences from section 8 that no later sprint resolved. The master shows them as known."""
    said = [s.sprint for _, s in approved(c, "sprint") if s.sprint and c.state["sprints"][str(s.sprint.n)]["status"] == "signed-off"]
    return [Known(d.page, d.key, d.text) for d in said[-1].departures] if said else []


def superseded_heads(c: Change) -> list[tuple[Path, str, dict[str, str]]]:
    """(file, title, header) of each record with a decision that this change replaces."""
    out = []
    for cid in sorted({cid for d in decisions(load_record(c)) for cid, _ in d.supersedes}):
        f = record_path(c.ws, cid)
        title, rows = read_head(read(f)) if f.is_file() else ("", {})
        if not rows:
            die(f"{f.relative_to(c.ws.project)} is missing, or its header was edited by hand: restore it from Git; nothing was written")
        out.append((f, title, {**rows, "Superseded decisions": superseded(c.ws, cid, c.id)}))
    return out


def drop(ws: Workspace, a: argparse.Namespace) -> int:
    """Delete a draft that nobody decided anything on, or mark an old record as Dropped. The rest is `ask <id> drop`."""
    reason = " ".join(a.dropped.split())
    if not reason:
        die("--dropped needs the reason")
    if a.id not in ws.change_ids() and a.id in load_old(ws):
        if a.id not in never_built(ws):
            die(f"'{a.id}' is an old record that was built or is dropped already")
        if not a.dry_run:
            drop_old(ws, a.id, reason)
        print(f"{a.id}: old record {'would be ' if a.dry_run else ''}marked Dropped")
        return 0
    c = ws.change(a.id)
    if decided(c):
        die(f"a person signed or agreed something on '{c.id}', so ending it is a decision too: `ask {c.id} drop --reason \"...\"`")
    try:
        repo = Repo(ws)
        left = left_over(repo, None) if not repo.on_main() else []
    except NoComparison as e:
        die(f"can't tell which files this change touched: {e}")
    if left:
        die("these files differ from what they would be without the change; put back what belongs to it first:\n  " + "\n  ".join(left[:40]))
    for f in (f.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace") for f in changed_since_new(c)):
        print(f"note: {f} changed on main since this draft began; if that belongs to the draft, take it back yourself")
    if a.dry_run:
        print(f"dry run: {a.id} would be deleted")
        return 0
    shutil.rmtree(c.dir)
    record_path(ws, c.id).unlink(missing_ok=True)
    print(f"{c.id}: the draft is deleted ({reason}); its ID is free again")
    return 0


def changed_since_new(c: Change) -> list[str]:
    """On main nothing tells a draft's own code from a teammate's, so the person is told what changed there."""
    start = c.state["start"] or {}
    try:
        repo = Repo(c.ws)
        return differ(repo, repo.files_on_disk(), repo.files(start["commit"])) if start.get("on_main") and repo.on_main() else []
    except NoComparison:
        return []

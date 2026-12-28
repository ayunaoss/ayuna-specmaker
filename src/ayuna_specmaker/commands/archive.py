"""Command: archive, which updates the master design with a finished change, or drops an unfinished one."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

from ..approvals import check_approvals, confirm_human, decision_records, gate_cmdline
from ..checks.changes import check_changes, updated_master
from ..git.compare import Start, differ
from ..git.states import NoComparison, Repo
from ..git.without import left_over, merged_steps
from ..model.attempts import unmet_needs
from ..model.blocks import README
from ..model.design_files import lock_drift
from ..model.header import build_head, read_head, superseded, write_head
from ..model.master import base_hashes, load_master
from ..model.oldrecords import drop_old, load_old, never_built
from ..model.record import decisions, load_record, record_path, split_record
from ..roadmap import living_roadmap, milestone_of, roadmap_progress
from ..specs import check_removals
from ..system.check import check_system
from ..util import STATE_FILE, Report, die, now, read, today, write_text
from ..workspace import Change, Workspace, append_ledger

Texts = dict[Path, str | None]              # what to write; None deletes the file


def cmd_archive(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root)
    if a.accept and not a.dropped:
        die("--accept belongs to --dropped")
    if a.dropped is not None:
        return drop(ws, a)
    c = ws.change(a.id)
    if c.phase != "retro":
        die(f"change is in phase '{c.phase}'; archive happens after retro")
    if not c.p("retro.md").is_file() and not a.dry_run:
        die("retro.md is missing (a --dry-run works without it)")
    dest = ws.archive / f"{today()}-{c.id}"
    rep = archive_problems(c)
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
    finish(c, texts, dest, "archive", f"{len(log)} design block(s)")
    print(f"archived to {dest.relative_to(ws.project)}")
    if completes:
        print(f"milestone '{ms['name']}' complete")
    return 0


def taken(dest: Path) -> bool:
    """Git keeps no empty folders, so one left behind by a reverted archive commit doesn't count."""
    return dest.exists() and (not dest.is_dir() or any(not f.is_dir() for f in dest.rglob("*")))


def archive_problems(c: Change) -> Report:
    rep = check_changes(c)
    if not (c.ws.design / README).is_file():
        rep.err(README, "is missing: restore it from Git")
    rep.extend(check_approvals(c))
    rep.extend(check_removals(c))
    rep.extend(check_system(c, disk=True))
    if drift := lock_drift(c):
        rep.err("lock", "design changed after accreditation: " + ", ".join(drift) + "; `amend` and re-accredit first")
    for cid, r in sorted(c.state.get("requests", {}).items()):
        if r.get("status") in ("parked", "amend", "applying"):
            rep.err("requests", f"{cid} is still '{r['status']}'; decide or apply it before archiving")
    for _, why in unmet_needs(c):
        rep.err("depends_on", why)
    base, now_base = (c.state.get("accreditation") or {}).get("base", {}), base_hashes(c)
    for name, old in base.items():
        if now_base.get(name) != old:
            page, _, block = name.partition("#")
            rep.err("base drift", f"'{block}' on {page} changed since accreditation (another change archived?); "
                    f"re-check section 8 against the current text, then `amend` and re-accredit")
    for page, odd in load_master(c.ws).odd.items():
        rep.err(page, f"line {odd[0][0]}: {odd[0][1]}; repair the master first")
    return rep


def master_update(c: Change) -> tuple[Texts, list[str]]:
    """The master and the headers after this change, checked but not written."""
    ws = c.ws
    pages, log, problems = updated_master(ws, load_record(c), c.id)
    if problems:
        die("the updated master would not be right; nothing was written:\n  " + "\n  ".join(problems))
    texts: Texts = {ws.design / p: t for p, t in pages.items()}
    texts |= {f: write_head(title, rows) + split_record(read(f))[1] for f, title, rows in superseded_heads(c)}
    return texts, log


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


Saved = dict[Path, bytes]


def saved(c: Change) -> Saved:
    """The files in the change folder that finishing it touches."""
    return {f: f.read_bytes() for f in (c.dir / STATE_FILE, c.p("ledger.md"), *c.p("approvals").glob("*")) if f.is_file()}


def finish(c: Change, texts: Texts, dest: Path, event: str, detail: str, before: Saved | None = None, note: str = "") -> None:
    """Write the files and move the change folder as one unit: on any failure every written file is put back and the
    change folder stays as it was, `before` a person decided."""
    before = before or saved(c)
    c.state["phase"] = "archived"
    c.log(event, detail)
    f = record_path(c.ws, c.id)
    texts = {**texts, f: build_head(c) + split_record(read(f))[1]}
    old = {t: t.read_bytes() if t.is_file() else None for t in texts}
    done: list[Path] = []
    try:
        if note:
            append_ledger(c, "decision", note)
        for target, text in texts.items():
            done.append(target)
            if text is None:
                target.unlink()
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            write_text(target, text)
        c.save()
        c.ws.archive.mkdir(parents=True, exist_ok=True)
        if dest.is_dir():
            shutil.rmtree(dest)                                        # only empty folders: see taken()
        os.rename(c.dir, dest)
    except BaseException as e:  # noqa: BLE001 - whatever stops it, even Ctrl-C, the files are put back
        stuck = [str(t.relative_to(c.ws.project)) for t in done if not _put_back(t, old[t])]
        if c.dir.is_dir():
            for f in saved(c).keys() - before.keys():
                f.unlink()
            for f, was in before.items():
                f.write_bytes(was)
        die(f"{event} failed ({type(e).__name__}: {e}); " + (
            f"these files could not be put back, restore them from Git: {', '.join(stuck)}" if stuck else
            "everything was put back, nothing changed"))


def _put_back(target: Path, was: bytes | None) -> bool:
    try:
        for f in (target.with_name(target.name + ".specmaker-tmp"), *((target,) if was is None else ())):
            with contextlib.suppress(FileNotFoundError, NotADirectoryError):
                f.unlink()
        if was is not None:
            target.write_bytes(was)
    except OSError:
        return False
    return True


def drop(ws: Workspace, a: argparse.Namespace) -> int:
    """End a change that will not be built. The master stays as it is, and the roadmap row is free again."""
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
    if not record_path(ws, c.id).is_file():
        die(f"{record_path(ws, c.id).relative_to(ws.project)} is missing: restore it from Git")
    if drift := lock_drift(c):
        die(f"the design was changed after its approval: {', '.join(drift)}; put it back, or `amend` first")
    accepted = check_reverted(c, accepted_files(a.accept or []))
    decided = decision_records(c) or any(c.p("approvals").glob("*")) or any(
        h.get("event") == "accredit" for h in c.state.get("history", []))
    if not decided:
        for f in (f.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace") for f in changed_since_new(c)):
            print(f"note: {f} changed on main since this draft began; if that belongs to the draft, take it back yourself")
    if a.dry_run:
        print(f"dry run: {a.id} would be {'archived as Dropped, and its record stays' if decided else 'deleted'}")
        return 0
    if not decided:
        shutil.rmtree(c.dir)
        record_path(ws, c.id).unlink(missing_ok=True)
        print(f"{c.id}: the draft is deleted ({reason}); its ID is free again")
        return 0
    dest = ws.archive / f"{today()}-{c.id}"
    if taken(dest):
        die(f"{dest.relative_to(ws.project)} already exists; rename or remove it first (nothing was changed)")
    parts = ["archive", c.id, "--dropped", reason, *(x for f, why in accepted.items() for x in ("--accept", f"unchanged:{f}", why))]
    before = saved(c)
    by, via, ctx = confirm_human(ws, f"DROP change '{c.id}': {reason}" + (
        f" ACCEPTING as they are: {', '.join(accepted)}" if accepted else ""), a.by, gate_cmdline(ws, *parts), c,
        {"action": "drop", "reason": reason, "accepted": accepted})
    c.state["dropped"] = {"reason": reason, "accepted": accepted, "by": by, "via": via, "at": now(), "context": ctx}
    finish(c, {}, dest, "drop", reason, before, f"change dropped by {by} (via {via}): {reason}"
           + "".join(f"; {f} accepted as it is: {why}" for f, why in accepted.items()))
    print(f"{c.id}: dropped; archived to {dest.relative_to(ws.project)}, and its record stays, marked Dropped")
    return 0


def changed_since_new(c: Change) -> list[str]:
    """On main nothing tells a draft's own code from a teammate's, so the person is told what changed there."""
    start = c.state.get("start") or {}
    try:
        repo = Repo(c.ws)
        return differ(repo, repo.files_on_disk(), repo.files(start["commit"])) if start.get("on_main") and repo.on_main() else []
    except NoComparison:
        return []


def accepted_files(pairs: list[list[str]]) -> dict[str, str]:
    out = {}
    for what, why in pairs:
        kind, _, name = what.partition(":")
        if kind != "unchanged" or not name or not why.strip():
            die("--accept takes unchanged:<file> and the reason, e.g. --accept unchanged:src/app.py \"kept: others use it\"")
        if not name.isprintable():
            die("--accept can't record a file name with characters that aren't text: rename the file first")
        out[name] = " ".join(why.split())
    return out


def first_start(c: Change) -> Start | None:
    """Where the code stood when this design was first approved, also when it was reopened since."""
    for acc in (*c.state.get("superseded_accreditations", []), c.state.get("accreditation") or {}):
        if first := acc.get("start"):
            return Start(first["commit"], {}, first["on_main"])
    return None


def built_on_branch(c: Change) -> list[tuple[str, str, str, dict]]:
    """Per run of a sprint on a branch, the oldest first: its record, where it began, where the branch met main, and
    its own files."""
    found = [(json.loads(read(f)), f) for f in c.p("reviews").glob("sprint-*-run-*-files.json")]
    return [(f.relative_to(c.ws.project).as_posix(), r["began"], r["met_main"], r["own"])
            for r, f in sorted(found, key=lambda x: (datetime.fromisoformat(x[0]["at"]), x[1].name))]


def check_reverted(c: Change, accepted: dict[str, str]) -> dict[str, str]:
    """Refuses while any file differs from what it would be without the change. Returns what was accepted and needed."""
    built = [n for n, s in c.state.get("sprints", {}).items() if s.get("status") != "rewound"]
    if built:
        die(f"sprint {', '.join(sorted(built, key=int))} of '{c.id}' has built code: take it back first "
            f"(`rewind {c.id} --to change`)")
    try:
        repo = Repo(c.ws)
        left = left_over(repo, first_start(c), merged_steps(repo, built_on_branch(c)))
    except NoComparison as e:
        die(f"can't tell which files this change touched: {e}")
    if open_files := [f for f in left if f not in accepted]:
        die("these files differ from what they would be without the change:\n  " + "\n  ".join(open_files[:40])
            + "\nput back what belongs to this change. Never undo work of another change or a teammate: a person accepts such a "
              "file as it is with --accept unchanged:<file> \"<reason>\"")
    if extra := sorted(accepted.keys() - set(left)):
        die(f"nothing to accept: {', '.join(extra)} is as it would be without the change")
    return accepted

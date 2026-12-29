"""Moving a finished or dropped change into the archive, as one unit."""

from __future__ import annotations

import contextlib
import os
import shutil
from pathlib import Path

from ..model.header import build_head
from ..model.record import record_path, split_record
from ..model.workspace import Change, append_ledger
from ..util import STATE_FILE, die, read, write_text

Texts = dict[Path, str | None]              # what to write; None deletes the file
Saved = dict[Path, bytes]


def saved(c: Change) -> Saved:
    """The files in the change folder that finishing it touches."""
    return {f: f.read_bytes() for f in (c.dir / STATE_FILE, c.p("ledger.md"), c.p("pending.json"), *c.p("approvals").glob("*")) if f.is_file()}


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


def taken(dest: Path) -> bool:
    """Git keeps no empty folders, so one left behind by a reverted archive commit doesn't count."""
    return dest.exists() and (not dest.is_dir() or any(not f.is_dir() for f in dest.rglob("*")))

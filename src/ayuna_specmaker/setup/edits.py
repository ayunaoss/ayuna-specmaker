"""One change to a file of the project: whether it can be made, how it is shown, and making it. A person sees each one
first, except what `init` creates new (design 11.4)."""

from __future__ import annotations

import difflib
import os
import re
from pathlib import Path
from typing import NamedTuple

from ..model.workspace import Workspace, setting_line
from ..util import read


class Edit(NamedTuple):
    path: Path
    new: str | None                 # the text to write; None removes the file or the link
    what: str
    theirs: bool = False            # someone edited what would be replaced or removed
    settings: bool = False          # a settings file of a tool: `init` asks before it writes one
    link: str = ""                  # create this link instead of a file
    copy: str = ""                  # what to write in its place where no link can be made


class Plan(NamedTuple):
    edits: list[Edit]
    notes: list[str]                # what a person has to do by hand
    stuck: list[str]                # the notes about files that can't be brought up to date before someone corrects something

    def leave(self, why: str) -> None:
        self.notes.append(why)
        self.stuck.append(why)


def name_of(ws: Workspace, f: Path) -> str:
    return f.relative_to(ws.project).as_posix()


def inside(plan: Plan, ws: Workspace, f: Path) -> bool:
    """A link may lead out of the project; what is there isn't ours to change."""
    try:
        if not f.resolve().is_relative_to(ws.project.resolve()):
            plan.leave(f"{name_of(ws, f)} leads out of the project, so it is left alone")
            return False
        if (over := nearest(f)).is_dir() and not os.access(over, os.X_OK):
            raise PermissionError(over)
        return True
    except (OSError, RuntimeError):         # a closed folder, or links in a circle
        plan.leave(f"{name_of(ws, f)} can't be reached, so it was left alone: look at its links and permissions, and run this again")
    return False


def usable(plan: Plan, ws: Workspace, f: Path) -> bool:
    """Can this file be read and written? If not, a person hears why, and it isn't touched."""
    if not inside(plan, ws, f):
        return False
    try:
        why = _why_not(ws, f)
    except OSError:
        why = "can't be reached: look at its permissions"
    if why:
        plan.leave(f"{name_of(ws, f)} {why}, so it was left alone: correct that and run this again")
    return not why


def removable(plan: Plan, ws: Workspace, f: Path) -> bool:
    """Taking a file or a link away changes its folder."""
    if os.access(f.parent, os.W_OK | os.X_OK):
        return True
    plan.leave(f"{name_of(ws, f)} can't be removed: the permissions of its folder forbid it, so it was left alone: correct that and run this again")
    return False


def nearest(f: Path) -> Path:
    """The folder, or what stands in its place, below which `f` would be made."""
    return next(d for d in f.parents if os.path.lexists(d))


def _why_not(ws: Workspace, f: Path) -> str:
    over = nearest(f)
    if not over.is_dir():
        return f"can't be there, because {name_of(ws, over)} is no folder"
    if f.is_symlink() and not f.exists():
        return "is a link to nothing"
    if f.exists() and not f.is_file():
        return "is no file"
    if not os.access(f if f.exists() else over, os.W_OK):
        return "can't be written: its permissions forbid it"
    if f.exists():
        try:
            read(f)
        except UnicodeDecodeError:
            return "is not UTF-8 text"
    return ""


def raw(f: Path) -> str:
    """A file with the line endings that it has."""
    return f.read_bytes().decode("utf-8") if f.is_file() else ""


def like(text: str, old: str) -> str:
    """`text` with the line endings that most lines of `old` have."""
    return text.replace("\n", "\r\n") if 2 * old.count("\r\n") > old.count("\n") else text


def endings(text: str) -> str:
    return " and ".join(x for x, there in (("CRLF", "\r\n" in text), ("LF", re.search(r"(?<!\r)\n", text))) if there)


def show(ws: Workspace, e: Edit) -> str:
    name = e.path.relative_to(ws.project).as_posix()
    if e.link:
        was = f" (now it leads to {os.readlink(e.path)})" if e.path.is_symlink() else ""
        return f"{name} -> {e.link}{was}: {e.what}"
    if e.path.is_symlink() and e.new is None:
        return f"remove {name}: {e.what}"
    old = raw(e.path)
    head = f"{'remove' if e.new is None else 'change' if old else 'create'} {name}: {e.what}"
    if not old and e.new is not None and not e.settings:
        return head
    if e.new is None and not e.theirs:
        return head
    diff = difflib.unified_diff(old.splitlines(), (e.new or "").splitlines(), lineterm="", n=2)
    lines = [ln for ln in diff if not ln.startswith(("---", "+++"))]
    if old and e.new and endings(old) != endings(e.new):
        lines.insert(0, f"line endings: {endings(old)} -> {endings(e.new)}")
    return head + "\n" + "\n".join(f"    {ln}" for ln in lines)


def write(ws: Workspace, e: Edit) -> str:
    """Carry it out. Folders that this leaves empty go too, but no other file."""
    name = e.path.relative_to(ws.project).as_posix()
    if e.new is None:
        e.path.unlink()
        for d in e.path.parents:
            if d == ws.project or d.is_symlink() or any(d.iterdir()) or not os.access(d.parent, os.W_OK):
                break
            d.rmdir()
        return f"removed {name}"
    e.path.parent.mkdir(parents=True, exist_ok=True)
    if not e.link:
        there = e.path.exists()
        e.path.write_text(e.new, encoding="utf-8", newline="")
        return f"{'updated' if there else 'created'} {name}"
    if e.path.is_symlink():
        e.path.unlink()
    try:
        e.path.symlink_to(e.link, target_is_directory=True)
    except OSError:                         # Windows without the right to make links
        e.path.mkdir()
        (e.path / "SKILL.md").write_text(e.copy, encoding="utf-8")
        return f"created {name} as a copy, because this system refused the link"
    return f"created {name} -> {e.link}"


def put(text: str, heading: str, label: str, value: str) -> str:
    """project.md with this setting, which a new one gets under `## <heading>`."""
    entry = f"- {label}: {value}".rstrip()
    # a line inside a comment is no setting, so only the first one outside counts
    spans = [m.span() for m in re.finditer(r"<!--.*?-->", text, re.DOTALL)]

    def first(pattern: str) -> re.Match | None:
        return next((m for m in re.finditer(pattern, text) if not any(a <= m.start() < b for a, b in spans)), None)

    if hit := first(setting_line(label)):
        return text[:hit.start()] + entry + text[hit.end():]
    if m := first(rf"(?m)^## {heading}[ \t]*$"):
        end = next((x.start() for x in re.finditer(r"(?m)^## ", text) if x.start() > m.end() and not any(a <= x.start() < b for a, b in spans)), len(text))
        lines = [x for x in re.finditer(r"(?m)^[-*] .*$", text) if m.end() < x.start() < end and not any(a <= x.start() < b for a, b in spans)]
        at = lines[-1].end() if lines else m.end()
        return text[:at] + ("\n" if lines else "\n\n") + entry + (text[at:] or "\n")
    return text.rstrip() + f"\n\n## {heading}\n\n{entry}\n"

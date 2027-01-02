"""The code that a sprint is about: which files are its own, and fingerprints that tie evidence to their content
(design 8.1, 8.4). A commit ID would change with every rebase, and content doesn't."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from datetime import datetime

from ..approvals.statement import content, signed_code, signed_work, start_of
from ..git.compare import Code, Signed, Start, changed_after, in_order, is_code, last_signed, not_on, others_since, own_files
from ..git.history import blobs
from ..git.states import Content, Files, NoComparison, Repo
from ..model.archived import archived_changes
from ..model.blocks import CONTRACTS, IMPLEMENTATIONS, INDEX, component_of, component_page
from ..model.building import load_record
from ..model.record import decisions
from ..model.roadmap import ROADMAP_FILE
from ..model.shown import FILE, read_replaced, same_design
from ..model.workspace import Change, Workspace
from ..system.drafts import draft_files
from ..system.guarded import guarded_edits, with_gates
from ..util import STATE_FILE, die, digest, read


def open_repo(ws: Workspace) -> Repo:
    try:
        return Repo(ws)
    except NoComparison as e:
        die(f"specmaker needs Git to tell what changed: {e}")


def plain(content_of: Files | Code) -> dict[str, list[str] | None]:
    return {f: list(x) if x else None for f, x in sorted(content_of.items())}


def fingerprint(code: Files | Code) -> str:
    return digest(plain(code))[:16]


def all_code(repo: Repo, files: Files) -> Files:
    return {f: x for f, x in files.items() if is_code(repo, f)}


def signed_by_others(c: Change, work: bool = False) -> list[Signed]:
    """The signatures with code of every other change, also of archived ones, the oldest first. `work`: only of
    sprints that are still in force."""
    folders = [d for top in (c.ws.changes, c.ws.archive) if top.is_dir() for d in sorted(top.iterdir())
               if d != c.dir and (d / STATE_FILE).is_file()]
    return in_order(s for d in folders for s in (signed_work if work else signed_code)(Change(c.ws, d)))


def not_others(c: Change, repo: Repo, start: Start, files: Iterable[str], there: Files, sprint: dict | None = None) -> list[str]:
    """Without the files that hold what another change has signed since the start, or on this branch: they are that
    one's. What was signed before is history: bringing its content back is a change like any other. Only this change's
    own edits since its first sprint began, or since the given `sprint` did, can be reverted without a trace."""
    last = last_signed(not_on(repo, repo.files(others_since(repo, start)), signed_by_others(c)))
    theirs: dict[str, list[str]] = {}
    for f in (wanted := set(files)):
        if f in last and last[f].code[f] == there.get(f):
            theirs.setdefault(last[f].statement, []).append(f)
    if not theirs:
        return sorted(wanted)
    by_name = {s.statement: s for s in last.values()}
    began = sprint["base_sha"] if sprint else _first_base(c)
    base = repo.ask("rev-parse", "--verify", "--quiet", f"{began}^{{commit}}") if began else None   # a rebase can remove it
    then = repo.files(base) if base else {}
    since = set(repo.run("rev-list", f"{base}..HEAD").split()) if base else set()
    direct = set(repo.run("rev-list", "--first-parent", "--no-merges", f"{base}..HEAD").split()) if base else set()
    back = set()
    for name, found in theirs.items():
        for f, commits in changed_after(repo, by_name[name], found).items():
            if base and then.get(f) == there.get(f):
                # what happened before a sprint was settled when it started, as early code
                commits = (commits & since if sprint else commits) - direct
            back |= {f} if commits else set()
    return sorted(wanted - {f for found in theirs.values() for f in found} | back)


def _first_base(c: Change) -> str | None:
    """The commit where this change's first sprint began."""
    runs = [run for s in c.state["sprints"].values() for run in (*s["history"], s)]
    return min(runs, key=lambda r: datetime.fromisoformat(r["started"]))["base_sha"] if runs else None


def sprint_code(c: Change, repo: Repo, sprint: dict, now: Files | None = None) -> Code:
    """The sprint's own files with their content; None: deleted. Files from before an interruption stay its own.
    Accepted early code that the sprint didn't touch isn't. `now` is the commit checked out, unless given."""
    there = repo.files("HEAD") if now is None else now
    start = start_of(sprint["began"])
    own = {*not_others(c, repo, start, own_files(repo, start, signed_code(c), there), there, sprint), *sprint["carried"]}
    early = {f: content(x) for f, x in sprint["early"].items()}
    return {f: there.get(f) for f in sorted(own)
            if f in sprint["carried"] or not (f in early and early[f] == there.get(f))}


def kept(repo: Repo, code: Code) -> dict[str, dict | None]:
    """The files as a statement lists them, with the SHA-256 of what Git keeps."""
    def one(x: Content) -> dict:
        blob = None if x.mode == "160000" else repo.run("cat-file", "blob", x.id).encode("utf-8", "surrogateescape")
        return {"mode": x.mode, "id": x.id, "sha256": hashlib.sha256(blob).hexdigest() if blob is not None else None}
    return {f: one(x) if x else None for f, x in sorted(code.items())}


def design_edits(c: Change, repo: Repo, start: Start) -> list[str]:
    """Files in docs/design/ that differ from the start, for a change that may write only its own record. The drafts of
    other open changes are theirs, and what is as on main came from there."""
    before, now = repo.files(start.commit), repo.files_on_disk()
    top = c.ws.design.relative_to(c.ws.project).as_posix() + "/"
    # on a branch also as main has it now, or had it when it was merged last
    fine = [before, *([] if repo.on_main() else [repo.files(repo.main()), repo.files(repo.meets_main())])]
    changed = {f for f in before.keys() | now.keys() if f.startswith(top) and all(now.get(f) != x.get(f) for x in fine)}
    if c.ws.linked:
        return sorted(_settings_edits(c, repo, top, now, fine))         # the copy of the design has a lock of its own
    changed -= {top + ROADMAP_FILE} | {f"{top}decisions/{x}.md" for x in (*c.ws.change_ids(), c.id)} | {top + f for f in _written_since(c.ws, repo, before)}
    return sorted(_settings_edits(c, repo, top, now, fine) | {f for f in changed if not _only_marks(c, repo, f, top, fine)})


def _only_marks(c: Change, repo: Repo, f: str, top: str, fine: list[Files]) -> bool:
    """Does a page differ only in what the script says about how far it is built? Another change's signature can change that."""
    here = c.ws.project / f
    if not f.endswith(".md") or not here.is_file():
        return False
    was = [x[f].id for x in fine if f in x]
    return any(same_design(f.removeprefix(top), text.decode("utf-8", "replace").replace("\r\n", "\n"), read(here)) for text in blobs(repo, was).values())


def _settings_edits(c: Change, repo: Repo, top: str, now: Files, fine: list[Files]) -> set[str]:
    """project.md, if its shared paths or the gates of components are as in none of `fine`."""
    name = f"{c.ws.folder}/project.md"
    places, text = c.ws.design / IMPLEMENTATIONS, read(c.ws.root / "project.md")
    here = with_gates({f.removeprefix(top) for f in now if f.startswith(top)}, read(places) if places.is_file() else "")
    for files in fine:
        was, listed = (blobs(repo, [files[f].id])[files[f].id].decode("utf-8", "replace") if f in files else "" for f in (name, top + IMPLEMENTATIONS))
        if not (edits := guarded_edits(was, text, here & with_gates({f.removeprefix(top) for f in files if f.startswith(top)}, listed))):
            return set()
    return {f"{name} ({', '.join(edits)})"}


def _written_since(ws: Workspace, repo: Repo, before: Files) -> set[str]:
    """What designs that were signed or dropped since then, and archives, may have written in docs/design/. `audit` checks how."""
    out, now = set[str](), repo.files_on_disk()
    for folder in (*(ws.changes / x for x in ws.change_ids()), *(ws.archive / name for _, name, _ in archived_changes(ws))):
        where = folder.relative_to(ws.project).as_posix()
        c = Change(ws, folder)
        new = f"{where}/{STATE_FILE}" not in before
        if folder.parent == ws.archive and new:
            out |= {f"decisions/{c.id}.md", INDEX}
            out |= {f"decisions/{x}.md" for d in decisions(load_record(c)) for x, _ in d.supersedes} if not c.state["dropped"] else set()
        if (new or now.get(f"{where}/{FILE}") != before.get(f"{where}/{FILE}")) and (r := read_replaced(folder)):
            names = {x for w in r.blocks if (x := component_of(w.page))} | {f.split("/")[0] for f in r.files}
            out |= {INDEX, *(w.page for w in r.blocks), *r.files, *(component_page(x) for x in names)}
    return out

def _contracts(ws: Workspace, before: Files, folder: str, names: set[str]) -> set[str]:
    """The signed contract files that an archived change wrote, or removed with a contract of these components."""
    drafts, top = draft_files(ws.archive / folder / CONTRACTS), ws.design.relative_to(ws.project).as_posix() + "/"
    gone = {f.removeprefix(top) for f in before if f.startswith(tuple(f"{top}{x}/{CONTRACTS}/" for x in names))} if names else set()
    return gone | {f"{x}/{CONTRACTS}/{rest}" for x, _, rest in (f.partition("/") for f in drafts)}


def uncommitted(repo: Repo) -> list[str]:
    """Code on disk that differs from the commit checked out."""
    disk, head = all_code(repo, repo.files_on_disk()), all_code(repo, repo.files("HEAD"))
    return sorted(f for f in disk.keys() | head.keys() if disk.get(f) != head.get(f))

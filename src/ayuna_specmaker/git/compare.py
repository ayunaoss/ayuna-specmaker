"""Which files belong to a sprint, and whether signed content is still there (design 8.1, 8.5).

Every function compares content, never commits, so merging, rebasing and squashing change nothing.
None stands for a file that doesn't exist: "deleted" in a signature."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import NamedTuple

from .states import Content, Files, NoComparison, Repo

Code = dict[str, Content | None]                       # the files that a signature covers
MASTER_PAGE_RE = re.compile(r"docs/design/(?:(?:README|components)\.md|areas/.+\.md|decisions/[^/]+\.md)")


class Start(NamedTuple):
    """The starting point: where the branch met main, plus files covered by a signature that isn't on main yet."""

    commit: str
    ahead: Code
    on_main: bool = False                   # recorded while working directly on main
    sprint_on_main: bool | None = None      # where the running sprint began, and must end; None when none runs


class Signed(NamedTuple):
    """A signature that covers code: the path of its statement, and the files."""

    statement: str
    code: Code


def is_code(repo: Repo, path: str) -> bool:
    """Everything except the workspace and the pages of the master design."""
    folder = repo.ws.root.relative_to(repo.ws.project).as_posix()
    return not path.startswith(folder + "/") and not MASTER_PAGE_RE.fullmatch(path)


def _differ(repo: Repo, a: Files | Code, b: Files | Code) -> list[str]:
    return sorted(f for f in a.keys() | b.keys() if a.get(f) != b.get(f) and is_code(repo, f))


def first_start(repo: Repo) -> Start:
    """When the design is signed or agreed. Nothing on the branch is covered yet."""
    return Start(repo.meets_main(), {}, repo.on_main())


def next_start(repo: Repo, last: Start) -> Start:
    """After a signature with code: it covers all that differs from main, and what was covered before. That can be
    the same as on main, when a sprint undoes an earlier one."""
    commit = repo.meets_main()
    now, main = repo.files("HEAD"), repo.files(commit)
    return Start(commit, {f: now.get(f) for f in {*_differ(repo, now, main), *last.ahead}}, repo.on_main())


def begin_sprint(repo: Repo, start: Start) -> Start:
    """When a sprint starts. From now on it can't move to or from main. The starting point stays, unless it was
    recorded on a branch that is merged by now, and the sprint is on main: then others' work came in with it."""
    here = repo.on_main()
    _same_place(start, here)
    return (first_start(repo) if here and not start.on_main else start)._replace(sprint_on_main=here)


def _same_place(start: Start, here: bool) -> None:
    if start.sprint_on_main not in (None, here):
        # unsigned work that got to main looks like someone else's
        raise NoComparison("this sprint was started on main: finish it there" if start.sprint_on_main else
                           "this sprint was started on a branch: finish it there")


def _main_now(repo: Repo, start: Start) -> str:
    """The commit that says what others did since the start."""
    here = repo.on_main()
    _same_place(start, here)
    if here:
        return start.commit if start.on_main else repo.commit("HEAD")
    meets = repo.meets_main()
    # origin's main can be behind the commit on main where the last sprint was signed
    return start.commit if start.on_main and repo.is_ancestor(meets, start.commit) else meets


def expected(repo: Repo, start: Start, signed: Iterable[Signed]) -> Files:
    """What each file would be without the sprint: as on main where main changed it, else as at the start."""
    try:
        before = repo.files(start.commit)
    except NoComparison as e:
        raise NoComparison(f"the starting point is gone ({e}): fetch the full history, or record a new one") from e
    main, signed = repo.files(_main_now(repo, start)), list(signed)
    pending = _not_on(repo, repo.files(repo.meets_main()), signed)
    held = {f for f, content in start.ahead.items() if any(f in s.code and s.code[f] == content for s in pending)}
    landed = latest(s for s in signed if s not in pending)      # of these files, only main says what they are
    since = latest(s for s in _not_on(repo, before, signed) if s not in pending)
    held -= {f for f, content in since.items() if main.get(f) != content}       # a teammate changed it after it landed
    at_start = {**before, **{f: content for f, content in start.ahead.items() if f in held or f not in landed}}
    # an earlier sprint that landed doesn't replace what a later one signed, but a teammate's change does
    ours = {f for f in held if f in landed and landed[f] == main.get(f)}
    want = {f: at_start.get(f) if f in ours or main.get(f) == before.get(f) else main.get(f)
            for f in at_start.keys() | main.keys()}
    return {f: content for f, content in want.items() if content}


def own_files(repo: Repo, start: Start, signed: Iterable[Signed], now: Files | None = None) -> list[str]:
    """The files that belong to the sprint: they differ from the expected content, or from what was last signed
    while that signature isn't on main yet. `now` is the commit checked out, unless given."""
    signed = list(signed)
    now = repo.files("HEAD") if now is None else now
    pending = latest(_not_on(repo, repo.files(repo.meets_main()), signed))
    return sorted({*_differ(repo, now, expected(repo, start, signed)),
                   *(f for f, content in pending.items() if now.get(f) != content)})


def early_code(repo: Repo, start: Start, signed: Iterable[Signed]) -> list[str]:
    """Before a sprint starts, and at retro and archive: what is there without a signature. When the work moved between a branch and main
    since the start, others' unsigned work can't be told apart, so it is listed too, and a person decides."""
    signed = list(signed)
    if repo.on_main() == start.on_main:
        return own_files(repo, start, signed)
    now, last = repo.files("HEAD"), latest(signed)
    at_start = {**repo.files(start.commit), **start.ahead}
    return [f for f in _differ(repo, now, at_start) if f not in last or last[f] != now.get(f)]


def latest(signed: Iterable[Signed]) -> Code:
    """The last signed content of each file."""
    out: Code = {}
    for s in signed:
        out.update(s.code)
    return out


def _not_on(repo: Repo, main: Files, signed: Iterable[Signed]) -> list[Signed]:
    """Signatures whose statement isn't among these files. It counts wherever it is, because archiving moves it."""
    head, there = repo.files("HEAD"), {content.id for content in main.values()}
    return [s for s in signed if s.statement not in head or head[s.statement].id not in there]


def unsigned_in_pull_request(repo: Repo, signed: Iterable[Signed], base: str) -> list[str]:
    """Rules 1 and 2 of the pull request check, against the branch it goes to: files that it changes without a new
    signature for that content, and files that a new signature covers but that no longer have the signed content."""
    now, main = repo.files("HEAD"), repo.files(repo.meets(base))
    new = latest(_not_on(repo, main, signed))
    return sorted({*(f for f in _differ(repo, now, main) if f not in new),
                   *(f for f, content in new.items() if now.get(f) != content)})


def altered_on_main(repo: Repo, signed: Iterable[Signed]) -> list[str]:
    """Rules 1 and 2 again, for what is on main already: files that the commit which brought a signature there changed
    without one, or with other content. Later edits on main don't count. Needs the signatures of all changes, because
    one commit can bring several; one that isn't on main is left out."""
    folder = repo.ws.root.relative_to(repo.ws.project).as_posix()
    main = repo.meets_main() if repo.on_main() else repo.main()
    head, arrived = repo.files("HEAD"), dict[str, Code]()
    for s in signed:
        statement = head.get(s.statement)
        # by content, because archiving moves it
        commits = repo.run("log", "--first-parent", "--diff-merges=first-parent", "--no-patch", "--format=%H",
                           f"--find-object={statement.id}", main, "--", f":(literal){folder}").split() if statement else []
        if commits:
            arrived.setdefault(commits[-1], {}).update(s.code)
    found: set[str] = set()
    for commit, code in arrived.items():
        then = repo.files(commit)
        parent = repo.ask("rev-parse", "--verify", "--quiet", f"{commit}^1")
        found |= {f for f, content in code.items() if then.get(f) != content}
        found |= {f for f in _differ(repo, then, repo.files(parent)) if f not in code} if parent else set()
    return sorted(found)

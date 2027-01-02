"""Reading JUnit XML results: which scenarios and named checks do they prove? (design 7)"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple
from xml.etree.ElementTree import Element, ParseError, TreeBuilder, XMLParser, parse

from ..files import spelled
from ..model.workspace import Workspace, git_z

MAX_BYTES = 50_000_000
GATE_LINE_RE = re.compile(r"`([^`]+)`(?:\s*->\s*`([^`]+)`)?")
FAILED = {"failure", "error", "fail", "failed", "errored", "broken"}
NOT_RUN = {"skipped", "disabled", "notrun", "ignored", "suppressed"}
# any other value of a status or result attribute means that the test didn't pass
FINE = {"", "run", "completed", "pass", "passed", "success", "successful", "ok"}

PASSED = "passed"
GAPS = ("skipped", "missing")      # a person may accept these by name, but never "failed"



Stamps = dict[Path, tuple[int, int, int]]      # time, size and ID of each results file


class Case(NamedTuple):
    name: str
    outcome: str        # passed, failed or skipped
    file: str


class Results(NamedTuple):
    cases: list[Case]
    old: list[str]      # files that this run didn't write; ignored
    problems: list[str]     # each one fails the gate


def gate_command(text: str) -> tuple[str, str] | None:
    """(command, results file or "") of a gate written as `command` or `command` -> `results`."""
    m = GATE_LINE_RE.fullmatch(text.strip())
    command, results = (m.group(1).strip(), (m.group(2) or "").strip()) if m else ("", "")
    return (command, results) if m and command and bool(results) == (m.group(2) is not None) else None


def _wrong(pattern: str) -> str:
    """Why a path or glob can't name results files, or "" when it can."""
    parts = Path(pattern).parts
    if not parts or Path(pattern).is_absolute() or ".." in parts:
        return f"`{pattern}` must be a path inside the folder where the gate runs"
    return f"in `{pattern}`, `**` must stand alone between slashes" if any("**" in p and p != "**" for p in parts) else ""


def _named(folder: Path, pattern: str) -> list[Path]:
    """The files that a path or glob names. Whatever is reached through a link doesn't count: it could lead to the
    results of an earlier run, and nobody could tell."""
    if _wrong(pattern):
        return []
    every = "/*" if Path(pattern).parts[-1] == "**" else ""     # Python 3.12 and 3.13 differ on a final `**`
    return sorted(f for f in folder.glob(pattern + every) if f.is_file()
                  and not any(p.is_symlink() for p in (f, *f.parents) if p.is_relative_to(folder) and p != folder))


def stamp(folder: Path, pattern: str) -> Stamps:
    """What the results files look like before the run. Compared with afterwards, so no clock is needed."""
    return {f: (s.st_mtime_ns, s.st_size, s.st_ino) for f in _named(folder, pattern) for s in [f.stat()]}


def read_results(folder: Path, pattern: str, before: Stamps) -> Results:
    """The cases in the files that the run wrote. Maven, for one, leaves the results of deleted tests behind."""
    if wrong := _wrong(pattern):
        return Results([], [], [wrong])
    cases: list[Case] = []
    old: list[str] = []
    problems: list[str] = []
    now = stamp(folder, pattern)
    for f, seen in now.items():
        name = f.relative_to(folder).as_posix()
        if before.get(f) == seen:
            old.append(name)
        elif seen[1] > MAX_BYTES:
            problems.append(f"{name} is larger than 50 MB")
        else:
            try:
                cases += [_case(c, name) for c in _test_cases(f)]
            except (ParseError, ValueError, LookupError, OSError) as e:
                problems.append(f"{name} can't be read as JUnit XML: {type(e).__name__} {e}".rstrip())
    if failed := list(dict.fromkeys(x.name or "a test without a name" for x in cases if x.outcome == "failed")):
        problems.append(f"{len(failed)} test(s) failed: {', '.join(failed[:5])}{' ...' if len(failed) > 5 else ''}")
    if len(old) == len(now):
        problems.append(f"the run wrote no results to {pattern} (files behind a link don't count)")
    return Results(cases, old, problems)


class _NoDoctype(TreeBuilder):
    """Every attack with XML entities and outside files starts with a DOCTYPE, and no test tool writes one."""

    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        raise ValueError("a DOCTYPE isn't allowed")


def _tag(e: Element) -> str:
    return e.tag.rsplit("}", 1)[-1]


def _test_cases(f: Path) -> list[Element]:
    root = parse(f, XMLParser(target=_NoDoctype())).getroot()
    if _tag(root) not in ("testsuites", "testsuite"):
        raise ValueError(f"it starts with <{_tag(root)}>")
    return [e for e in root.iter() if _tag(e) == "testcase"]


def _case(e: Element, file: str) -> Case:
    # most tools add an element, some only say it in an attribute
    inside, said = {_tag(child) for child in e}, {e.get(key, "").strip().lower() for key in ("status", "result")}
    outcome = "failed" if (inside | said) & FAILED else "skipped" if inside & NOT_RUN or said - FINE else PASSED
    return Case(e.get("name", "").strip(), outcome, file)       # jest-junit starts names with a space


def _together(outcomes: set[str]) -> str:
    """One outcome for all the tests that match: one that failed or didn't run counts for all."""
    return next((o for o in ("failed", "skipped", PASSED) if o in outcomes), "missing")


def scenario_outcomes(ids: Iterable[str], cases: Iterable[Case]) -> dict[str, str]:
    """Outcome of each scenario: passed, failed, skipped or missing. A test belongs to a scenario when its own name
    has the ID, as AUTH-01.2 or AUTH_01_2."""
    any_id, forms = spelled(ids)
    found: dict[str, set[str]] = {i: set() for i in forms.values()}
    for case in cases:
        for form in any_id.findall(case.name):
            found[forms[form]].add(case.outcome)
    return {i: _together(outcomes) for i, outcomes in found.items()}


def check_outcomes(names: Iterable[str], cases: Iterable[Case]) -> dict[str, str]:
    """Outcome of each check that the record names, written exactly as in the results."""
    found: dict[str, set[str]] = {n.strip(): set() for n in names}
    for case in cases:
        if case.name in found:
            found[case.name].add(case.outcome)
    return {n: _together(outcomes) for n, outcomes in found.items()}


def not_ignored(ws: Workspace, folder: Path, pattern: str) -> list[str]:
    """Problems with results files that Git doesn't ignore: they would count as a change made by the sprint."""
    project, folder = ws.project.resolve(), folder.resolve()
    if not folder.is_relative_to(project):
        return [f"{folder} is outside the project"]
    here = folder.relative_to(project)
    listed = git_z(ws, "ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", f":(literal){here}")
    if listed is None:
        return ["Git can't tell which results files are ignored"]
    files = {f.relative_to(folder) for f in _named(folder, pattern)} & {Path(p).relative_to(here) for p in listed}
    return [f"{f.as_posix()} must be ignored by Git" for f in sorted(files)]

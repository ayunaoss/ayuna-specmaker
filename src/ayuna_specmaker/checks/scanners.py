"""The gate `security` and the ignore file of its scanner: what is hidden from it is accepted by name (design 4.6)."""

from __future__ import annotations

import re
from collections.abc import Callable

from ..approvals.statement import approved, content, start_of
from ..files import MANIFEST_RE
from ..git.compare import Code
from ..git.states import Repo
from ..model.state import CODE
from ..model.workspace import Change
from ..system.charter import security_gate
from ..util import Report

NO_GATE = "no-gate"
IGNORE_FILE_RE = re.compile(r"(^|/)(\.[\w.-]*ignore|[\w.-]*\.ignore|\.?trivyignore[\w.]*|\.?gitleaks[\w.]*|\.snyk)$")


def new_lines(repo: Repo, sprint: dict, code: Code, named: set[str]) -> dict[str, list[str]]:
    """Ignore file -> the lines that came with this sprint, or as early code before it. Each one hides something from a check."""
    return _added(repo, sprint, code, lambda f: bool(IGNORE_FILE_RE.search(f)) or f in named)


def dependency_lines(repo: Repo, sprint: dict, code: Code) -> dict[str, list[str]]:
    """Manifest -> its new lines. A lock file only repeats them, at length."""
    return _added(repo, sprint, code, lambda f: bool(MANIFEST_RE.search(f)) and not re.search(r"lock|\.sum$|resolved$", f.rsplit("/", 1)[-1], re.IGNORECASE))


def _added(repo: Repo, sprint: dict, code: Code, wanted: Callable[[str], bool]) -> dict[str, list[str]]:
    began = start_of(sprint["began"])
    out, before = {}, {**repo.files(began.commit), **began.ahead}
    early = {f: content(x) for f, x in sprint["early"].items()}         # it was there before, and nobody has accepted it by name
    for f, x in {**early, **code}.items():
        if x and wanted(f):
            was = before.get(f)
            old = {" ".join(ln.split()) for ln in repo.run("cat-file", "blob", was.id).splitlines()} if was else set()
            lines = [" ".join(ln.split()) for ln in repo.run("cat-file", "blob", x.id).splitlines()]
            if added := [ln for ln in dict.fromkeys(lines) if ln and ln not in old and not ln.startswith("#")]:
                out[f] = added
    return out


def ignore_files(c: Change) -> set[str]:
    """What the gate names, and what it named when the design was signed: a new gate line hides nothing."""
    gate = security_gate(c.ws)
    signed = [g for _, s in approved(c) if s.design for g in s.design.gates][-99:]
    was = {m[1] for g in signed if g.startswith("project.md/security") and (m := re.search(r" ignores `([^`]+)`$", g))}
    return was | ({gate.ignores} if gate and gate.ignores else set())


def security_gaps(c: Change, repo: Repo, sprint: dict, code: Code, rep: Report) -> dict[str, str]:
    """What a person accepts by name: that there is no security check, and each new line of the ignore file."""
    if c.kind not in CODE:
        return {}
    gate = security_gate(c.ws)
    if not gate:
        return {NO_GATE: "no security check: project.md names no gate `security`"}
    if gate.ignores and (c.ws.project / gate.ignores).is_file() and gate.ignores not in repo.files("HEAD"):
        rep.err("security", f"{gate.ignores}, which the gate names, isn't in Git, so nobody would see what it hides: commit it")
    named = ignore_files(c)
    done = {x.name for _, s in approved(c) if s.sprint for x in s.accepted if x.type == "security"}
    found = {f"{f}: {ln}": "the scanner no longer reports this" for f, lines in new_lines(repo, sprint, code, named).items() if f in named for ln in lines}
    return {x: why for x, why in found.items() if x not in done}


def other_lines(c: Change, repo: Repo, sprint: dict, code: Code) -> list[str]:
    named = ignore_files(c) if security_gate(c.ws) else set()
    return [f"new line in {f}: {ln}" for f, lines in new_lines(repo, sprint, code, named).items() if f not in named for ln in lines]

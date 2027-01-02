"""Three repositories that belong together: `system-design` holds the design, `lib-repo` and `app-repo` build it (design 4.10). Not a test module.

`libs` in lib-repo builds lib-a and lib-b, `app` in app-repo builds app-b, and lib-c is built twice: `py` in lib-repo and `js` in app-repo."""

from __future__ import annotations

import re

import forked
from signing import add_key, signer, terminal
from support import (
    LITE,
    NO_TOPICS,
    RETRO,
    Project,
    built,
    commit,
    record,
    reviews,
    set_gate_mode,
    set_gates,
    sign,
    start,
    unsigned,
)
from test_rework import backlog

HOME = "system-design"
PLACES = {"libs": ("lib-repo", "`src/libs`", "lib-a, lib-b"), "py": ("lib-repo", "`src/py`", "lib-c"),
          "app": ("app-repo", "`src/app`", "app-b"), "js": ("app-repo", "`src/js`", "lib-c")}
COMPONENTS = {"lib-a": ("LA-01", "- Kind: library\n- Depends on: none\n"),
              "lib-b": ("LB-01", "- Kind: library\n- Depends on: lib-a\n- Contracts:\n    - api: `src/libs/api.yaml`\n"),
              "lib-c": ("LC-01", "- Kind: library\n- Depends on: none\n"),
              "app-b": ("AB-01", "- Kind: application\n- Depends on: lib-b, lib-c\n- Uses: lib-b/api\n")}
CODE = {"libs": "src/libs/a.py", "py": "src/py/c.py", "app": "src/app/b.py", "js": "src/js/c.js"}
OF = {"libs": ("lib-a", "lib-b"), "py": ("lib-c",), "app": ("app-b",), "js": ("lib-c",)}
TESTS, API = "tests/test_work.py", "src/libs/api.yaml"
SIGNED = "openapi: 3.1.0\n"


def page(name: str, text: str = "The system SHALL work.", change: str = "added") -> str:
    rid = COMPONENTS[name][0]
    purpose = "## Overview\n\n### Purpose\nChange: added\n\nBehaviour of work, described for every part that relies on it.\n\n" if change == "added" else ""
    return (f"## Page: {name}/work.md\n\n{purpose}## Requirements\n\n### Requirement: [{rid}] Works\nChange: {change}\n\n{text}\n\n"
            f"#### Scenario: [{rid}.1] It works\n- **WHEN** called\n- **THEN** it works\n\n")


def component(name: str) -> str:
    return f"## Page: {name}/index.md\n\n## Component\n\n### Component: {name}\nChange: added\n\n{COMPONENTS[name][1]}\n"


def place(name: str, project: str = "", change: str = "added", more: str = "") -> str:
    at, folders, covers = PLACES[name]
    return f"### Implementation: {name}\nChange: {change}\n\n- Project: {project or at}\n- Folders: {folders}\n- Covers: {covers}\n{more}\n"


def to_main(p: Project) -> None:
    p.sh("git checkout -q main && git merge -q feat && git checkout -q feat")


def design_change(p: Project, cid: str, text: str, contract: str = "", archive: bool = True, impact: str = "", **outcomes: str) -> None:
    """A signed change of kind `design`, finished and on main."""
    p.outcomes = outcomes
    if not p.change(cid).is_dir():
        p.run("new", cid, "--track", "lite", "--kind", "design")
    if contract:
        p.write(f"specmaker/changes/{cid}/contracts/lib-b/api.yaml", contract)
    record(p, cid, {**({2: impact} if impact else {}), 7: "None: nothing has to be moved.\n", 8: NO_TOPICS + text}, base=LITE)
    p.run("phase", cid, "accredit")
    reviews(p, cid)
    decide(p, cid, "design")
    if archive:
        finish(p, cid)


def decide(p: Project, cid: str, *ask: str) -> None:
    """A person approves it: at a terminal with a key, in a project that has keys."""
    if not (p.tmp / ".git/keys/allowed").is_file():
        sign(p, *ask, cid=cid)
        return
    p.run("ask", cid, *ask)
    commit(p, "work")
    code, out = terminal(p, {**signer(p, p.who), **getattr(p, "variables", {})}, "sign", cid, say="a\n")
    assert code == 0, out
    commit(p, "decision")


def with_key(p: Project, name: str = "alex") -> None:
    """From now on decisions are signed, and only this person is on the list of approvers."""
    p.who = name
    set_gate_mode(p, "signed")
    add_key(p, name)
    r = forked.run(["approvers", "add", "--principal", f"{name}@example.com", "--name", name.capitalize(), "--key", str(p.tmp / f".git/keys/{name}.pub")], p.tmp, signer(p, name))
    assert r.returncode == 0, r.stdout + r.stderr


def finish(p: Project, cid: str) -> None:
    if p.state(cid)["phase"] != "retro":
        p.run("phase", cid, "retro")
    p.write(f"specmaker/changes/{cid}/retro.md", RETRO)
    commit(p)
    p.run("archive", cid)
    commit(p, "archived")
    to_main(p)


def url(name: str) -> str:
    return f"https://git.example.com/acme/{name}.git"


def sample(here: bool = False, **more: str) -> str:
    """Section 8 of the first design. `here`: everything is built in the project of the design. `more`: lines for an implementation."""
    places = "".join(place(x, "here" if here else "", more=more.get(x, "")) for x in PLACES)
    return "".join(component(x) + page(x) for x in COMPONENTS) + f"## Page: implementations.md\n\n## Implementations\n\n{places}"


def designed(p: Project, here: bool = False, signed: bool = False, **more: str) -> None:
    start(p)
    name_repositories(p)
    if here:
        shared(p)
        commit(p)
        to_main(p)
    if signed:
        with_key(p)
        commit(p)
        to_main(p)
    design_change(p, "first-design", sample(here, **more), contract=SIGNED)


def linked(p: Project, name: str, design: Project, signed: str = "") -> None:
    """A project that builds that design, with a copy of it on main."""
    p.run("init", "--design-project", HOME, "--design-repository", url(HOME), "--project", name)
    if signed:
        with_key(p, signed)
    else:
        unsigned(p)
    set_gates(p)
    shared(p)
    p.write(".gitignore", "results.xml\n")
    commit(p, "start")
    p.sh("git branch -M main && git checkout -qb feat")
    at(p, design)
    if signed:                          # the person who signed the design is on the list here too
        listed = p.tmp / ".git/keys/allowed"
        listed.write_text(listed.read_text() + (design.tmp / ".git/keys/allowed").read_text())
    take(p, design)


def name_repositories(p: Project, *names: str) -> None:
    """Where the projects are that build the design of this one."""
    pm = p.tmp / "specmaker/project.md"
    pm.write_text(re.sub(r"(?m)^- Repository:.*\n", lambda m: m[0] + "".join(f"- {x}: {url(x)}\n" for x in names or ("lib-repo", "app-repo")), pm.read_text()))
    commit(p, "where the others are")


def shared(p: Project) -> None:
    pm = p.tmp / "specmaker/project.md"
    pm.write_text(re.sub(r"(?ms)^## Shared Paths\n.*?(?=^## |\Z)", "## Shared Paths\n\n- `tests/**`\n- `.gitignore`\n\n", pm.read_text()))


def at(p: Project, design: Project) -> None:
    """Where this project finds the design on this machine."""
    p.variables = {"SPECMAKER_DESIGN": str(design.tmp)}


def take(p: Project, design: Project) -> str:
    out = p.run("design", "--from", str(design.tmp)).stdout
    commit(p, "the design")
    to_main(p)
    return out


def start_build(p: Project, cid: str, *places: str, more: str = "", covers: str = "") -> None:
    """A build change for these implementations, up to its sprint."""
    p.run("new", cid, "--track", "lite", "--kind", "build")
    f = p.change(cid) / "build.md"
    files = "".join(f"| `{x}` | C | 1 | |\n" for x in (*(CODE[n] for n in places), TESTS, *([API] if "libs" in places else []), *more.split()))
    text = re.sub(r"(?s)### Test strategy.*", f"### Test strategy\n\nOne test for each scenario.\n\n### File boundary\n\n| Path | C/M/D | Phase | Note |\n|---|---|---|---|\n{files}", f.read_text())
    f.write_text(re.sub(r"(?m)^\| (?:lib|app)-\w \| (\w+) \|.*\n", lambda m: m[0] if m[1] in places else "", text))
    p.run("phase", cid, "accredit")
    reviews(p, cid)
    p.run("phase", cid, "scrum")
    p.write(f"specmaker/changes/{cid}/backlog.md", backlog(*(story(k, x, covers, places[:k - 1]) for k, x in enumerate(places, 1)), sprints=(", ".join(f"S{k}" for k in range(1, len(places) + 1)),)))
    commit(p)
    p.run("phase", cid, "sprint", "--agreed", "yes")
    commit(p)


def story(n: int, place: str, covers: str = "", before: tuple[str, ...] = ()) -> str:
    """`before`: what earlier stories of the plan build, and this one needs."""
    api = f", {API}" if place == "libs" and not covers else ""
    design = f"{OF[place][-1]} Component" if covers else "Build"
    covers = covers or ", ".join(f"{COMPONENTS[x][0]}.1" for x in OF[place])
    return (f"#### S{n} - Build {place}\n- **Covers**: {covers}\n- **Design**: {design}\n- **Size**: S\n- **Priority**: Must\n- **Depends**: {', '.join(f'S{k}' for k in range(1, len(before) + 1)) or 'none'}\n"
            f"- [ ] T{n}.1 Build it - files: {CODE[place]}, {TESTS}{api} - needs: none\n\n")


def sprint(p: Project, cid: str, *places: str, more: dict[str, str] | None = None) -> None:
    """Sprint 1 of a build change: started, built and signed."""
    p.run("sprint-start", cid, "1")
    n = len(list(p.tmp.glob("specmaker/archive/*")))
    ids = " ".join(f"{COMPONENTS[x][0]}.1" for y in places for x in OF[y])
    old = (p.tmp / TESTS).read_text() if (p.tmp / TESTS).is_file() else ""
    built(p, cid=cid, backlog=(p.change(cid) / "backlog.md").read_text().replace("- [ ]", "- [x]"), code={**{CODE[x]: f"x = {n}\n" for x in places}, TESTS: f"{old}# {ids}\n", **({API: SIGNED} if "libs" in places else {}), **(more or {})})
    decide(p, cid, "sprint", "1")


def build(p: Project, cid: str, *places: str, covers: str = "") -> None:
    start_build(p, cid, *places, covers=covers)
    sprint(p, cid, *places)
    finish(p, cid)


def report(design: Project, p: Project, ok: bool = True) -> str:
    r = design.run("complete", "--from", str(p.tmp), ok=ok)
    if ok:
        commit(design, "reported")
        to_main(design)
    return r.stdout



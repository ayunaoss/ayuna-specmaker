"""Shared test support: paths, sample documents and the Project helper that drives the script.

Not a test module. SPECMAKER is the command of the environment the tests run in."""

import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import forked
from samples import (  # noqa: F401 - most tests take them from here
    BACKLOG,
    CHALLENGE,
    CHANGES,
    FULL,
    LITE,
    NAMED_LINES,
    NO_TOPICS,
    RETRO,
    SPRINT,
    TICKED,
    TITLES,
    VERIFIED,
)

REPO = Path(__file__).resolve().parent.parent
SPECMAKER = str(Path(sys.executable).parent / "specmaker")
PACKAGE = REPO / "src" / "ayuna_specmaker"
sys.dont_write_bytecode = True


def ordered(backlog: str) -> str:
    """The plan with `Depends` and `needs:` where a test doesn't care about them. Tests of the order write the file themselves."""
    out = []
    for part in re.split(r"(?m)^(?=#### S\d)", backlog):
        if part.startswith("#### S") and "**Depends**" not in part:
            part = part.replace("\n", "\n- **Depends**: none\n", 1)
        out.append(re.sub(r"(?m)^(- \[.\] T(?!.*needs:).*files?:.*)$", r"\1 - needs: none", part))
    return "".join(out)


class Project:
    def __init__(self, git: bool = True) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="specmaker-test-"))
        self.git = git
        if git:
            self.sh("git init -q && git config user.email t@example.com && git config user.name Tester")

    def sh(self, cmd: str) -> str:
        return subprocess.run(cmd, shell=True, cwd=self.tmp, check=True, capture_output=True, text=True).stdout

    def run(self, *args: str, ok: bool | None = True, say: str = "") -> subprocess.CompletedProcess:
        r = forked.run(list(args), self.tmp, self.env(), say)
        if ok and r.returncode != 0:
            raise AssertionError(f"specmaker {' '.join(args)} failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")
        if ok is False and r.returncode == 0:
            raise AssertionError(f"specmaker {' '.join(args)} unexpectedly passed:\n{r.stdout}")
        return r

    def env(self) -> dict[str, str] | None:
        """In a signed project, the list of approvers that a test set up."""
        listed = self.tmp / ".git/keys/allowed"
        return {**os.environ, "SPECMAKER_ALLOWED_SIGNERS": str(listed)} if listed.is_file() and "SPECMAKER_ALLOWED_SIGNERS" not in os.environ else None

    def write(self, rel: str, text: str) -> Path:
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(ordered(text) if p.name == "backlog.md" else text, encoding="utf-8")
        return p

    def change(self, cid: str = "session-expiry") -> Path:
        return self.tmp / "specmaker" / "changes" / cid

    def state(self, cid: str = "session-expiry") -> dict:
        return json.loads((self.change(cid) / "change.json").read_text())

    def record(self, cid: str = "session-expiry") -> Path:
        return self.tmp / "docs" / "design" / "decisions" / f"{cid}.md"

    def cleanup(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def edit(self, change, cid: str = "session-expiry") -> None:
        """Edit change.json by hand."""
        st = self.state(cid)
        change(st)
        (self.change(cid) / "change.json").write_text(json.dumps(st))


_READY: dict = {}


def ready(build, *args) -> Project:
    """A copy of the project that `build(p, *args)` leaves. Tests of one module that start alike build it once."""
    key = (build, args)
    if key not in _READY:
        first = Project()
        build(first, *args)
        atexit.register(first.cleanup)
        _READY[key] = first.tmp
    p = Project.__new__(Project)
    p.git, p.tmp = True, Path(tempfile.mkdtemp(prefix="specmaker-test-"))
    shutil.copytree(_READY[key], p.tmp, dirs_exist_ok=True, symlinks=True)
    return p


def set_gate_mode(p: Project, mode: str) -> None:
    pm = p.tmp / "specmaker" / "project.md"
    pm.write_text(re.sub(r"(?m)^- Human gates: \w+$", f"- Human gates: {mode}", pm.read_text()))


def unsigned(p: Project) -> None:
    """Most tests drive the script without a person, so nothing is signed."""
    set_gate_mode(p, "unsigned")


# Stands in for a test run: one test per ID that a file in tests/ names. `FAIL <id>` and `SKIP <id>` set another outcome.
RUN_TESTS = (
    "import re,pathlib as l; t=chr(10).join(f.read_text() for f in l.Path(chr(46)).glob(chr(116)+'ests/*')); "
    "o=lambda i:'<failure/>' if 'FAIL '+i in t else '<skipped/>' if 'SKIP '+i in t else ''; "
    "l.Path('results.xml').write_text('<testsuite>'+''.join('<testcase name=\\'test '+i+'\\'>'+o(i)+'</testcase>' "
    "for i in sorted(set(re.findall('[A-Z]+-[0-9]+[.][0-9]+',t))))+'<testcase name=\\'other\\'/></testsuite>')")
TEST_GATE = f'python3 -c "{RUN_TESTS}"` -> `results.xml'


def set_gates(p: Project, cmd: str = TEST_GATE) -> None:
    """The project's one quality gate: a command, or `command` -> `results` without the outer backticks."""
    pm = p.tmp / "specmaker" / "project.md"
    pm.write_text(re.sub(r"(?m)^- test: `.*`$", lambda _: f"- test: `{cmd}`\n- security: `true` ignores `.scanner-ignore`", re.sub(r"(?m)^- security: .*\n", "", pm.read_text()), count=1))


def commit(p: Project, message: str = "x") -> None:
    p.sh(f"git add -A && git commit -qm '{message}' --allow-empty")


def start(p: Project, branch: str = "feat") -> None:
    """A workspace that is on main, unsigned and with a gate; work goes on in a branch."""
    p.run("init")
    unsigned(p)
    set_gates(p)
    p.write(".gitignore", "results.xml\n")
    commit(p, "start")
    p.sh("git branch -M main" + (f" && git checkout -qb {branch}" if branch else ""))


def record(p: Project, cid: str = "session-expiry", sections: dict[int, str] | None = None, base: dict | None = None) -> Path:
    """Write the record of a change below its header: `base` (the full or lite sample) with the given sections. Sections
    2 and 3 also name what section 8 changes, unless they are given, and the user confirms section 2."""
    f, given = p.record(cid), sections or {}
    body = dict(sorted({**(base or (FULL if p.state(cid)["track"] == "full" else LITE)), **given}.items()))
    ids = re.findall(r"### Requirement: \[([A-Z0-9-]+)\][^\n]*\nChange: (\w+)", re.sub(r"(?s)<!--.*?-->", "", body.get(8, "")))
    if 2 not in given and (old := [x for x, how in ids if how != "added"]):
        body[2] = f"Changes {', '.join(old)}.\n\n{body[2]}"
    if 3 not in given and 3 in body:
        rows = "".join(f"| {x} | G1 | It stays as it is | None found in the code | Kept |\n" for x, how in ids if how != "removed")
        body[3] = body[3].replace("\nContradictions", f"{rows}\nContradictions", 1)
    confirm(p, cid, body.get(1, ""), body.get(2, ""))
    write_sections(f, body)
    return f


def write_sections(f: Path, body: dict[int, str]) -> None:
    head = f.read_text().split("\n## ")[0].rstrip()
    f.write_text(head + "\n\n" + "\n".join(f"## {n}. {TITLES[n]}\n\n{text}" for n, text in body.items()))


def confirm(p: Project, cid: str, why: str, impact: str) -> None:
    """The user confirms section 2, the first time before anything but the problem is written."""
    f, log = p.record(cid), p.change(cid) / "ledger.md"
    if not impact.strip():
        return
    problem = re.search(r"(?s)### Problem\n.*?(?=\n###|\Z)", why)
    write_sections(f, {1: problem[0] + "\n" if problem else "### Problem\nx\n", 2: impact})
    r = p.run("impact", cid, "--confirm", "yes, that is all", ok=None)
    if r.returncode and "already" not in r.stdout:
        raise AssertionError(r.stdout + r.stderr + (log.read_text() if log.is_file() else ""))


def design(p: Project, sections: dict[int, str] | None = None) -> None:
    """The whole record, in its order: sections 1 to 5 in ideate, then the rest. Leaves the change in propose."""
    if p.state()["phase"] == "ideate":
        record(p, sections={**(sections or {}), 6: "", 7: "", 8: ""})
        reviews(p)
        p.run("phase", "session-expiry", "propose")
    record(p, sections=sections)


def report(version: str = "", items: tuple = (), mark: str = "same", findings: str = "None above a Nit.", verdict: str = "PASS") -> str:
    """A reviewer's report, with every listed item marked."""
    table = "\n".join(["| Item | Mark | Reason |", "|---|---|---|", *(f"| {x} | {mark} | compared |" for x in items)])
    return (f"# Review\n- Version: {version}\n- Verdict: {verdict}\n\n## Changes\n\n{table}\n\n## Findings\n\n{findings}\n")


def reviews(p: Project, cid: str = "session-expiry", mark: str = "same", wording: bool = False) -> int:
    """Prepare a round, and write the reports it asks for. Returns the round."""
    out = p.run("check", cid, "design", "--prepare-review", *(["--wording-only"] if wording else [])).stdout
    n = int(re.search(r"^round (\d+)", out, re.MULTILINE)[1])
    v = json.loads((p.change(cid) / f"reviews/design-r{n}.json").read_text())
    for name in re.findall(r"-> reviews/(\S+)", out):
        p.write(f"specmaker/changes/{cid}/reviews/{name}", report(v["fingerprint"], tuple(v["changed"]), mark))
    return n


def sign(p: Project, *ask: str, cid: str = "session-expiry", reject: str = "", wrong: str = "", read: bool = True,
         ok: bool = True) -> subprocess.CompletedProcess:
    """`ask`, `sign` in unsigned mode, and the commit of the decision."""
    p.run("ask", cid, *ask)
    commit(p, "work")
    answer = ["--reject", reject, *(["--wrong", wrong] if wrong else [])] if reject else ["--approve", *(["--code-read"] if read else [])]
    r = p.run("sign", cid, *answer, "--by", "Ravi", ok=ok)
    commit(p, "decision")
    return r


def approved(p: Project, sections: dict[int, str] | None = None, backlog: str = "") -> None:
    """session-expiry with an approved design and plan, in phase sprint."""
    design(p, sections)
    p.run("phase", "session-expiry", "accredit")
    reviews(p)
    p.run("phase", "session-expiry", "scrum")
    p.write("specmaker/changes/session-expiry/backlog.md", backlog or BACKLOG)
    sign(p, "design")
    p.run("phase", "session-expiry", "sprint")
    commit(p)


def built(p: Project, n: int = 1, cid: str = "session-expiry", backlog: str = TICKED, code: dict[str, str] | None = None,
          deviations: str = "") -> None:
    """Build sprint n, which is active: its code, sprint file, gates and verifier report. Ready to be asked."""
    for f, text in (code if code is not None else {"src/session.py": f"x = {n}  # AUTH-01.1\n", "tests/test_session.py": "# AUTH-01.1 AUTH-01.2\n"}).items():
        p.write(f, text)
    run = p.state(cid)["sprints"][str(n)]["run"]
    name = f"sprint-{n:02d}" + (f"-run{run}" if run > 1 else "")
    p.write(f"specmaker/changes/{cid}/backlog.md", backlog)
    p.write(f"specmaker/changes/{cid}/sprints/{name}.md", SPRINT.replace("## Deviations\n", f"## Deviations\n{deviations}"))
    commit(p, "build")
    verify_sprint(p, n, cid)


def verify_sprint(p: Project, n: int = 1, cid: str = "session-expiry", text: str = VERIFIED, ok: bool = True) -> None:
    """Run the gates, and write the report of the verifier they ask for, or the last one again. Also when they stop at
    the sprint check: then the test is about what `ask` says of it."""
    r = p.run("gates", cid, str(n), ok=None if ok else ok)
    out = r.stdout
    if ok and r.returncode and "correct this first, so that the verifier" not in out:
        raise AssertionError(out + r.stderr)
    run = p.state(cid)["sprints"][str(n)]["run"]
    name = f"sprint-{n:02d}" + (f"-run{run}" if run > 1 else "")
    m = re.search(r"verifier: .*?reviews/(sprint-\S+\.md)", out)
    p.write(f"specmaker/changes/{cid}/reviews/{m[1] if m else name + '-verification.md'}", text + "\n- Code: " + re.search(r"^Code: (\w+)", out, re.MULTILINE)[1] + "\n")


def requirement(rid: str = "AUTH-04", title: str = "Idle expiry", change: str = "added") -> str:
    return (f"### Requirement: [{rid}] {title}\n" + (f"Change: {change}\n" if change else "")
            + f"\nThe system SHALL end idle sessions.\n\n#### Scenario: [{rid}.1] Idle\n- **WHEN** idle 30 minutes\n"
              "- **THEN** the session ends\n")


def on_page(cap: str, *requirements: str, new: bool = False) -> str:
    """Changes of section 8 to the requirements of one area page."""
    purpose = ("## Overview\n\n### Purpose\nChange: added\n\n"
               f"Behaviour of {cap}, described for every part that relies on it.\n\n") if new else ""
    return f"## Page: areas/{cap}.md\n\n{purpose}## Requirements\n\n" + "\n".join(requirements)


ADD_REQUIREMENT = NO_TOPICS + on_page("identity/session", requirement())


def docs_to_retro(p: Project, cid: str, changes: str, sections: dict[int, str] | None = None) -> None:
    """Start a lite docs change with these changes to the design and drive it to retro, ready to archive."""
    p.run("new", cid, "--track", "lite", "--kind", "docs")
    record(p, cid, {8: changes, **(sections or {})})
    p.run("phase", cid, "accredit")
    reviews(p, cid)
    sign(p, "design", cid=cid)
    p.run("phase", cid, "retro")
    p.write(f"specmaker/changes/{cid}/retro.md", RETRO)
    commit(p)


def area_page(cap: str, prefix: str) -> str:
    """A page of the master with one requirement."""
    return (f"# {cap}\n\n## Overview\n\n### Purpose\n\nBehaviour of {cap}, described for every part that relies on it.\n\n"
            f"## Requirements\n\n### Requirement: [{prefix}-01] Works\n\nThe system SHALL work.\n\n"
            f"#### Scenario: [{prefix}-01.1] It works\n- **WHEN** called\n- **THEN** it works\n")


def write_area(p: Project, cap: str, prefix: str = "", text: str = "") -> Path:
    """Put an area page into the master, with the list of pages at the end of README.md."""
    page = p.write(f"docs/design/areas/{cap}.md", text or area_page(cap, prefix))
    folder = p.tmp / "docs" / "design"
    pages = sorted(f.relative_to(folder).as_posix() for f in (folder / "areas").rglob("*.md"))
    readme = folder / "README.md"
    readme.write_text(readme.read_text().split("\n## Pages\n")[0].rstrip() + "\n\n## Pages\n\n"
                      + "".join(f"- [{x[6:-3]}]({x})\n" for x in pages))
    return page

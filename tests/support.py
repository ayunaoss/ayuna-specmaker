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
    repository = "https://git.example.com/acme/app.git"       # what `init` and `update` get, unless the test says it itself; "": nothing

    def __init__(self, git: bool = True) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="specmaker-test-"))
        self.git = git
        if git:
            self.sh("git init -q && git config user.email t@example.com && git config user.name Tester")

    def sh(self, cmd: str) -> str:
        return subprocess.run(cmd, shell=True, cwd=self.tmp, check=True, capture_output=True, text=True).stdout

    def run(self, *args: str, ok: bool | None = True, say: str = "") -> subprocess.CompletedProcess:
        if args[0] in ("init", "update") and "--repository" not in args and self.repository:
            args = (*args, "--repository", self.repository)
        r = forked.run(list(args), self.tmp, self.env(), say)
        if ok and r.returncode != 0:
            raise AssertionError(f"specmaker {' '.join(args)} failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")
        if ok is False and r.returncode == 0:
            raise AssertionError(f"specmaker {' '.join(args)} unexpectedly passed:\n{r.stdout}")
        return r

    def env(self) -> dict[str, str] | None:
        """`variables` that a test sets and, in a signed project, the list of approvers that it set up."""
        listed, more = self.tmp / ".git/keys/allowed", dict(getattr(self, "variables", {}))
        if listed.is_file() and "SPECMAKER_ALLOWED_SIGNERS" not in os.environ:
            more["SPECMAKER_ALLOWED_SIGNERS"] = str(listed)
        return {**os.environ, **more} if more else None

    def write(self, rel: str, text: str) -> Path:
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.name == "backlog.md":
            said = self.record(p.parent.name)
            if said.is_file() and "### D1" not in said.read_text():
                text = text.replace("**Design**: Build, D1", "**Design**: Build")         # the sample plan, for a record without a decision
            text = ordered(text)
        p.write_text(text, encoding="utf-8")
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
    own = f.parents[3] / f"specmaker/changes/{cid}/replaced.json"           # what this change itself put there
    if (p.tmp / "docs/design/app/index.md").is_file() and not (own.is_file() and '"app/index.md"' in own.read_text()):
        given = {n: text.replace(APP, "") for n, text in given.items()}
    body = dict(sorted({**(base or (FULL if p.state(cid)["track"] == "full" else LITE)), **given}.items()))
    if p.state(cid).get("skip_specs") and body.get(5) and "No behaviour change:" not in body[5]:
        body[5] += "\nNo behaviour change: the same commands answer the same.\n"
    if p.state(cid)["kind"] == "docs" and "<!-- code:" not in body.get(8, ""):
        body[8] = re.sub(r"(?m)^(### Requirement:.*\nChange: (?:added|modified)\n\n.+\n)", r"\1\n<!-- code:specmaker/project.md:1 -->\n", body.get(8, ""))
    ids = re.findall(r"### Requirement: \[([A-Z0-9-]+)\][^\n]*\nChange: (\w+)", re.sub(r"(?s)<!--.*?-->", "", body.get(8, "")))
    if 2 not in given and (old := [x for x, how in ids if how != "added"]):
        body[2] = f"Changes {', '.join(old)}.\n\n{body[2]}"
    if 3 not in given and 3 in body:
        rows = "".join(f"| {x} | G1 | It stays as it is | None found in the code | Kept |\n" for x, how in ids if how != "removed")
        body[3] = body[3].replace("\nContradictions", f"{rows}\nContradictions", 1)
    if "| Component |" not in body.get(2, "| Component |") and body.get(8):
        write_sections(f, body)
        body[2] += rework_rows(p, cid, **getattr(p, "outcomes", {}))
    confirm(p, cid, body.get(1, ""), body.get(2, ""))
    write_sections(f, body)
    return f


def _evidence(p: Project, c, w, make: bool) -> str:
    """A line of code in the folder of this row. In a test where nothing was built there, one file is made for it (`make`)."""
    from ayuna_specmaker.rework import _places, effective_system, living_before
    living, after = living_before(c)[0], effective_system(c)[0]
    place = next((x for x in _places(w.component, living, after) if x.label == w.where), None) if w.component in after.comps else None
    for folder in place.folders if place else ["."]:
        at = p.tmp / folder
        f = at if at.is_file() else next((f for f in sorted(at.rglob("*")) if f.is_file() and ".git/" not in f.as_posix() and f.stat().st_size and f.suffix != ".xml"), None)
        if f:
            return f"code:{f.relative_to(p.tmp).as_posix()}:1"
    if make:
        p.write(f"{place.folders[0]}/here.txt", "here")
    return f"code:{place.folders[0]}/here.txt:1"


def rework_rows(p: Project, cid: str, **outcome: str) -> str:
    """The table that section 2 needs for the record as it is written. Each row says 'not affected', or what `outcome` has for a
    component (underscores for hyphens), or for one of its implementations (`lib-c@js`)."""
    from ayuna_specmaker.model.workspace import Workspace
    from ayuna_specmaker.rework import HEAD, signed_works, wanted
    c = Workspace(p.tmp / "specmaker").change(cid)
    rows = []
    for w in (w for w in wanted(c, signed_works(c.ws)) if not w.unbuilt):
        how = outcome.get(f"{w.component}@{w.where}") or outcome.get(w.component.replace("-", "_"), "not affected")
        rows.append(w.line().removesuffix("| |") + f"{how} | {getattr(p, 'evidence', '') or _evidence(p, c, w, how != 'rework')} shows it |")
    return "\n" + "\n".join([HEAD, "|---|---|---|---|---|", *rows]) + "\n" if rows else ""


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
    drafts, aside = p.change(cid) / "contracts", p.change(cid) / "contracts.later"
    if drafts.is_dir():
        drafts.rename(aside)
    r = p.run("impact", cid, "--confirm", "yes, that is all", ok=None)
    if aside.is_dir():
        aside.rename(drafts)
    if r.returncode and "already" not in r.stdout:
        raise AssertionError(r.stdout + r.stderr + (log.read_text() if log.is_file() else ""))


def design(p: Project, sections: dict[int, str] | None = None) -> None:
    """The whole record, in its order: sections 1 to 5 in ideate, then the rest. Leaves the change in propose."""
    if p.state()["phase"] == "ideate":
        drafts, aside = p.change() / "contracts", p.change() / "contracts.ideate"          # drafts come after ideate
        if drafts.is_dir():
            drafts.rename(aside)
        record(p, sections={**(sections or {}), 6: "", 7: "", 8: ""})
        reviews(p)
        p.run("phase", "session-expiry", "propose")
        if aside.is_dir():
            aside.rename(drafts)
    record(p, sections=sections)


PARAPHRASE = "## What this proposes\n\nSessions end.\n\n## How the existing system works, per these documents\n\nThey never end.\n\n"


def report(version: str = "", items: tuple = (), mark: str = "same", findings: str = "None above a Nit.", verdict: str = "PASS",
           name: str = "accredit-r1-challenger.md", folder: Path | None = None) -> str:
    """A reviewer's report, with every listed item marked. `folder`: what its earlier report there found is fixed."""
    n, lens = re.fullmatch(r"(?:accredit|ideate)-r(\d+)-([\w-]+?)(?:\.md)?", name).groups()
    before = [f for k in range(1, int(n)) if folder and (f := folder / f"accredit-r{k}-{lens}.md").is_file()][-1:]
    found = [g for f in before for g in re.findall(r"(?m)^### (G\d+) \[(?:Blocker|Major)\]", f.read_text())]
    earlier = "## Earlier findings\n\n| Finding | Now |\n|---|---|\n" + "".join(f"| {g} | fixed |\n" for g in found) + "\n" if found else ""
    table = "\n".join(["| Item | Mark | Reason |", "|---|---|---|", *(f"| {x} | {mark} | compared |" for x in items)])
    return (f"# {lens.capitalize()} review - round {n}\n- Isolation: full\n- Version: {version}\n- Verdict: {verdict}\n\n{PARAPHRASE}## Changes\n\n{table}\n\n{earlier}## Findings\n\n{findings}\n")


def forget(p: Project, cid: str = "session-expiry") -> None:
    """As if the script had read none of the reports yet: a test that tries several texts for one report starts anew with each."""
    p.edit(lambda st: st.update(seen={}, rounds={}), cid)


def reviews(p: Project, cid: str = "session-expiry", mark: str = "same", wording: bool = False, more: str = "") -> int:
    """Prepare a round, and write the reports it asks for. `more`: the user allows it after the last one. Returns the round."""
    out = p.run("check", cid, "design", "--prepare-review", *(["--wording-only"] if wording else []), *(["--one-more", more] if more else [])).stdout
    n = int(re.search(r"^round (\d+)", out, re.MULTILINE)[1])
    v = json.loads((p.change(cid) / f"reviews/design-r{n}.json").read_text())
    for name in re.findall(r"-> reviews/(\S+)", out):
        p.write(f"specmaker/changes/{cid}/reviews/{name}", report(v["fingerprint"], tuple(v["changed"]), mark, name=name, folder=p.change(cid) / "reviews"))
        if name.endswith("comprehension.md"):
            p.run("ledger", cid, "--kind", "answer", "--ref", f"{name[:-3]}#paraphrase", "Yes, that is what I meant.")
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


def with_proof(p: Project, n: int, cid: str, text: str) -> str:
    """A verifier's report with a row for each scenario and part that the instructions name."""
    told = [json.loads(m[1]) for f in sorted((p.change(cid) / "reviews/instructions").glob(f"sprint-{n:02d}-*.md")) if (m := re.search(r"<!-- inputs: (\{.*\}) -->", f.read_text()))]
    x = told[-1] if told else {}
    table = "| Scenario | Implemented at | Test | Test is meaningful | Result |\n|---|---|---|---|---|\n" + "".join(
        f"| {sc} | code:specmaker/project.md:1 | test_{sc.replace('-', '_')} | yes | passed |\n" for sc in x.get("scenarios", []))
    rows = "".join(f"| as designed | record {y} | code:src | match |\n" for y in x.get("parts", []))
    return "- Isolation: full\n\n" + text.replace("## Design conformance", table + "\n## Design conformance", 1).replace("| as designed | record#7", rows + "| as designed | record#7", 1)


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
    p.write(f"specmaker/changes/{cid}/reviews/{m[1] if m else name + '-verification.md'}", with_proof(p, n, cid, text) + "\n- Code: " + re.search(r"^Code: (\w+)", out, re.MULTILINE)[1] + "\n")


def requirement(rid: str = "AUTH-04", title: str = "Idle expiry", change: str = "added") -> str:
    return (f"### Requirement: [{rid}] {title}\n" + (f"Change: {change}\n" if change else "")
            + f"\nThe system SHALL end idle sessions.\n\n#### Scenario: [{rid}.1] Idle\n- **WHEN** idle 30 minutes\n"
              "- **THEN** the session ends\n")


# The first change of a project describes its one component. `record` leaves this out when the master has it.
APP = "## Page: app/index.md\n\n## Component\n\n### Component: app\nChange: added\n\n- Kind: application\n- Path: .\n- Depends on: none\n\n"


def on_page(cap: str, *requirements: str, new: bool = False) -> str:
    """Changes of section 8 to the requirements of one page of the component app."""
    purpose = ("## Overview\n\n### Purpose\nChange: added\n\n"
               f"Behaviour of {cap}, described for every part that relies on it.\n\n") if new else ""
    return f"{APP if new else ''}## Page: app/{cap}.md\n\n{purpose}## Requirements\n\n" + "\n".join(requirements)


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


def write_area(p: Project, cap: str, prefix: str = "", text: str = "", of: str = "app", fields: str = "- Kind: application\n- Path: .\n") -> Path:
    """Put the page of a capability into the master, with its component, and bring the script's lists up to date."""
    page = p.write(f"docs/design/{of}/{cap}.md", text or area_page(cap, prefix))
    if not (page_of := p.tmp / f"docs/design/{of}/index.md").is_file():
        p.write(f"docs/design/{of}/index.md", f"# {of}\n\n## Component\n\n### Component: {of}\n\n{fields}")
    assert page_of.is_file()
    relist(p)
    return page


def relist(p: Project) -> None:
    """Write the lists that the script keeps, on the pages and in the website."""
    from ayuna_specmaker.model.blocks import write_page
    from ayuna_specmaker.model.master import contract_files, finish, load_master
    from ayuna_specmaker.model.workspace import Workspace
    from ayuna_specmaker.setup.site import site_edits
    ws = Workspace(p.tmp / "specmaker")
    before = load_master(ws).pages
    pages = finish(before, contract_files(ws))
    for path in [x for x in pages if pages[x] != before[x]]:
        (ws.design / path).write_text(write_page(path, pages[path]))
    for e in site_edits(ws, pages):
        e.path.write_text(e.new or "")


def without_shared(text: str) -> str:
    """project.md without the section Shared Paths of the template, for a test that writes its own."""
    return re.sub(r"(?ms)^## Shared Paths\n.*?(?=^## |\Z)", "", text)

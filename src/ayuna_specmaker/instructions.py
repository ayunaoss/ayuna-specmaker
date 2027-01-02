"""The instruction file of each reviewer and verifier (design 11.3). It comes from fixed text and holds its inputs, so `ask`
and `sign` render it again and see any edit. That a reviewer really used it is self-reported."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError

from .guides import GUIDES
from .linked.projects import other_projects
from .model.blocks import IMPLEMENTATIONS, component_of
from .model.building import load_record
from .model.design_files import design_digests
from .model.master import contract_files, load_master
from .model.record import WHERE, record_file
from .model.roadmap import ROADMAP_FILE
from .model.rounds import earlier_reports
from .model.state import Strict, first_problem
from .model.versions import Version
from .model.workspace import Change
from .system.places import read_places
from .util import read, write_text

FOLDER = "reviews/instructions"
INPUTS_RE = re.compile(r"(?m)^<!-- inputs: (\{.*\}) -->$")
WHOLE_MASTER = ("consistency", "codebase", "challenger")
BLIND = "comprehension"                 # gets only the design files: it tests whether they stand on their own


class Inputs(Strict):
    """All that the text depends on. Paths start at the project's root."""

    change: str
    who: str                            # the reviewer: critic, lens-ux, verifier ...
    mode: Literal["REVIEW", "BRAINSTORM", "VERIFY"]
    track: str
    spike: bool
    round: int
    report: str
    files: list[str]
    ledger: str = ""
    charter: str = ""
    changes: str = ""                   # the list of items to mark
    version: str = ""
    code: str = ""                      # the verifier: fingerprint and base commit of the code
    base: str = ""
    departures: list[str] = Field(default_factory=list)          # blocks that earlier sprints left different from the design
    projects: list[str] = Field(default_factory=list)            # the other projects with code of these components
    contracts: list[str] = Field(default_factory=list)           # the verifier: signed contracts that the code has in another form
    earlier: list[str] = Field(default_factory=list)             # earlier reports of this review, or of this sprint
    scenarios: list[str] = Field(default_factory=list)           # the verifier: what its two tables have a row for
    parts: list[str] = Field(default_factory=list)
    again: bool = False                 # a re-review of the design: findings say where they come from
    newer: list[str] = Field(default_factory=list, exclude=True)  # not written: files that may have come after the reviewer started


LATER = ("scenarios", "parts", "projects", "contracts", "earlier", "again")       # written only when they say something


def render(x: Inputs) -> str:
    said = {k: v for k, v in x.model_dump().items() if v or k not in LATER}
    persona = [read(GUIDES / "reviewers" / f"{x.who}.md")]
    if x.who == "verifier":
        persona += [read(GUIDES / "reviewers/verifier-spike.md")] if x.spike else []
        persona.append(read(GUIDES / "reviewers/verifier-report.md"))
    elif x.spike:
        persona.append(read(GUIDES / "reviewers/readiness-spike.md"))
    out = [f"# Instructions: {x.who}, round {x.round}, {x.change}", "", f"<!-- inputs: {json.dumps(said, sort_keys=True)} -->", "",
           "You are a fresh-context reviewer: you have no memory of any conversation. Use only the files listed here"
           + (", and the code of the repository" if x.who in ("verifier", "consistency", "codebase", "challenger") else "")
           + ". Paths start at the project's root.", "", "## Read", "", *(f"- {f}" for f in x.files)]
    if x.who != BLIND:
        out.append("- Pages and records that these documents link to, when you need them.")
    if x.projects:
        out.append(f"- Some of these components are built in other projects: {', '.join(x.projects)}. `specmaker design --projects` prints where each is checked out on "
                   "this machine. Name what you find there as code:<project>:<path>:<line>. What you can't read is unknown: say so, and don't guess.")
    out += [f"- The signed contract {signed} against {here}: must they say the same? Report a difference as a finding." for signed, here in (c.split(" -> ") for c in x.contracts)]
    if x.charter:
        out.append(f"- Project charter: {x.charter}")
    if x.ledger:
        out.append(f"- Settled review outcomes: {x.ledger}. Don't raise them again without new evidence.")
    if x.changes:
        out.append(f"- What changed: {x.changes}. Mark every item in it.")
    out += ["", "## Your review", "", f"- Mode: {x.mode}. Track: {x.track}. Round: {x.round}."]
    if x.version:
        out.append(f"- Version: {x.version}. Write the line `- Version: {x.version}` into your report.")
    if x.earlier:
        out.append(f"- Earlier findings: {', '.join(x.earlier)}. First do your whole review on your own. Only then read them, and " + (
            "mark each Blocker and Major there as fixed or open, under `## Earlier findings`." if x.who == "verifier" else
            "check that each Blocker and Major there is fixed. Mark those of your own last report as fixed or open, under `## Earlier findings`: open ones are findings again."))
    if x.again:
        out.append("- This is a re-review, so each Blocker and Major also needs its line `Origin` (see the rules).")
    if x.code:
        out += [f"- Code: {x.code}. Write the line `- Code: {x.code}` into your report.",
                f"- The sprint began at commit {x.base}: `git diff {x.base[:12]}` shows what it changed."]
    if x.scenarios:
        out.append(f"- Your table of scenarios has one row for each of: {', '.join(x.scenarios)}. The script compares it with this list.")
    if x.parts:
        out.append(f"- Your table `## Design conformance` has at least one row whose Source names each of: {', '.join(x.parts)}.")
    if x.departures:
        out.append("- Earlier sprints left these blocks different from the design. Say of each whether it is open or resolved: " + ", ".join(x.departures))
    out += [f"- Write your report to {x.report}, and nothing else anywhere. Reply with only that path.", "",
            *(f"{text.strip()}\n" for text in (*persona, read(GUIDES / "reviewers/rules.md")))]
    return "\n".join(out)


def write_instructions(c: Change, name: str, x: Inputs) -> str:
    """Write the file `name`.md, unless one for the same review is there and unchanged. Returns its path in the change folder."""
    f = c.p(f"{FOLDER}/{name}.md")
    if not (f.is_file() and not problem_of(f, x)):
        f.parent.mkdir(parents=True, exist_ok=True)
        write_text(f, render(x))
    return c.rel(f)


def problem_of(f: Path, want: Inputs | None = None, earlier: bool = False) -> str:
    """What is wrong with an instruction file: edited by hand, or made for other inputs than `want`. `earlier`: of an earlier round."""
    if not f.is_file():
        return "is missing"
    text = read(f)
    m = INPUTS_RE.search(text)
    try:
        x = Inputs.model_validate_json(m[1]) if m else None
    except ValidationError as e:
        return f"has inputs that can't be read ({first_problem(e)})"
    if not x or not (GUIDES / "reviewers" / f"{x.who}.md").is_file() or render(x) != text:
        return "was edited: it isn't what the script writes for its inputs"
    # a ledger may have begun after the file was written; the reviewers of an earlier round had the documents and track of their time
    differs = [k for k in Inputs.model_fields if k not in ("files", "newer") and getattr(x, k) != getattr(want, k)
               and not (k == "ledger" and not x.ledger) and not (earlier and k in ("track", "spike"))] if want else []
    if want and (not _of_their_time(x, want) if earlier else x.files != [f for f in want.files if f in x.files or f not in want.newer]):
        differs.append("files")
    return f"isn't what this review needs: its {', '.join(differs)} differs" if differs else ""


def _of_their_time(x: Inputs, want: Inputs) -> bool:
    """Which documents an earlier round had isn't known any more, only what kind of file each must be."""
    ours = ("docs/design/", f"{want.report.split('/changes/')[0]}/design/pages/", *(f"{want.report.split('/reviews/')[0]}/{d}/" for d in ("probes", "contracts", "experiment")))
    return want.files[0] in x.files and all(f in (*want.files, *want.newer) or f.startswith(ours) and not f.endswith("/") for f in x.files)


def prompt(c: Change, path: str) -> str:
    """The whole prompt of a reviewer."""
    return f"Read {c.dir.relative_to(c.ws.project).as_posix()}/{path} and do exactly what it says."


# ---- the inputs of a design review

def for_design(c: Change, who: str, v: Version, report: str) -> Inputs:
    mode = "BRAINSTORM" if who.startswith("lens-") else "REVIEW"
    blind = who == BLIND
    here = c.dir.relative_to(c.ws.project).as_posix()
    return Inputs(change=c.id, who=who, mode=mode, track=c.track, spike=c.kind == "spike", round=v.round, report=f"{here}/{report}",
                  files=[*design_files(c), *master_files(c, who in WHOLE_MASTER), *([] if blind else _rest(c, v.stage))],
                  ledger=f"{here}/ledger.md" if mode == "REVIEW" and not blind and c.p("ledger.md").is_file() else "",
                  charter="" if blind else _in_project(c, c.ws.root / "project.md"),
                  changes=f"{here}/reviews/design-r{v.round}-changes.md" if mode == "REVIEW" and not blind else "",
                  projects=other_projects(c.ws) if who in WHOLE_MASTER else [],
                  version="" if mode == "BRAINSTORM" else v.fingerprint,
                  earlier=[f"{here}/reviews/{x}" for x in earlier_reports(c, v, who)] if mode == "REVIEW" and not blind else [],
                  again=bool(v.before) and mode == "REVIEW" and not blind,
                  newer=[*sorted(set(master_files(c, True)) - set(master_files(c, False))), _in_project(c, c.ws.design / IMPLEMENTATIONS), _in_project(c, c.ws.design / ROADMAP_FILE)])


def _in_project(c: Change, f: Path) -> str:
    return f.relative_to(c.ws.project).as_posix()


def design_files(c: Change) -> list[str]:
    """The record with its probe notes and contracts."""
    return [_in_project(c, record_file(c)), *(_in_project(c, c.p(name)) for name in design_digests(c) if name != WHERE)]


def master_files(c: Change, whole: bool) -> list[str]:
    """The pages that section 8 changes, with the signed contracts of their components, or all of them."""
    changed = {page for page, _ in load_record(c).changes}
    parts = {component_of(page) for page in changed}
    pages = load_master(c.ws).pages
    if IMPLEMENTATIONS in pages and any(x in parts for p in read_places(pages) for x in p.covers):
        changed.add(IMPLEMENTATIONS)            # where the changed components are built
    signed = [f for f in contract_files(c.ws) if whole or f.split("/")[0] in parts]
    return [_in_project(c, c.ws.design / page) for page in [*sorted(pages), *signed] if whole or page in changed or page in signed]


def _rest(c: Change, stage: str) -> list[str]:
    out = [c.ws.design / ROADMAP_FILE] if (c.ws.design / ROADMAP_FILE).is_file() else []
    if stage == "answer" and c.p("experiment").is_dir():
        out += sorted(f for f in c.p("experiment").rglob("*") if f.is_file())
    return [_in_project(c, f) for f in out]

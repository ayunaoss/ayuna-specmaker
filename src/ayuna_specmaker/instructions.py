"""The instruction file of each reviewer and verifier (design 11.3). It comes from fixed text and holds its inputs, so `ask`
and `sign` render it again and see any edit. That a reviewer really used it is self-reported."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError

from .guides import GUIDES
from .model.design_files import design_digests
from .model.master import load_master
from .model.record import WHERE, load_record, record_path
from .model.roadmap import ROADMAP_FILE
from .model.state import Strict, first_problem
from .model.workspace import Change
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
    newer: list[str] = Field(default_factory=list, exclude=True)  # not written: files that may have come after the reviewer started


def render(x: Inputs) -> str:
    persona = [read(GUIDES / "reviewers" / f"{x.who}.md")]
    if x.who == "verifier":
        persona += [read(GUIDES / "reviewers/verifier-spike.md")] if x.spike else []
        persona.append(read(GUIDES / "reviewers/verifier-report.md"))
    elif x.spike:
        persona.append(read(GUIDES / "reviewers/readiness-spike.md"))
    out = [f"# Instructions: {x.who}, round {x.round}, {x.change}", "", f"<!-- inputs: {json.dumps(x.model_dump(), sort_keys=True)} -->", "",
           "You are a fresh-context reviewer: you have no memory of any conversation. Use only the files listed here"
           + (", and the code of the repository" if x.who in ("verifier", "consistency", "codebase", "challenger") else "")
           + ". Paths start at the project's root.", "", "## Read", "", *(f"- {f}" for f in x.files)]
    if x.who != BLIND:
        out.append("- Pages and records that these documents link to, when you need them.")
    if x.charter:
        out.append(f"- Project charter: {x.charter}")
    if x.ledger:
        out.append(f"- Settled review outcomes: {x.ledger}. Don't raise them again without new evidence.")
    if x.changes:
        out.append(f"- What changed: {x.changes}. Mark every item in it.")
    out += ["", "## Your review", "", f"- Mode: {x.mode}. Track: {x.track}. Round: {x.round}."]
    if x.version:
        out.append(f"- Version: {x.version}. Write the line `- Version: {x.version}` into your report.")
    if x.code:
        out += [f"- Code: {x.code}. Write the line `- Code: {x.code}` into your report.",
                f"- The sprint began at commit {x.base}: `git diff {x.base[:12]}` shows what it changed."]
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
    ours = ("docs/design/", *(f"{want.report.split('/reviews/')[0]}/{d}/" for d in ("probes", "contracts", "experiment")))
    return want.files[0] in x.files and all(f in (*want.files, *want.newer) or f.startswith(ours) and not f.endswith("/") for f in x.files)


def prompt(c: Change, path: str) -> str:
    """The whole prompt of a reviewer."""
    return f"Read {c.dir.relative_to(c.ws.project).as_posix()}/{path} and do exactly what it says."


# ---- the inputs of a design review

def for_design(c: Change, who: str, round_: int, version: str, report: str, stage: str) -> Inputs:
    mode = "BRAINSTORM" if who.startswith("lens-") else "REVIEW"
    blind = who == BLIND
    here = c.dir.relative_to(c.ws.project).as_posix()
    return Inputs(change=c.id, who=who, mode=mode, track=c.track, spike=c.kind == "spike", round=round_, report=f"{here}/{report}",
                  files=[*design_files(c), *master_files(c, who in WHOLE_MASTER), *([] if blind else _rest(c, stage))],
                  ledger=f"{here}/ledger.md" if mode == "REVIEW" and not blind and c.p("ledger.md").is_file() else "",
                  charter="" if blind else _in_project(c, c.ws.root / "project.md"),
                  changes=f"{here}/reviews/design-r{round_}-changes.md" if mode == "REVIEW" and not blind else "",
                  version="" if blind or mode == "BRAINSTORM" else version,
                  newer=[*sorted(set(master_files(c, True)) - set(master_files(c, False))), _in_project(c, c.ws.root / ROADMAP_FILE)])


def _in_project(c: Change, f: Path) -> str:
    return f.relative_to(c.ws.project).as_posix()


def design_files(c: Change) -> list[str]:
    """The record with its probe notes and contracts."""
    return [_in_project(c, record_path(c.ws, c.id)), *(_in_project(c, c.p(name)) for name in design_digests(c) if name != WHERE)]


def master_files(c: Change, whole: bool) -> list[str]:
    """The pages that section 8 changes, or all of them."""
    changed = {page for page, _ in load_record(c).changes}
    return [_in_project(c, c.ws.design / page) for page in sorted(load_master(c.ws).pages) if whole or page in changed]


def _rest(c: Change, stage: str) -> list[str]:
    out = [c.ws.root / ROADMAP_FILE] if (c.ws.root / ROADMAP_FILE).is_file() else []
    if stage == "answer" and c.p("experiment").is_dir():
        out += sorted(f for f in c.p("experiment").rglob("*") if f.is_file())
    return [_in_project(c, f) for f in out]

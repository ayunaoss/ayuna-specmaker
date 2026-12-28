"""Shared test support: paths, sample documents and the Project helper that drives the script.

Not a test module. SPECMAKER is the command of the environment the tests run in."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SPECMAKER = str(Path(sys.executable).parent / "specmaker")
PACKAGE = REPO / "src" / "ayuna_specmaker"
sys.dont_write_bytecode = True


REPORT_PASS = "# Review\n- Verdict: PASS\n\n## Findings\n\nNone above a Nit.\n"


# A sprint verifier report with nothing to accept: the build matches the approved design.
VERIFIED = ("# Verification\n\n## Design conformance\n\n| Design says | Source | Built at | Result |\n|---|---|---|---|\n"
            "| as designed | record#7 | code:src | match |\n\n## Findings\n\nNone above a Nit.\n\nVerdict: PASS\n")


# Section 8 of the record of session-expiry
CHANGES = """\
- Structure: N/A: the middleware is there already
- Data: N/A: the session keeps its fields
- Interfaces: N/A: no contract changes
- Flows and errors: N/A: the scenarios say it
- Cross-cutting: N/A: nothing new
- Technology and deployment: N/A: nothing new

## Page: areas/identity/session.md

## Overview

### Purpose
Change: added

Keeps a signed-in session valid only while the user is active.

## Requirements

### Requirement: [AUTH-01] Idle expiry
Change: added

The system SHALL end a session 30 minutes after its last authenticated request.

#### Scenario: [AUTH-01.1] Idle session expires
- **GIVEN** a session idle for 31 minutes
- **WHEN** a request arrives
- **THEN** it is rejected with 401 `session_expired`

#### Scenario: [AUTH-01.2] Active session continues
- **WHEN** a request arrives after 29 idle minutes
- **THEN** it succeeds and the idle timer resets

<!--
### Requirement: [AUTH-99] Commented example must be ignored
-->
"""

NO_TOPICS = "- Structure: N/A: nothing moves\n- Interfaces: N/A: no contract changes\n\n"

NAMED_LINES = "New dependencies or services: none\n\nTouches login, secrets, personal data or payments: no\n"

# What each section holds unless a test says otherwise
FULL = {
    1: ("> **TL;DR** Expire idle sessions after 30 minutes to cut account-takeover risk.\n\n"
        "### Problem\nSessions never expire, so a stolen cookie works forever.\n\n### Users\nCustomers; security team.\n\n"
        "### Goals\n- G1: idle sessions end automatically.\n\n### Non-goals\n- NG1: no MFA in this change.\n\n"
        "### Success measures\nZero sessions older than 30 idle minutes in audit logs.\n\n"
        "### Constraints and assumptions\nMust work with the existing cookie store.\n"),
    2: "Only the session middleware changes; signing in must keep working.\n",
    3: "Idle expiry serves G1; nothing that exists does it.\n\nContradictions: none\n",
    4: ("### Unknowns\nNone - the cookie store and middleware were read before writing this.\n\n"
        "### Risks\nClock skew between nodes.\n"),
    5: ("### Solution\nThe session middleware checks last-seen time on every request.\n\n"
        "### Alternatives\nAn absolute lifetime logs out active users.\n\n### Settled for propose\nIdle timeout, not absolute.\n"),
    6: ("### D1: Keep last-seen in the session cookie store\n- Why: no new service, one extra write per request\n"
        "- Decided by: Ravi\n- Consequences: one more write per request\n- Supersedes: none\n- Costly to reverse: no\n\n"
        + NAMED_LINES),
    7: ("### Test strategy\nOne test per scenario.\n\n### Migration and rollout\nNo data moves; roll back by revert.\n\n"
        "### Phases\nOne phase.\n\n### File boundary\n`src/session.py` and `tests/test_session.py`\n"),
    8: CHANGES,
}
LITE = {
    1: "> **TL;DR** x\n\n### Problem\nx\n\n### Goals\n- G1: x\n\n### Non-goals\n- NG1: x\n",
    2: "Only what section 7 names.\n",
    3: "Contradictions: none\n",
    4: "None - the code was read before writing this.\n",
    5: "The smallest change that works.\n",
    6: "None - there was no choice to make.\n\n" + NAMED_LINES,
    7: "### Test strategy\nOne test per scenario.\n\n### File boundary\n`src/session.py` and `tests/test_session.py`\n",
    8: NO_TOPICS,
}
TITLES = {1: "Why", 2: "Impact", 3: "Challenge", 4: "Unknowns and risks", 5: "Approach", 6: "Decisions", 7: "Build",
          8: "Changes to the design"}


BACKLOG = """\
# Backlog: session-expiry

> **TL;DR** one epic.

## E1 - Idle sessions end

### F1 - Expiry middleware

#### S1 - As a user, I want idle sessions to end, so that stolen cookies expire
- **Covers**: AUTH-01.1, AUTH-01.2
- **Points**: 3
- **Priority**: Must
- **Type**: story
- [ ] T1.1 Write failing tests for AUTH-01.1, AUTH-01.2 - files: tests/test_session.py
- [ ] T1.2 Implement idle check - files: src/session.py

## Sprint Plan

| Sprint | Goal | Stories | Points |
|---|---|---|---|
| 1 | Idle sessions expire | S1 | 3 |
"""


SPRINT = """\
# Sprint 1: session-expiry

> **TL;DR** done.

## Sprint Goal
Idle sessions expire.

## Committed Stories
| Story | Points | Covers | Status |
|---|---|---|---|
| S1 | 3 | AUTH-01.1, AUTH-01.2 | done |

## Progress
- S1 done.

## Deviations
<!-- - [ ] example open question inside a comment must be ignored -->

## Verification
- Gates: PASS

## Sign-off
"""


class Project:
    def __init__(self, git: bool = True) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="specmaker-test-"))
        self.git = git
        if git:
            self.sh("git init -q && git config user.email t@example.com && git config user.name Tester")

    def sh(self, cmd: str) -> str:
        return subprocess.run(cmd, shell=True, cwd=self.tmp, check=True, capture_output=True, text=True).stdout

    def run(self, *args: str, ok: bool | None = True) -> subprocess.CompletedProcess:
        r = subprocess.run([SPECMAKER, *args], cwd=self.tmp, capture_output=True, text=True, check=False)
        if ok and r.returncode != 0:
            raise AssertionError(f"specmaker {' '.join(args)} failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")
        if ok is False and r.returncode == 0:
            raise AssertionError(f"specmaker {' '.join(args)} unexpectedly passed:\n{r.stdout}")
        return r

    def write(self, rel: str, text: str) -> Path:
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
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


def set_gate_mode(p: Project, mode: str) -> None:
    pm = p.tmp / "specmaker" / "project.md"
    pm.write_text(re.sub(r"(?m)^- Human gates: \w+$", f"- Human gates: {mode}", pm.read_text()))


def chat_gates(p: Project) -> None:
    """Most tests drive the script without a person, so they use chat-mode human gates."""
    set_gate_mode(p, "chat")


def set_gates(p: Project, cmd: str = "python3 -c 'pass'") -> None:
    pm = p.tmp / "specmaker" / "project.md"
    text = pm.read_text()
    text = text.replace('- test: `echo "replace with your test command" && exit 1`', f"- test: `{cmd}`")
    pm.write_text(text)


def record(p: Project, cid: str = "session-expiry", sections: dict[int, str] | None = None, base: dict | None = None) -> Path:
    """Write the record of a change below its header: `base` (the full or lite sample) with the given sections."""
    f = p.record(cid)
    head = f.read_text().split("\n## ")[0].rstrip()
    body = {**(base or (FULL if p.state(cid)["track"] == "full" else LITE)), **(sections or {})}
    f.write_text(head + "\n\n" + "\n".join(f"## {n}. {TITLES[n]}\n\n{text}" for n, text in body.items()))
    return f


def design(p: Project, sections: dict[int, str] | None = None) -> None:
    """The whole record, in its order: sections 1 to 5 in ideate, then the rest. Leaves the change in propose."""
    if p.state()["phase"] == "ideate":
        record(p, sections={**(sections or {}), 6: "", 7: "", 8: ""})
        p.run("phase", "session-expiry", "propose")
    record(p, sections=sections)


def reviews(p: Project, lenses=("consistency", "readiness"), rnd: int = 1) -> None:
    for lens in lenses:
        p.write(f"specmaker/changes/session-expiry/reviews/accredit-r{rnd}-{lens}.md", f"# {lens}\n- Verdict: PASS\n\n## Findings\n\nNone above a Nit.\n")
    p.write("specmaker/changes/session-expiry/accreditation.md", "# Accreditation\n")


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


def docs_only_to_retro(p: Project, cid: str, changes: str, sections: dict[int, str] | None = None) -> None:
    """Start a lite docs-only change with these changes to the design and drive it to retro, ready to archive."""
    p.run("new", cid, "--track", "lite")
    p.run("set", cid, "docs_only", "true")
    record(p, cid, {8: changes, **(sections or {})})
    p.run("phase", cid, "accredit")
    p.write(f"specmaker/changes/{cid}/reviews/accredit-r1-readiness.md", REPORT_PASS)
    p.write(f"specmaker/changes/{cid}/accreditation.md", "# A\n")
    p.run("accredit", cid, "--verdict", "approved", "--by", "Ravi")
    p.run("phase", cid, "retro")
    p.write(f"specmaker/changes/{cid}/retro.md", "# R\n")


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

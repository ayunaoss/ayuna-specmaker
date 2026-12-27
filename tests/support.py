"""Shared test support: paths, sample documents and the Project helper that drives the script.

Not a test module. Importing it puts the specmaker_core package on sys.path."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "skills" / "specmaker" / "scripts" / "specmaker.py"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPT.parent))   # the package the unit tests call into


REPORT_PASS = "# Review\n- Verdict: PASS\n\n## Findings\n\nNone above a Nit.\n"


# A sprint verifier report with nothing to accept: the build matches the approved design.
VERIFIED = ("# Verification\n\n## Design conformance\n\n| Design says | Source | Built at | Result |\n|---|---|---|---|\n"
            "| as designed | doc:lld.md#2 | code:src | match |\n\n## Findings\n\nNone above a Nit.\n\nVerdict: PASS\n")


HLD = """\
# HLD: Session expiry

> **TL;DR** Expire idle sessions after 30 minutes to cut account-takeover risk.

## 1. Problem Statement
Sessions never expire, so a stolen cookie works forever.
## 2. Users and Stakeholders
Customers; security team.
## 3. Goals
- G1: idle sessions end automatically.
## 4. Non-Goals
- NG1: no MFA in this change.
## 5. Success Measures
Zero sessions older than 30 idle minutes in audit logs.
## 6. Constraints and Assumptions
Must work with the existing cookie store.
## 7. Solution Overview
The session middleware checks last-seen time on every request.
## 8. Alternatives Weighed
### A1: absolute lifetime
- Why not: logs out active users.
## 9. Risks and Open Questions
Clock skew between nodes.
## 10. Key Decisions Carried Forward
Idle timeout, not absolute.
## 11. Unknowns
None - the cookie store and middleware were read before writing this.
"""


LLD_SECTIONS = ["Context and Scope", "Architecture", "Data Model", "Interfaces and Contracts",
                "Behaviour and Error Handling", "Cross-Cutting Concerns", "Technology and Deployment",
                "Alternatives Considered", "Test Strategy", "Migration and Rollout",
                "Implementation Phases", "File Boundary", "Risks and Mitigations", "Traceability", "Unknowns"]


def lld() -> str:
    body = "# LLD: Session expiry\n\n> **TL;DR** Middleware rejects idle sessions.\n\n"
    for i, s in enumerate(LLD_SECTIONS, 1):
        text = ("None - the cookie store was read before writing this." if s == "Unknowns"
                else f"Content for {s.lower()}: src/session.py and tests/test_session.py.")
        body += f"## {i}. {s}\n\n{text}\n\n"
    return body


SPEC = """\
# identity/session

## Purpose

Keeps a signed-in session valid only while the user is active.

## ADDED Requirements

### Requirement: [AUTH-01] Idle expiry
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


ADR = """\
# ADR-0001: Store last-seen in the session cookie store

- Status: Accepted
- Date: 2026-11-24

## Context
Need last-seen time per session.

## Decision Drivers
- latency

## Options Considered
### Option 1: cookie store
- Pros: no new infra
### Option 2: Redis
- Cons: new infra

## Decision
Option 1.

## Consequences
One extra write per request.
"""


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

    def run(self, *args: str, ok: bool = True) -> subprocess.CompletedProcess:
        r = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.tmp, capture_output=True, text=True)
        if ok and r.returncode != 0:
            raise AssertionError(f"specmaker {' '.join(args)} failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")
        if not ok and r.returncode == 0:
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


def design(p: Project) -> None:
    c = "specmaker/changes/session-expiry/"
    p.write(c + "hld.md", HLD)
    p.write(c + "lld.md", lld())
    p.write(c + "specs/identity/session/spec.md", SPEC)
    p.write(c + "adrs/0001-cookie-last-seen.md", ADR)


def reviews(p: Project, lenses=("consistency", "readiness"), rnd: int = 1) -> None:
    for lens in lenses:
        p.write(f"specmaker/changes/session-expiry/reviews/accredit-r{rnd}-{lens}.md", f"# {lens}\n- Verdict: PASS\n\n## Findings\n\nNone above a Nit.\n")
    p.write("specmaker/changes/session-expiry/accreditation.md", "# Accreditation\n")


ADD_REQUIREMENT = ("# identity/session\n\n## ADDED Requirements\n\n### Requirement: [AUTH-04] Idle expiry\n"
                   "The system SHALL end idle sessions.\n\n#### Scenario: [AUTH-04.1] Idle\n- **WHEN** idle 30 minutes\n"
                   "- **THEN** the session ends\n")


def docs_only_to_retro(p: Project, cid: str, delta: str, cap: str = "identity/session") -> None:
    """Start a lite docs-only change with one delta spec and drive it to retro, ready to archive."""
    p.run("new", cid, "--track", "lite")
    p.run("set", cid, "docs_only", "true")
    p.write(f"specmaker/changes/{cid}/lld.md", "# LLD\n\n> **TL;DR** x\n\n## Architecture\nx\n## Interfaces\nx\n"
            "## Test Strategy\nx\n## File Boundary\nnone (documentation only)\n")
    p.write(f"specmaker/changes/{cid}/specs/{cap}/spec.md", delta)
    p.run("phase", cid, "accredit")
    p.write(f"specmaker/changes/{cid}/reviews/accredit-r1-readiness.md", REPORT_PASS)
    p.write(f"specmaker/changes/{cid}/accreditation.md", "# A\n")
    p.run("accredit", cid, "--verdict", "approved", "--by", "Ravi")
    p.run("phase", cid, "retro")
    p.write(f"specmaker/changes/{cid}/retro.md", "# R\n")


def living_spec(cap: str, prefix: str) -> str:
    return (f"# {cap}\n\n## Purpose\n\nBehaviour of {cap}, described for every part that relies on it.\n\n"
            f"## Requirements\n\n### Requirement: [{prefix}-01] Works\nThe system SHALL work.\n\n"
            f"#### Scenario: [{prefix}-01.1] It works\n- **WHEN** called\n- **THEN** it works\n")

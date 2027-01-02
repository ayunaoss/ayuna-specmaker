"""Sample documents of a project, for the tests. Not a test module."""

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

## Page: app/index.md

## Component

### Component: app
Change: added

- Kind: application
- Path: .
- Depends on: none

## Page: app/identity/session.md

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

CHALLENGE = ("| Requirement | Goal | Without it | Simpler or existing option checked | Outcome |\n|---|---|---|---|---|\n"
             "| G1 | G1 | A stolen cookie works forever | None found in the framework's settings | Kept |\n")

# What each section holds unless a test says otherwise
FULL = {
    1: ("> **TL;DR** Expire idle sessions after 30 minutes to cut account-takeover risk.\n\n"
        "### Problem\nSessions never expire, so a stolen cookie works forever.\n\n### Users\nCustomers; security team.\n\n"
        "### Goals\n- G1: idle sessions end automatically.\n\n### Non-goals\n- NG1: no MFA in this change.\n\n"
        "### Success measures\nZero sessions older than 30 idle minutes in audit logs.\n\n"
        "### Constraints and assumptions\nMust work with the existing cookie store.\n"),
    2: "Only the session middleware changes, in `src/` and `tests/`.\n\n### Must keep working\nNone: no test covers what was there.\n",
    3: CHALLENGE + "\nContradictions: none\n",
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
    2: "Only `src/` and `tests/`.\n\n### Must keep working\nNone: no test covers what was there.\n",
    3: CHALLENGE + "\nContradictions: none\n",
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
- **Design**: Build, D1
- **Points**: 3
- **Priority**: Must
- **Depends**: none
- **Type**: story
- [ ] T1.1 Write failing tests for AUTH-01.1, AUTH-01.2 - files: tests/test_session.py - needs: none
- [ ] T1.2 Implement idle check - files: src/session.py - needs: T1.1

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
- Manually verified scenarios: none
- Known issues carried forward: none

## Demo
Wait 31 minutes, then send a request: it answers 401.
"""

# A retro with every field that `archive` asks for, of the full and of the short form
RETRO = """\
# Retro

> **TL;DR** Shipped as planned.

- Shipped: the idle expiry
- Drift: none
- Lesson: none: nothing surprised us
- Stories sized wrong, and why: none

## Outcome
G1 is met.

## What Helped
Small stories.

## What Hurt
Nothing.

## Lessons and Actions
None.
"""

TICKED = BACKLOG.replace("- [ ]", "- [x]")

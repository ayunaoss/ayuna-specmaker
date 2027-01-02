# Retro: idle-session-timeout

> **TL;DR** Shipped both limits in two sprints, as planned (6/6 points). The
> lesson that matters: behaviour a client can observe belongs in a scenario, even
> when it seems minor. We declined that finding in the design review and then
> carried a related test gap through two sprints.

## Outcome

G1 to G3 are delivered: idle expiry (SESS-02), absolute lifetime (SESS-03),
and distinct reason codes. The success measures are checked by the weekly
security probe (13-hour-old token replay) and by the `signed-out` support tag
from 2026-11-17.

## Metrics

| Measure | Value |
|---|---|
| Sprints: appetite / planned / run | 3 / 2 / 2 |
| Points planned / done | 6 / 6 |
| Stops (failed attempts, hours) | 0 |
| Longest wait from passing gates to a signature | 0.6 hours |
| Review rounds of the design | 2 |
| Findings: Blocker / Major / Nit | 0 / 3 / 3 |
| Findings of a re-review that were there before | 0 |
| Items accepted as weaker | 0 |
| Amendments | 0 |
| Deviations recorded | 1 |
| Gate failures | 0 |
| Verifier FAIL rounds | 0 |
| Accepted test gaps | 0 |
| Change requests: received / rejected / deferred / backlog / amend | 0 / 0 / 0 / 0 / 0 |
| Blocker requests | 0 |
| Rewinds | 0 |
| Unknowns registered: resolve / probe / spike / assume | 1 / 0 / 0 / 0 |
| Escaped unknowns (found after the approval) | 0 |

- Stories sized wrong, and why: none

## What Helped

- The fake clock (D2) made the 12-hour test run in milliseconds.
- Two reviewers independently raised the precedence question, which made the
  trade-off explicit (L-005) instead of accidental.

## What Hurt

- The quick preset has no zoom-out reviewer, so no one asked whether 12 hours fits
  night-shift users. Support may surface it.
- The sprint 1 verifier nit was not turned into a task, so it reappeared as a
  Major in sprint 2.

## Lessons and Actions

| Lesson | Action | Applied to |
|---|---|---|
| Error codes clients can see are contract, not a detail | Add rule "propose: every client-visible error code appears in a scenario" | project.md (Rules by Phase) |
| Verifier notes evaporate between sprints | Add rule "sprint: each verifier finding becomes a task or a ledger decision before sign-off" | project.md (Rules by Phase) |
| Security ticket was not linked | Reference SEC-114 in the record of the next session change | team habit |

## Changes to the Master

- index.md: added Time
- index.md: added Sessions live on the server
- notes-api/identity/session.md: modified Requirement: [SESS-02] Session validity
- notes-api/identity/session.md: added Requirement: [SESS-03] Absolute session lifetime
- notes-api/identity/session.md: modified Session
- notes-api/identity/session.md: modified SessionStore
- notes-api/identity/session.md: added Validating a token

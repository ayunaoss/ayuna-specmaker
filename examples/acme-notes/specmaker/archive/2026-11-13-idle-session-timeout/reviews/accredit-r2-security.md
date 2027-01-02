# Security review - round 2
- Target: docs/design/decisions/idle-session-timeout.md
- Version: 1880dcacd81e1ddf
- Mode: REVIEW | Model: (reviewer model) | Isolation: full
- Verdict: PASS

## Changes

| Item | Mark | Reason |
|---|---|---|
| SESS-02 | stronger | a token now also ends after 30 idle minutes; sign-out is unchanged |
| SESS-02.1 | same | only a session in use goes on |
| notes-api/identity/session.md#session | same | two more timestamps, no new personal data |
| notes-api/identity/session.md#sessionstore | same | the same calls, two more reason codes |

## Findings

None above a Nit. Tokens stay unguessable and are never logged. The reason codes
tell only that a token once existed (D1).

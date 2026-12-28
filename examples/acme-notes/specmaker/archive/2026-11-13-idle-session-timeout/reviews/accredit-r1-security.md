# Security review - round 1
- Target: docs/design/decisions/idle-session-timeout.md
- Version: c5b7696cf26b578c
- Mode: REVIEW | Model: (reviewer model) | Isolation: full
- Verdict: PASS

## Changes

| Item | Mark | Reason |
|---|---|---|
| SESS-02 | stronger | a token now also ends after 30 idle minutes; sign-out is unchanged |
| SESS-02.1 | same | only a session in use goes on |
| areas/identity/session.md#session | same | two more timestamps, no new personal data |
| areas/identity/session.md#sessionstore | same | the same calls, two more reason codes |

## Findings

None above a Nit. Tokens stay unguessable and are never logged. The reason codes
tell only that a token once existed (D1).

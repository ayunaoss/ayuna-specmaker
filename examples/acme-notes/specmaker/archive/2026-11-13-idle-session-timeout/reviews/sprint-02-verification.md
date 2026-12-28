# Verifier review - sprint 2
- Target: sprint 2 (S2); docs/design/decisions/idle-session-timeout.md
- Code: 931cb3040e85e55d
- Mode: VERIFY | Model: (reviewer model) | Isolation: full
- Verdict: PASS-WITH-NOTES

| Scenario | Implemented at | Test | Test is meaningful | Result |
|---|---|---|---|---|
| SESS-03.1 | src/notes/session.py:validate (lifetime check first) | test_absolute_lifetime_ends_active_session__SESS_03_1 | yes: stays active (never idle 30 min), crosses 12 h, asserts reason | pass |

## Design conformance

| Design says | Source | Built at | Result |
|---|---|---|---|
| 12 hours, inclusive, `session_lifetime_exceeded` | doc:decisions/idle-session-timeout.md SESS-03.1 | code:src/notes/session.py:validate | match |
| the lifetime is checked before the idle limit | doc:decisions/idle-session-timeout.md #8 Validating a token | code:src/notes/session.py:validate | match |

## Findings
### G1 [Major] Sprint 1 nit still open: SESS-02.3's AND step is untested
- Evidence: code:tests/test_session.py:38
- Problem: the deletion after expiry could regress unnoticed.
- Suggested fix: assert `session_invalid` on a second call.

Scope: only src/notes/session.py and tests/test_session.py changed. The order
of the lifetime and idle checks matches the flow "Validating a token".

Verdict: PASS-WITH-NOTES

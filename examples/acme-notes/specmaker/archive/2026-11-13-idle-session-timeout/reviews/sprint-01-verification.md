# Verifier review - sprint 1
- Target: sprint 1 (S3, S1); docs/design/decisions/idle-session-timeout.md
- Code: dbe2f707065713e1
- Mode: VERIFY | Model: (reviewer model) | Isolation: full
- Verdict: PASS

| Scenario | Implemented at | Test | Test is meaningful | Result |
|---|---|---|---|---|
| SESS-02.1 | code:src/notes/session.py:44 (refresh `last_seen`) | test_active_session_continues_and_resets_timer__SESS_02_1 | yes: crosses 30 minutes in total, proving the reset | passed |
| SESS-02.2 | code:src/notes/session.py:59 | test_sign_out_invalidates__SESS_02_2 | yes: asserts `session_invalid` | passed |
| SESS-02.3 | code:src/notes/session.py:44 (idle check, inclusive) | test_idle_session_expires__SESS_02_3 | yes: exactly 30 minutes, asserts reason | passed |

## Design conformance

| Design says | Source | Built at | Result |
|---|---|---|---|
| `Clock` and `utc_now()` | doc:decisions/idle-session-timeout.md, D2 and index.md Cross-cutting | code:src/notes/clock.py:9 | match |
| `SessionStore(clock=utc_now)` | doc:decisions/idle-session-timeout.md #8 SessionStore | code:src/notes/session.py:32 | match |
| `created_at`, `last_seen`, both UTC | doc:decisions/idle-session-timeout.md, notes-api/identity/session Data | code:src/notes/session.py:27 | match |
| 30 minutes, inclusive, `session_expired` | doc:decisions/idle-session-timeout.md, SESS-02.3 and notes-api/identity/session Flows and errors | code:src/notes/session.py:44 | match |
| records stay on the server, with timestamps | doc:decisions/idle-session-timeout.md, D1 | code:src/notes/session.py:35 | match |
| an expired session is deleted when it is found | doc:decisions/idle-session-timeout.md, D3 | code:src/notes/session.py:54 | match |

## Findings
### G1 [Nit] SESS-02.3's AND step (later requests get `session_invalid`) is not asserted
- Evidence: code:tests/test_session.py:38
- Problem: deletion on expiry is implemented (code:src/notes/session.py:validate) but untested.
- Suggested fix: add a second `validate` call asserting `session_invalid`.

Scope: only src/notes/clock.py, src/notes/session.py and tests/test_session.py
changed, all within the task file lists. Gates passed at the reviewed state.

Verdict: PASS

# Sprint 2: idle-session-timeout

> **TL;DR** Absolute 12-hour lifetime works (SESS-03.1). The verifier's nit from
> sprint 1 was not picked up and is carried forward. Gates green.

## Sprint Goal

No session outlives 12 hours.

## Committed Stories

| Story | Size | Covers | Status |
|---|---|---|---|
| S2 | S | SESS-03.1 | done |

## Progress

- 2026-11-12 S2: test for SESS-03.1 written (24 requests at 29-minute intervals, then one more); failed as expected; lifetime check added before the idle check; 5/5 green.

## Deviations

None.

## Verification

- Gates: [reviews/sprint-02-gates.json](../reviews/sprint-02-gates.json) - PASS
- Trace: [reviews/sprint-02-trace.md](../reviews/sprint-02-trace.md) - 1/1 sprint scenario proven by a test
- Verifier: [reviews/sprint-02-verification.md](../reviews/sprint-02-verification.md) - PASS-WITH-NOTES
- Code read by a person: no M or L story
- Known issues carried forward: SESS-02.3 AND step not asserted (sprint-01 verifier G1); a follow-up for the next change that touches sessions.

## Demo

```bash
PYTHONPATH=src python3 -m pytest -v
```

`test_absolute_lifetime_ends_active_session__SESS_03_1` keeps a session busy for just over 12 hours and shows `session_lifetime_exceeded`.

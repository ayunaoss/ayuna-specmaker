# Ledger: idle-session-timeout

Append-only. Written by `specmaker ledger`. Do not edit entries; add a new one to supersede.

- **L-001** `DECISION` 2026-11-03 [ideate]: Idle timeout is 30 minutes, matching the laptop screen-lock policy; security (Dana) confirmed. Absolute lifetime 12 hours.
- **L-002** `DECISION` 2026-11-03 [ideate]: Keep server-side session records; self-expiring signed tokens rejected (dependency rule, sign-out still needs state).
- **L-003** `CONFIRMED` 2026-11-03 [ideate] (re: impact): [section 2 4da96fc303174955] Yes. Support knows that everyone signs in again after the release.
- **L-004** `KEPT` 2026-11-03 [ideate] (re: accredit-r1-challenger#G1): Dana: a copied token that a script keeps using is the case we worry about most, so the total limit stays.
- **L-005** `DECLINED` 2026-11-06 [accredit] (re: accredit-r2-comprehension#G1): Precedence (lifetime before idle) stays only in the flow "Validating a token": both reasons trigger the same client action (sign in again). Revisit if a client ever branches on the code.
- **L-006** `DECLINED` 2026-11-06 [accredit] (re: accredit-r2-consistency#G1): The same finding as accredit-r2-comprehension#G1, with the same reason (L-005).
- **L-007** `ANSWER` 2026-11-06 [accredit] (re: accredit-r2-comprehension#Q1): Yes: the HTTP layer forwards SessionExpired.reason verbatim into the 401 body (src/notes/http.py in the main product; not part of this example).
- **L-008** `ANSWER` 2026-11-06 [accredit] (re: accredit-r2-comprehension#paraphrase): Yes, that is what I meant.

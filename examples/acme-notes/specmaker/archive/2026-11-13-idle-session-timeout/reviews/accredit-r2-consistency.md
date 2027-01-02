# Consistency review - round 2
- Target: docs/design/decisions/idle-session-timeout.md; docs/design/notes-api/identity/session.md
- Version: 1880dcacd81e1ddf
- Mode: REVIEW | Model: (reviewer model) | Isolation: full
- Verdict: PASS-WITH-NOTES

## Changes

| Item | Mark | Reason |
|---|---|---|
| SESS-02 | stronger | adds the idle limit and SESS-02.3; SESS-02.2 is kept word for word |
| SESS-02.1 | same | a token in use keeps working; the limit is SESS-02's own |
| notes-api/identity/session.md#session | same | adds two fields that SESS-02 and SESS-03 need |
| notes-api/identity/session.md#sessionstore | same | adds the clock argument and two reason codes |

## Findings
### G1 [Major] Precedence of lifetime over idle expiry is hidden behaviour
- Evidence: doc:decisions/idle-session-timeout.md#8 (Validating a token) vs absent:scenario for both limits passed
- Breaks: rule:consistency-2
- Problem: same as the comprehension finding. The reason code a client receives
  is part of the contract (G3).
- Suggested fix: state precedence in SESS-03 or add a scenario.

### G2 [Nit] Success measures mention a "weekly security probe" no requirement covers
- Evidence: doc:decisions/idle-session-timeout.md#1
- Problem: it is an operational check, not system behaviour; fine to keep out of the requirements.
- Suggested fix: none needed; note it in the retro.

No contradictions found between the sections. The modified SESS-02 keeps the
scenario SESS-02.2 of the page unchanged.

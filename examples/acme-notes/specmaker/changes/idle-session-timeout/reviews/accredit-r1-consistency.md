# Consistency review - round 1
- Target: docs/design/decisions/idle-session-timeout.md; docs/design/areas/identity/session.md
- Mode: REVIEW | Model: (reviewer model) | Isolation: full
- Verdict: PASS-WITH-NOTES

## Findings
### G1 [Major] Precedence of lifetime over idle expiry is hidden behaviour
- Evidence: doc:decisions/idle-session-timeout.md#8 (Validating a token) vs absent:scenario for both limits passed
- Problem: same as the comprehension finding. The reason code a client receives
  is part of the contract (G3).
- Suggested fix: state precedence in SESS-03 or add a scenario.

### G2 [Nit] Success measures mention a "weekly security probe" no requirement covers
- Evidence: doc:decisions/idle-session-timeout.md#1
- Problem: it is an operational check, not system behaviour; fine to keep out of the requirements.
- Suggested fix: none needed; note it in the retro.

No contradictions found between the sections. The modified SESS-02 keeps the
scenario SESS-02.2 of the page unchanged.

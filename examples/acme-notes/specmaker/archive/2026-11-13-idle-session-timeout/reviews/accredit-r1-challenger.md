# Challenger review - round 1
- Target: docs/design/decisions/idle-session-timeout.md, sections 1 to 5
- Version: 6bc7cd273b6ccafc
- Mode: REVIEW | Model: (reviewer model) | Isolation: full
- Verdict: PASS-WITH-NOTES

## Findings
### G1 [Major] The total limit may be more than the finding asks for
- Evidence: doc:decisions/idle-session-timeout.md#3 (G2)
- Breaks: G2
- Problem: the October review found tokens that nobody used for weeks. The idle
  limit alone ends those.
- Suggested fix: drop G2, or say who needs it although the idle limit exists.

The other goals each answer a problem that section 1 shows, and no existing
part does the work. The proxy's timeout was checked: it ends connections only.

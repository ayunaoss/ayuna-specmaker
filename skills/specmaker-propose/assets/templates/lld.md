# LLD: <!-- title -->

> **TL;DR** <!-- Up to 5 lines: what gets built, the key technical choices (with ADR links), the riskiest part, and how it is phased. Write this last. -->

- Change: `<!-- change-id -->`
- HLD: [hld.md](hld.md) <!-- lite track: "none (lite)" -->
- Author: <!-- name -->
- Date: <!-- YYYY-MM-DD -->

## 1. Context and Scope

<!-- What this design covers and how it relates to the HLD goals (G1...). Lite track: state problem, goals, non-goals and the chosen approach here. -->

## 2. Architecture

<!-- Components, their responsibilities, and how they interact. New components versus changed ones. Use a diagram. -->

```mermaid
flowchart TB
  a[Component A] -->|call| b[Component B]
```

## 3. Data Model

<!-- Entities, fields with types and constraints, relationships, indexes, retention. Migrations of existing data. Link contracts/ for full DDL or schemas. -->

## 4. Interfaces and Contracts

<!-- Every API, event, CLI or UI contract this change adds or alters: endpoint or topic, request, response, errors, versioning. Link contracts/ files.
     With a system map, also declare each component contract this change alters, one bullet each:
     - lib-a/api: compatible
     - app-b/http: breaking (ADR 0003) -->

## 5. Behaviour and Error Handling

<!-- Key flows as sequence diagrams. Each failure mode: detection, response, user-visible effect, retry, timeout and idempotency rules. -->

## 6. Cross-Cutting Concerns

<!-- Security (authN/Z, trust boundaries, secrets), privacy, performance budgets, observability (logs, metrics, traces, alerts), accessibility, internationalisation. "N/A - <reason>" where one does not apply. -->

## 7. Technology and Deployment

<!-- Stack used for this change, with links to ADRs for anything new. Environments, deployment topology, configuration keys, feature flags, infrastructure changes, CI/CD changes.
     Give exact values (image and version, instance counts, ports, resource limits, storage, health checks, access rules,
     environment keys) and list what is left out on purpose: the sprint builds these values and adds nothing else. -->

## 8. Alternatives Considered

<!-- Design alternatives at LLD level (not covered by ADRs), and why they lost. -->

## 9. Test Strategy

<!-- Test levels (unit, integration, end-to-end, contract, performance) and what each covers. How tests name scenario IDs. Test data and environments. Coverage or quality gates. -->

## 10. Migration and Rollout

<!-- Rollout order, flags, backward compatibility, data migration, rollback plan and its trigger. "N/A - <reason>" for greenfield work. -->

## 11. Implementation Phases

<!-- Ordered phases. Each one leaves the system buildable and tested. List the scenarios each phase makes pass. -->
| Phase | Delivers | Scenarios | Exit check |
|---|---|---|---|
| P1 | | | |

## 12. File Boundary

<!-- Exact repository paths this change may create (C), modify (M) or delete (D). Globs only for generated output. No folders.
     The Path column holds only paths, in backticks. The backlog and the sprint are held to this list. -->
| Path | C/M/D | Phase | Note |
|---|---|---|---|

## 13. Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|

## 14. Unknowns

<!-- Written first, before the sections that depend on it. Every HLD unknown, with the same ID, plus any found since.
     Before accreditation every row has its last column filled:
       resolve - the answer and where it came from (ledger L-NNN, file, person)
       probe   - the answer; the probe note is probes/U<n>-<slug>.md with a '## Answer' section
       spike   - the working assumption this design is built on, and the fallback if the spike disproves it;
                 put the requirement IDs it affects under Affects: those stories wait for the spike
       assume  - the assumption and its tripwire (what would show it is wrong, and who watches for it)
     A design decision that rests on an unverified guess belongs here, not hidden in the sections above.
     No unknowns? Replace the table with "None - <why you are sure>". -->
| ID | Unknown | Affects | Class | Answer, assumption or tripwire |
|---|---|---|---|---|

## 15. Traceability

<!-- Capabilities and requirement IDs introduced or changed, and the HLD goal each serves. -->
| Capability | Requirements | HLD goal |
|---|---|---|

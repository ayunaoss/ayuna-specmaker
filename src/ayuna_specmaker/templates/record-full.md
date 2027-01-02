# title

<!-- The title and the table above section 1 belong to the script. `none` with a reason is an answer; an empty
     section is not. Nest lists by four spaces. First only Problem and section 2: the rest stays empty until the
     user has confirmed the impact. Then settle sections 1 to 5 with the user (ideate); 6 to 8 stay empty until then. -->

## 1. Why

<!-- At most 600 words. Outcomes, not features. -->

> **TL;DR** <!-- Up to 5 lines: the problem, the solution, the main trade-off, what the reader must decide. Write it last. -->

### Problem

<!-- What hurts, for whom, how often, what it costs. How is it handled now, and why is that not enough? -->

### Users

<!-- Who uses it, operates it, pays, can say no. -->

### Goals

<!-- Numbered, so that others can refer to them:
- G1: ... -->

### Non-goals

<!-- What a reasonable person might expect and won't get, with the reason. -->

### Success measures

<!-- Metric, value today, target, how and when it is measured. -->

### Constraints and assumptions

<!-- Hard limits (compliance, platform, deadline, budget). Assumptions, and how we would find out they are wrong. -->

## 2. Impact

<!-- At most 500 words. For a change of something that exists: requirements and scenarios that change, components,
     contracts and files affected (paths in backticks), who needs a migration or a notice, decisions and open changes
     it touches, and what behaves today but isn't in the master. The user confirms it before anything else is written.
     Otherwise: none, because ... When something existing is touched, add the rows that `impact <id>` prints:
| Component | Implementation | Because | Outcome | What, or why not |
|---|---|---|---|---|
| lib-a | libs/lib-a | why it is concerned | rework, or not affected | the stories, or code:<path>:<line> that shows it |
     and "### Must keep working":
- AUTH-01.1: why, or - `exact name of a test`: why -->

## 3. Challenge

<!-- At most 500 words. Everything earns its place: goals, features and capabilities first, and each
     requirement once section 8 has it.
     "None found" says where you looked. What is dropped also goes to the non-goals. -->

| Requirement | Goal | Without it | Simpler or existing option checked | Outcome, with the reason if kept against a challenge |
|---|---|---|---|---|

<!-- With the master, an accepted decision or the ledger, and how each was settled: -->

Contradictions:

## 4. Unknowns and risks

<!-- At most 700 words. -->

### Unknowns

<!-- Every question whose answer could change the design (U1, U2...). A row is never removed.
     Affects: goals, decisions or requirement IDs that depend on it. Class, and what the last column holds before
     the design is approved:
       resolve - the answer and its source (ledger L-NNN, file, person)
       probe   - the answer; the note is probes/U<n>-<slug>.md in the change folder
       spike   - the name of the spike this feature needs, and what it found
       assume  - the assumption and its tripwire (what would show it is wrong, and who watches for it)
     No unknowns? Replace the table with: None - <why you are sure> -->

| ID | Unknown | Affects | Class | Answer, assumption or tripwire |
|---|---|---|---|---|

### Risks

| Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|

## 5. Approach

<!-- At most 700 words. -->

### Solution

<!-- In plain words: the main parts, what each is responsible for, how data flows. Add a mermaid flowchart. -->

### Alternatives

<!-- Each option, "do nothing" and "reuse" included, and the concrete reason it lost. Never name a person the user
     didn't name. -->

### Settled for propose

<!-- What the design must respect, each with its ledger entry (L-NNN). -->

## 6. Decisions

<!-- At most 1500 words. One block per decision; smaller alternatives get a line. A costly one compares options, and
     section 8 adds or changes a block under "Key decisions" that names it as <change-id>/D1.

### D1: <what was decided, as a short phrase>

- Why:
- Decided by:
- Consequences:
- Supersedes: none
- Costly to reverse: yes

#### Option 1: <name>
#### Option 2: <name>

     No decision? Write: none, because ... -->

New dependencies or services:

<!-- For each one, checked before it is chosen (what can't be confirmed is an unknown):
| Dependency | Source | Known weaknesses | Maintenance | Compared with | Licence | Reach | Pinning | Checked on |
|---|---|---|---|---|---|---|---|---| -->

Touches login, secrets, personal data or payments:

## 7. Build

<!-- At most 1000 words. -->

### Test strategy

<!-- Levels and what each covers, test data and environments. Tests name scenario IDs. -->

### Migration and rollout

<!-- Order, flags, compatibility, data migration, rollback and its trigger. -->

### Phases

<!-- Ordered; each leaves the system working and tested. -->

| Phase | Delivers | Scenarios | Exit check |
|---|---|---|---|

### File boundary

<!-- Exact paths this change creates (C), modifies (M) or deletes (D), in backticks. Globs only for generated files.
     Backlog and sprints are held to this list. -->

| Path | C/M/D | Phase | Note |
|---|---|---|---|

<!-- Only when a contract of a component changes:
### Contracts

- lib-a/api: compatible
- app-b/http: breaking (D1) -->

## 8. Changes to the design

<!-- The exact new text for the pages in docs/design/; the signature copies it word for word. Format: `guide page-format`.
     Answer six topics: structure, data, interfaces, flows and errors, cross-cutting, technology and deployment.
     It lists what each covers (constraints, failure modes, security, performance, exact values...).
     A topic without a block gets a line here, before the first page:
- Data: N/A: <reason>

## Page: <component>/<capability>.md

## Requirements

### Requirement: [AREA-01] <title>
Change: added

The system SHALL ... -->

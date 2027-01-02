# title

<!-- The title and the table above section 1 belong to the script. `none` with a reason is an answer; an empty
     section is not. Nest lists by four spaces. Keep it short.
     First only Problem and section 2: goals, summary and the rest stay empty until the user has confirmed the
     impact. Section 8 last. -->

## 1. Why

<!-- At most 600 words. -->

> **TL;DR** <!-- Up to 3 lines: the problem and the fix. Write it last. -->

### Problem

### Goals

<!-- - G1: ... -->

### Non-goals

## 2. Impact

<!-- At most 500 words. Requirements, scenarios, components, contracts and files (in backticks) this touches; who
     needs a notice; decisions and open changes it touches. The user confirms it before anything else is written.
     Otherwise: none, because ... When something existing is touched, add the rows that `impact <id>` prints:
| Component | Implementation | Because | Outcome | What, or why not |
|---|---|---|---|---|
| lib-a | libs/lib-a | why it is concerned | rework, or not affected | the stories, or code:<path>:<line> that shows it |
     and "### Must keep working":
- AUTH-01.1: why, or - `exact name of a test`: why -->

## 3. Challenge

<!-- At most 500 words. Every goal and requirement earns its place.
     "None found" says where you looked. What is dropped also goes to the non-goals. -->

| Requirement | Goal | Without it | Simpler or existing option checked | Outcome, with the reason if kept against a challenge |
|---|---|---|---|---|

<!-- With the master, an accepted decision or the ledger, and how each was settled: -->

Contradictions:

## 4. Unknowns and risks

<!-- At most 700 words. Otherwise: none, because ... With unknowns, use this table (classes: resolve, probe, spike,
     assume):
| ID | Unknown | Affects | Class | Answer, assumption or tripwire |
|---|---|---|---|---| -->

## 5. Approach

<!-- At most 700 words; a sentence or two is usual. -->

## 6. Decisions

<!-- At most 1500 words. One block per decision:

### D1: <what was decided>

- Why:
- Decided by:
- Costly to reverse: no

     A costly one (yes) compares options under "#### Option 1: <name>", "#### Option 2: <name>", and section 8 adds or
     changes a block under "Key decisions" that names it as <change-id>/D1. A decision that replaces an earlier one
     has the line "- Supersedes: add-export/D2".
     No decision? Write: none, because ... -->

New dependencies or services:

<!-- Each one has its security check:
| Dependency | Source | Known weaknesses | Maintenance | Compared with | Licence | Reach | Pinning | Checked on |
|---|---|---|---|---|---|---|---|---| -->

Touches login, secrets, personal data or payments:

## 7. Build

<!-- At most 1000 words. Add "### Migration and rollout", "### Phases" or "### Contracts"
     (- app-b/http: breaking (D1)) where they apply. -->

### Test strategy

### File boundary

<!-- Exact paths this change creates (C), modifies (M) or deletes (D), in backticks. -->

| Path | C/M/D | Phase | Note |
|---|---|---|---|

## 8. Changes to the design

<!-- The exact new text for the pages in docs/design/; the signature copies it word for word. Format: `guide page-format`.
     Answer structure and interfaces, and any other topic this changes (data, flows and errors, cross-cutting,
     technology and deployment): `guide page-format` lists what each covers. A topic without a block gets a line here, before the first page:
- Structure: N/A: <reason>

## Page: <component>/<capability>.md

## Requirements

### Requirement: [AREA-01] <title>
Change: added

The system SHALL ... -->

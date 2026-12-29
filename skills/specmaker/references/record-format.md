# Record and Master Format

There are two kinds of design document, both in `docs/design/`:

| | Master: `README.md`, `components.md`, `areas/<capability>.md` | Record: `decisions/<change-id>.md` |
|---|---|---|
| Answers | What is the design now? | Why, who, when, and what exactly was decided? |
| Shows | Only what is built and archived | One change, from draft to built |
| Written by | The script, at `archive` | You, with the user; its header by the script |

Never edit the master by hand. If something in it is wrong, a change corrects
it. The folder is complete on its own: nothing in it links to a file outside
it, and code files are named as plain text.

## The record

`new` creates it. The title and the table above section 1 belong to the
script (`set <id> title "..."` changes the title). `none`, with the reason, is
an answer in any section or field; an empty one is not. Nest lists by four
spaces.

| Section | Holds |
|---|---|
| 1. Why | TL;DR, problem, users, goals (`G1`...), non-goals, success measures, constraints and assumptions |
| 2. Impact | What the change touches: requirements, scenarios, components, contracts, files; who needs a migration or a notice; decisions and open changes concerned. `### Must keep working`: scenario IDs or exact test names in backticks, one per bullet. Confirmed by the user before the rest is written |
| 3. Challenge | One row per goal, feature and, once section 8 has it, requirement; no blank cells. Outcome: kept, reused, merged or dropped, with the reason. Then `Contradictions:` |
| 4. Unknowns and risks | The register (`unknowns.md`) and the risks |
| 5. Approach | The solution in plain words, a diagram, alternatives and why they lost, what is settled for propose |
| 6. Decisions | `### D1: <what>`, with why, who decided, consequences, what it supersedes; new dependencies or services, each with its security check; the line about sensitive data |
| 7. Build | Test strategy, migration and rollout, phases, file boundary, contract declarations |
| 8. Changes to the design | The exact new text for the master (below) |

- On the full track, sections 6 to 8 stay empty until ideate is finished the
  first time. When a change returns to ideate, its text stays.
- On the lite track the record stays short: section 1 holds problem, goals and
  non-goals, section 5 a sentence or two, other fields only where they apply.
- A docs-only change leaves out sections 5 and 7, and needs only `Contradictions:` in section 3. A `roadmap` change ends with section 5. A spike has its own template (`unknowns.md`).
- `check` warns when a section is over the word limit named in the template.
- Links in sections 1 to 7 lead only to `README.md` and to records that
  were approved once. Name anything else in words: it can go away one day, and the record can't be changed then.

**Decisions.** Others refer to one as `<change-id>/D1`. A decision that
replaces an earlier one says `- Supersedes: add-export/D2`; that record must be
of a finished change. Each says `- Costly to reverse: yes` or `no`. A costly one compares at
least two options under `#### Option 1: <name>`, and section 8 adds or changes a
block under Key decisions that names it as `<change-id>/D1`. New dependencies or
services need a block under Technology and deployment.

## Section 8: the changes to the design

It is the only source of the master: `archive` copies its blocks word for
word. So write the text as it is true **after** the change, in present tense.

A **block** is a `###` heading with its text, under a `##` group. The groups
are fixed:

| Page | Groups | Blocks |
|---|---|---|
| `README.md` | Overview; Structure; Cross-cutting; Technology and deployment; Key decisions; Not covered yet | Any number |
| `components.md` | Shared paths; Components | See `system-map.md` |
| `areas/<capability>.md` | Overview; Requirements; Data; Interfaces; Flows and errors | `Purpose` under Overview; requirements; any number in the others |

````markdown
## 8. Changes to the design

- Structure: N/A: no component moves
- Interfaces: N/A: requests and responses keep their form
- Flows and errors: N/A: one check at sign-in, as the requirement says
- Cross-cutting: N/A: uses the existing log format
- Technology and deployment: N/A: nothing new

## Page: areas/identity/session.md

## Overview

### Purpose
Change: added

Keeps a signed-in person's session valid while they work, and ends it when
they stop.

## Requirements

### Requirement: [AUTH-01] Session expiry
Change: added

The system SHALL end a session 30 minutes after the last authenticated request.

#### Scenario: [AUTH-01.1] Idle session expires
- **GIVEN** a user whose last request was 31 minutes ago
- **WHEN** they make a request
- **THEN** the request is rejected with 401 and the reason `session_expired`

## Data

### Session
Change: added

| Field | Type | Meaning |
|---|---|---|
| `last_seen` | timestamp, UTC | Time of the last authenticated request |
````

- **Six topics:** structure, data, interfaces, flows and errors, cross-cutting,
  technology and deployment. On the full track each has a block or a line
  `- <Topic>: N/A: <reason>` before the first page. Lite answers structure and
  interfaces, and any other topic it changes. Go through what each covers, and
  give exact values:

| Topic | Covers |
|---|---|
| Structure | Parts, responsibilities, dependencies, what moves |
| Data | Fields and types, constraints, relationships, indexes, retention, migration of existing data |
| Interfaces | Request, response, errors, versioning |
| Flows and errors | Key flows (a sequence diagram); per failure: detection, response, what the user sees, retry, timeout, idempotency |
| Cross-cutting | Security (sign-in, permissions, trust boundaries, secrets), privacy, performance budgets, logs, metrics and alerts, accessibility, internationalisation |
| Technology and deployment | Stack, environments, topology, configuration keys, feature flags, infrastructure, CI/CD; versions, instance counts, ports, limits, storage, health checks, access rules; what is left out on purpose |

- **The line after the heading** says what happens to the block:

| `Change:` | Rules |
|---|---|
| `added` | No block with that heading or ID is on the page yet |
| `modified` | The heading or ID exists. Write the **whole** new text, with every scenario that stays |
| `removed` | Instead of the text, a line `Reason: ...` and a line `Migration: ...` (`none` is an answer) |

- **No relative links in a block:** it is read in two places. Name the page, ID
  or decision instead. Web links are fine.
- Never write `Last changed by` or `Known difference:`; those lines belong to
  the script.
- A heading is used once per page. A renamed requirement keeps its ID and is
  `modified`; any other renamed block is `removed` and `added`.
- A new capability needs its `Purpose` (at least 50 characters). To retire a
  capability, remove all blocks of its page.
- A new project's master says "Everything else" under Not covered yet. Add
  blocks there for what the pages leave out on purpose, and remove "Everything
  else" when nothing is left.

## Writing requirements

Requirements describe **observable behaviour**: what users or other systems
can rely on. Quick test: if the implementation could change without anyone
outside noticing, it is no requirement. Data, interfaces and flows have their
own groups.

- A capability is one or more kebab-case segments (`billing`,
  `identity/session`), named after a lasting behaviour, not after this
  change's work. Pick one ID prefix per area and list it in `project.md` under
  "Spec Areas".
- Each requirement states **one** behaviour, using SHALL or MUST. Keep it
  short; examples and edge cases go in scenarios.
- Each has at least one scenario, with a `**WHEN**` (or `**GIVEN**`) step and a
  `**THEN**` step. `**AND**` and `**BUT**` steps are allowed. Scenario IDs
  extend the requirement ID: `[AUTH-01.1]`, `[AUTH-01.2]`.
- Inside a requirement, only `#### Scenario:` headings are allowed. Close every
  code fence.
- Cover failure and edge behaviour (invalid input, limits, concurrency,
  permissions), not only the happy path.
- State non-functional needs (latency, availability, privacy) as requirements
  with measurable scenarios when others rely on them.
- An ID is never used again after its requirement was removed.
- A modified requirement that leaves out a scenario retires it, and a removed
  one retires them all. Tests and code that still name a retired scenario block
  retro and archive (see `trace`).

## Validation

`check <id> record` enforces all of this, and tests the master as it would be
after the change. It warns when another open change touches the same
requirement. `archive` refuses when a block that the change modifies or removes
is no longer the one the design was based on, then verifies the result, and
writes all files or none. `spec --lint` checks the master as it is.

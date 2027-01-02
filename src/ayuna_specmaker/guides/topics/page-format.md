# Section 8: the changes to the design

It is the only source of the master: the signature on the design copies its blocks word for
word. So write the text as it is true **after** the change, in present tense.

A **block** is a `###` heading with its text, under a `##` group. The groups
are fixed:

| Page | Groups | Blocks |
|---|---|---|
| `index.md`, the overall design | Overview; Structure; Cross-cutting; Technology and deployment; Key decisions; Not covered yet | Any number |
| `implementations.md` | Implementations | One for each place that builds components (`guide implementations`) |
| `<component>/index.md` | Component; Overview; Structure | The block of the component (`guide system-map-page`); any number in the others |
| `<component>/<capability>.md` | Overview; Requirements; Data; Interfaces; Flows and errors | `Purpose` under Overview; requirements; any number in the others |

````markdown
## 8. Changes to the design

- Structure: N/A: no component moves
- Interfaces: N/A: requests and responses keep their form
- Flows and errors: N/A: one check at sign-in, as the requirement says
- Cross-cutting: N/A: uses the existing log format
- Technology and deployment: N/A: nothing new

## Page: app-b/identity/session.md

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
| Structure | Parts, responsibilities, dependencies, what moves, what runs as its own process |
| Data | Fields and types, constraints, relationships, indexes, retention, migration of existing data; where it is kept, and what survives a restart |
| Interfaces | Request, response, errors, versioning; who may call it, and how that is checked; order and limits of lists |
| Flows and errors | Key flows (a sequence diagram); per failure: detection, response, what the user sees, retry, timeout, idempotency |
| Cross-cutting | Security (sign-in, permissions, trust boundaries, secrets), privacy, numbers for speed, load and availability, logs, metrics and alerts, accessibility, internationalisation |
| Technology and deployment | Stack, environments, topology, configuration keys, feature flags, how the tests are run, infrastructure, CI/CD; versions, instance counts, ports, limits, storage, health checks, access rules; what is left out on purpose |

- **The line after the heading** says what happens to the block:

| `Change:` | Rules |
|---|---|
| `added` | No block with that heading or ID is on the page yet |
| `modified` | The heading or ID exists. Write the **whole** new text, with every scenario that stays |
| `removed` | Instead of the text, a line `Reason: ...` and a line `Migration: ...` (`none` is an answer) |

- **Correct what becomes untrue,** also on pages this change is not about. A second application makes
  "One process" in `index.md` wrong, so that block is replaced too.
- **No relative links in a block:** it is read in two places. Name the page, ID
  or decision instead. Web links are fine.
- Never write `Last changed by`, `Signed, and not built yet:` or `Known difference:`; those lines belong to
  the script.
- A heading is used once per page. A renamed requirement keeps its ID and is
  `modified`; any other renamed block is `removed` and `added`.
- The first capability of a component comes with the page `<component>/index.md`.
- A new capability needs its `Purpose` (at least 50 characters). To retire a
  capability, remove all blocks of its page.
- A new project's master says "Everything else" under Not covered yet. Add
  blocks there for what the pages leave out on purpose and for what nobody has
  decided yet, such as a load goal or a backup. Remove "Everything else" when
  every part has its page; the known gaps stay.

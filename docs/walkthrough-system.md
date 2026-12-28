# Walkthrough: Acme Notes grows into a system

[The first walkthrough](walkthrough.md) took one change, idle session timeout,
from idea to archive. This one picks up where it ends: Acme Notes is one small
Python service, and product now wants search and an admin tool. Over six
changes the repository grows into a small system of a shared library, a contract
library, two applications and a tool. Two optional files carry the plan and the
structure:

- `specmaker/roadmap.md`: the milestones, and which changes belong to each.
- `docs/design/components.md`: the system map, the parts of the repository and how
  they depend on each other.

Every command output below comes from a real run on a copy of
[`examples/acme-notes`](../examples/acme-notes), trimmed where marked `...`.
`S` stands for the `specmaker` command. The recording ran with
`Human gates: unsigned`, so that it needed nobody, and a stub stood in for `buf`. In
practice Alex signs, as the first walkthrough explains.

All but one of the changes below take the **lite track**, so they skip ideate. Some
of them add a capability or a component, a signal for the full track. Here each
one is small, its design is clear before work starts, and it leaves no open
data or infrastructure question, so lite fits (see
[skip, lite or full](walkthrough-tracks.md)). The one that breaks a contract, in
Step 9, has to take the full track. The phases are the same as in the
first walkthrough, so this story covers only what is new.

---

## Step 1: plan the milestones

> **Alex:** @specmaker Product wants search, and later an admin CLI. Search needs the notes
> outside the API, so we have to pull storage out first. Can we plan that?
>
> **Agent:** Three milestones, in order: a shared notes library, then search, then the admin
> tool. Each lists the changes that deliver it. Changes that don't exist yet are fine; they
> show as planned. Here's a draft of `specmaker/roadmap.md` for you to review.

```markdown
# Roadmap

## Milestone: m1-shared-core
- Goal: note storage is a library that the API and later parts share.
- Changes: extract-notes-core

## Milestone: m2-search
- Goal: users find their notes by text.
- Changes: search-contracts, search-service, reindex-tool

## Milestone: m3-admin
- Goal: operators manage accounts from a command line tool.
- Changes: admin-cli
```

The roadmap is a plan, not a gate: nothing is ever refused because of it. Alex
reviews and commits it like any other edit.

```text
$ S roadmap
m1-shared-core  CURRENT  0/1 archived  - note storage is a library that the API and later parts share.
  extract-notes-core                       planned
m2-search  open  0/3 archived  - users find their notes by text.
  search-contracts                         planned
  search-service                           planned
  reindex-tool                             planned
m3-admin  open  0/1 archived  - operators manage accounts from a command line tool.
  admin-cli                                planned
```

## Step 2: describe what exists

Before any part is added, the map records today's repository: one
application. The tests at the root and the repository's top-level files belong
to no component, so they are shared paths. The map is a page of the master
design, so it starts with a change too: `describe-parts`, a docs-only one that
changes no requirement (`set describe-parts skip_specs true`). Section 8
of its record holds the new page:

```markdown
## Page: components.md

## Shared paths

### Shared paths
Change: added

- `README.md`
- `AGENTS.md`
- `.gitignore`
- `docs/`
- `tests/`

## Components

### Component: notes-api
Change: added

- Kind: application
- Path: src/notes
- Capabilities: identity/session
- Depends on: none
```

After a quick review, Alex signs once, and `archive` writes the page:

```text
$ S archive describe-parts
added    components.md: Shared paths
added    components.md: Component: notes-api
archived to specmaker/archive/2026-11-30-describe-parts

$ S system --lint
== system map: PASS (0 error(s), 0 warning(s))
```

From now on, components change the same way as requirements: through section 8
of a change.

## Step 3: milestone 1, a shared library

```text
$ S new extract-notes-core --track lite
created specmaker/changes/extract-notes-core/ (track=lite, phase=propose)
record: docs/design/decisions/extract-notes-core.md
```

Section 8 of its record adds a page for the new `notes/storage` capability (its
prefix, `NOTE`, joins the Spec Areas in `project.md`), takes "Notes" off the
master's list of what isn't covered yet, and changes the map:

```markdown
## Page: components.md

## Components

### Component: notes-core
Change: added

- Kind: library
- Path: libs/notes-core
- Capabilities: notes/storage
- Depends on: none
- Contracts:
  - api: `libs/notes-core/notes_core/__init__.py`
- Gates:
  - test: `python3 -m pytest -q --junitxml=build/tests.xml tests` -> `build/tests.xml`

### Component: notes-api
Change: modified

- Kind: application
- Path: src/notes
- Capabilities: identity/session
- Depends on: notes-core
```

A modified block replaces the whole component, so the agent copies `notes-api`
from the map and changes one line. `system --change` shows the map as it will
be once this change is archived:

```text
$ S system --change extract-notes-core
notes-api  (application, src/notes)
  capabilities: identity/session
  depends on: notes-core
notes-core  (library, libs/notes-core)
  capabilities: notes/storage
  contract api: libs/notes-core/notes_core/__init__.py (used by notes-api)
shared: README.md, AGENTS.md, .gitignore, docs, tests
```

The library's `api` file is a **contract**: other parts depend on it. It is new,
so nobody can be broken by it yet, and it needs no declaration.
`status` now names the milestone:

```text
$ S status extract-notes-core
# extract-notes-core - Extract notes core
...
  milestone: m1-shared-core (0/1 archived, current)
```

## Step 4: someone starts early

Dana is keen and starts the search service while milestone 1 is still open:

```text
$ S new search-service --track lite
created specmaker/changes/search-service/ (track=lite, phase=propose)

$ S roadmap
m1-shared-core  CURRENT  0/1 archived  - note storage is a library that the API and later parts share.
  extract-notes-core                       propose
m2-search  open  0/3 archived  - users find their notes by text.
...
WARN  roadmap.md: change 'search-service' (m2-search) is active while earlier milestone 'm1-shared-core' is open (extract-notes-core propose); if work there was dropped, remove it from roadmap.md
```

It is a warning, not a refusal. Alex and Dana agree that designing search in
parallel is fine, as long as it is built on the library once that lands. If a
hard order were needed, `S set search-service depends_on extract-notes-core`
would make `archive` enforce it.

## Step 5: the sprint runs the right gates

After the reviews and Alex's go-ahead for the design and the plan, sprint 1 writes
the library, its test and the one import in the API. `gates` works out what the changed files touch:

```text
$ S gates extract-notes-core 1
note: components in scope: notes-api, notes-core
note: project.md gates run too: no gates of their own: notes-api
--> unit tests: PYTHONPATH=src python3 -m pytest -q --junitxml=build/tests.xml tests
    PASS
--> byte-compile: python3 -m compileall -q src
    PASS
--> notes-core/test: python3 -m pytest -q --junitxml=build/tests.xml tests (in libs/notes-core)
    PASS
PASS - recorded in reviews/sprint-01-gates.json
...
```

- `notes-core` runs its own gate, **in its own folder**. The part after the arrow
  names the results file. That is how `gates` knows that `NOTE-01.1` has a passing test.
- `notes-api` changed too but has no gates of its own, so the project-wide
  gates from `project.md` run as well. No component goes unchecked.

`impact` lists the components touched and the contracts changed:

```text
$ S impact extract-notes-core
...
## Components

- Touched: notes-api, notes-core
- Depend on them (re-run their gates, check their scenarios): none
- Tools and scripts that support them: none
- Contracts changed:
  - notes-core/api (new): used by notes-api
```

## Step 6: the archive completes milestone 1

After Alex's signature and the retro, `archive` updates the master and reports the
milestone:

```text
$ S archive extract-notes-core
removed  README.md: Notes
added    components.md: Component: notes-core
modified components.md: Component: notes-api
added    areas/notes/storage.md: Purpose
added    areas/notes/storage.md: Requirement: [NOTE-01] Notes belong to their owner
added    areas/notes/storage.md: NoteStore
archived to specmaker/archive/2026-11-30-extract-notes-core
milestone 'm1-shared-core' complete
```

Milestone 2 is now current, and the warning about Dana's change is gone.

## Step 7: milestone 2, a contract library

Search is defined once, as a `.proto` file, and code for each language is
generated from it. That folder has no behaviour of its own, so it owns no
capability. It is a **contract library**: a library that only lists contracts.

```markdown
### Component: search-proto
Change: added

- Kind: library
- Path: proto
- Capabilities: none
- Depends on: none
- Contracts:
  - search: `proto/acme/search/v1/search.proto`
- Gates:
  - lint: `buf lint`
  - breaking: `buf breaking --against '../.git#branch=main,subdir=proto'`
```

Gates run inside `proto/`, so `buf breaking` points one level up for the git
history and names the module folder. Its change, `search-contracts`, has no
requirement changes (`set search-contracts skip_specs true`), and its only story
is an enabler.

## Step 8: the search service

Dana's `search-service` now gets its design. It adds an application that
depends on both libraries and exposes an HTTP contract. Once it is archived,
the map shows who uses what:

```text
$ S system
notes-api  (application, src/notes)
  capabilities: identity/session
  depends on: notes-core
notes-core  (library, libs/notes-core)
  capabilities: notes/storage
  contract api: libs/notes-core/notes_core/__init__.py (used by notes-api, search-service)
search-proto  (library, proto)
  contract search: proto/acme/search/v1/search.proto (used by search-service)
search-service  (application, apps/search)
  capabilities: notes/search
  depends on: notes-core, search-proto
  contract http: apps/search/openapi.yaml (used by nobody)
shared: README.md, AGENTS.md, .gitignore, docs, tests
```

`search-service` uses the proto because it **depends on** the contract library.
Nobody had to write a `Uses` line for it.

## Step 9: a breaking change, caught before any code

While planning the reindex tool, the team finds that large accounts get
thousands of hits in one response. Search must return pages, and the response
message changes shape. Alex adds a change to milestone 2 in `roadmap.md`, a
reviewed edit:

```markdown
- Changes: search-contracts, search-service, search-paging, reindex-tool
```

Changing a contract always takes the full track, so this change starts in ideate:

```text
$ S new search-paging --track full --appetite 1
created specmaker/changes/search-paging/ (track=full, phase=ideate)
...
```

On lite, the go-ahead would have been refused with "lite isn't enough". The first
backlog edits the proto, but the record declares no change of the contract.
The backlog check stops it:

```text
$ S check search-paging backlog
== backlog: FAIL (1 error(s), 0 warning(s))
  ERROR   backlog.md: S1 changes contract 'search-proto/search', which the record does not declare: `amend` the design with '- search-proto/search: compatible' or 'breaking (D<n>)' under Contracts in section 7
```

The agent declares it breaking under Contracts in section 7, but forgets the
decision:

```text
$ S check search-paging design
== design: FAIL (1 error(s), 0 warning(s))
  ERROR   record: breaking contract 'search-proto/search' needs its decision: 'breaking (D<n>)'
```

With `- search-proto/search: breaking (D1)` and the decision D1 in section 6
(option 1: page the response; option 2: keep the old RPC next to a new one), the
design passes. Then the backlog check names
the part that would break:

```text
$ S check search-paging backlog
== backlog: FAIL (1 error(s), 0 warning(s))
  ERROR   backlog.md: 'search-service' uses 'search-proto/search', which this change breaks, but no task changes 'search-service': add a story that updates it in this change
```

A second task updates `apps/search/search.py`, and the plan is complete. The
proto and its only caller change together, in one change, behind one decision:

```text
$ S impact search-paging
...
- Touched: search-proto, search-service
...
- Contracts changed:
  - search-proto/search (breaking, D1): used by search-service
```

On the full track Alex decides twice. The first decision covers the design, the
plan and the appetite together:

```text
$ S ask search-paging design
== ask design: PASS (0 error(s), 0 warning(s))
To decide: the design and plan of search-paging
...
  changes in areas/notes/search.md: modified search api
...
  sprint 1: S1 (M, 2 file(s), 1 contract(s)) Page search results
  appetite: at most 1 sprint(s)
...
```

The second one comes after the sprint, with the code and the evidence:

```text
$ S gates search-paging 1
note: components in scope: search-proto, search-service
--> search-proto/lint: buf lint (in proto)
    PASS
--> search-proto/breaking: buf breaking --against '../.git#branch=main,subdir=proto' (in proto)
    PASS
--> search-service/test: python3 -m pytest -q --junitxml=build/tests.xml tests (in apps/search)
    PASS
PASS - recorded in reviews/sprint-01-gates.json
```

All three of these were caught while the change was still being planned,
before anyone wrote code. Without a declaration, the same edit would also fail
when the sprint is asked for approval.

## Step 10: a tool that supports search, and milestone 2 is done

The reindex tool rebuilds the search index after a restore. It is a **tool**:
it isn't part of the product, but it calls the search service's HTTP API.

```markdown
### Component: reindex
Change: added

- Kind: tool
- Path: tools/reindex
- Supports: search-service
- Uses: search-service/http
- Gates:
  - test: `python3 -m pytest -q --junitxml=build/tests.xml tests` -> `build/tests.xml`
```

- `Supports` brings the tool into `impact`, and its gates into the sprint,
  whenever `search-service` changes.
- `Uses` makes it a user of the HTTP contract, so a breaking change to
  `openapi.yaml` would need a task that updates the tool.

```text
$ S archive reindex-tool
added    components.md: Component: reindex
archived to specmaker/archive/2026-11-30-reindex-tool
milestone 'm2-search' complete

$ S roadmap
m1-shared-core  done  1/1 archived  - note storage is a library that the API and later parts share.
  extract-notes-core                       archived (2026-11-30-extract-notes-core)
m2-search  done  4/4 archived  - users find their notes by text.
  search-contracts                         archived (2026-11-30-search-contracts)
  search-service                           archived (2026-11-30-search-service)
  search-paging                            archived (2026-11-30-search-paging)
  reindex-tool                             archived (2026-11-30-reindex-tool)
m3-admin  CURRENT  0/1 archived  - operators manage accounts from a command line tool.
  admin-cli                                planned
```

## Where Acme Notes ends up

```text
$ S system
notes-api  (application, src/notes)
  capabilities: identity/session
  depends on: notes-core
notes-core  (library, libs/notes-core)
  capabilities: notes/storage
  contract api: libs/notes-core/notes_core/__init__.py (used by notes-api, search-service)
search-proto  (library, proto)
  contract search: proto/acme/search/v1/search.proto (used by search-service)
search-service  (application, apps/search)
  capabilities: notes/search
  depends on: notes-core, search-proto
  contract http: apps/search/openapi.yaml (used by reindex)
reindex  (tool, tools/reindex)
  supports: search-service
  uses: search-service/http
shared: README.md, AGENTS.md, .gitignore, docs, tests

$ S doctor
...
PASS  design        docs/design/ is in order
PASS  system        components.md: 5 component(s)
PASS  roadmap       roadmap.md: current milestone m3-admin
...
```

Nobody ever edited `docs/design/components.md` by hand. Every component arrived
through a change, was reviewed and approved with that change's design, and was
written by `archive`. So the map, the other pages and the code moved together. The roadmap needed only two edits, the plan in Step 1 and the added
change in Step 9; its progress came from the changes themselves.

## What to take away

- **Plan with milestones, order with `depends_on`.** `roadmap` shows progress and
  warns when work runs ahead; `depends_on` is the only hard order.
- **Start the map from what exists.** One docs-only change; after that, components
  change with the code.
- **Gates follow the change.** A sprint runs the gates of the components its
  files touch, their dependents, the users of changed contracts and the tools
  that support them, each in its own folder. The `project.md` gates cover
  anything else.
- **Contracts make breaking changes explicit.** Declare them in section 7; a breaking
  one needs a decision and a task for every user, and specmaker finds the users.
- **Shared definitions are a contract library.** A folder of `.proto` files (or any
  schema) owns no capability; whatever depends on it is a user.

The rules behind each step are in the
[system map reference](../skills/specmaker/references/system-map.md), the
[roadmap reference](../skills/specmaker/references/roadmap.md) and
[how-to §18 and §19](how-to.md#18-grow-into-a-system-the-system-map).

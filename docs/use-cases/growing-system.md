# A growing system

> **New here?** **This page is for later: it shows how to plan several features, and a repository with several parts. For one small project you need none of it.** The agent runs the commands; people talk, decide and sign. You don't need to understand
> every line of the outputs. Words such as *gate* or *ledger* are explained in [Words](../words.md), and
> [your first change](../first-change.md) shows how to start by yourself.

[Session timeout](session-timeout.md) took one change, idle session timeout,
from idea to archive. This one picks up where it ends: Acme Notes is one small
Python service, and product now wants search and an admin tool. Over seven
changes the repository grows into a small system of a shared library, a contract
library, two applications and a tool. The plan and the structure are in `docs/design/`:

- `docs/design/roadmap.md`: the milestones, their features and what each one needs.
- `docs/design/<component>/`: a folder for each part of the system, a *component*. It says what the part is, where its code
  lies, what it needs and how it behaves.

Every command output below comes from a real run on a copy of
[`examples/acme-notes`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes), trimmed where marked `...`. The recording ran with
`Human gates: unsigned`, so that it needed nobody, and stubs stood in for `buf` and `trivy`. In
practice Alex signs, as [Session timeout](session-timeout.md) explains.

All but one of the changes below take the **lite track**, so they skip ideate. Some
of them add a capability or a component, a signal for the full track. Here each
one is small, its design is clear before work starts, and it leaves no open
data or infrastructure question, so lite fits (see
[skip, lite or full](../walkthrough-lite.md)). The one that breaks a contract, in
Step 9, has to take the full track. The phases are the same as in the
session timeout story, so this one covers only what is new.

---

```mermaid
flowchart LR
  A[One service] --> B[m1: storage<br/>becomes a library] --> C[m2: search contract,<br/>service and tool] --> D[m3: admin CLI,<br/>planned]
```

## Step 1: plan the milestones

> **Alex:** @specmaker Product wants search, and later an admin CLI. Search needs the notes
> outside the API, so we have to pull storage out first. Can we plan that?
>
> **Agent:** That is an idea with several features, so it gets a change of its own, of kind
> `roadmap`. Its record holds what all of them share: why, what they touch, and the approach. Its
> product is `docs/design/roadmap.md`: three milestones, and one row for each feature. Here's a draft.

```text
$ specmaker new plan-system --kind roadmap --title "From one service to a small system"
created specmaker/changes/plan-system/ (kind=roadmap, track=full, phase=ideate)
record: docs/design/decisions/plan-system.md
```

```markdown
# Roadmap

Acme Notes grows from one service into a small system.

## Milestone: m1-shared-core
- Goal: note storage is a library that the API and later parts share.

| Feature | What it gives | Priority | Needs | Because | Risk | Sprints |
|---|---|---|---|---|---|---|
| extract-notes-core | One note store for every part | Must | none | | Medium | 1 |

## Milestone: m2-search
- Goal: users find their notes by text.

| Feature | What it gives | Priority | Needs | Because | Risk | Sprints |
|---|---|---|---|---|---|---|
| reindex-tool | Operators rebuild the index after a restore | Should | search-service | It calls the service's API | Low | 1 |
| search-service | Search by text | Must | extract-notes-core, search-contracts | It reads the store and answers the contract | Medium | 1 |
| search-contracts | The search API, defined once | Must | none | | High | 1 |

## Milestone: m3-admin
- Goal: operators manage accounts from a command line tool.

| Feature | What it gives | Priority | Needs | Because | Risk | Sprints |
|---|---|---|---|---|---|---|
| admin-cli | Accounts without touching the database | Could | extract-notes-core | It reads notes through the library | Low | 2 |
```

The rows of a milestone may stand in any order. `roadmap` works out the order in which
they are built: first what others need, then by priority, then the higher risk:

```text
$ specmaker roadmap
m1-shared-core  CURRENT  0/1 archived  - note storage is a library that the API and later parts share.
  extract-notes-core                       planned  Must, 1 sprint(s)
m2-search  open  0/3 archived  - users find their notes by text.
  search-contracts                         planned  Must, 1 sprint(s)
  search-service                           planned  Must, 1 sprint(s), needs extract-notes-core, search-contracts
  reindex-tool                             planned  Should, 1 sprint(s), needs search-service
m3-admin  open  0/1 archived  - operators manage accounts from a command line tool.
  admin-cli                                planned  Could, 2 sprint(s), needs extract-notes-core
```

One reviewer, the **challenger**, argues against every feature: which goal does it
serve, what happens without it, and what exists already? What the challenger can't
argue away stays, and Alex signs the result:

```text
$ specmaker ask plan-system design
== ask design: PASS (0 error(s), 0 warning(s))
To decide: the roadmap of plan-system
  challenge: search-contracts: Kept
...
  roadmap: search-contracts [m2-search] The search API, defined once; Must, needs nothing, risk High, 1 sprint(s)
  roadmap: search-service [m2-search] Search by text; Must, needs extract-notes-core, search-contracts, risk Medium, 1 sprint(s)
  roadmap in order: extract-notes-core, search-contracts, search-service, reindex-tool, admin-cli
  roadmap in total: 6 sprint(s), before: 0
...
```

From here on, the roadmap changes only by signature. A feature may add or correct its
own row, and its own signature covers that. Everything else takes another
`roadmap` change.

## Step 2: make room for more parts

Until now Acme Notes was one program: its component `notes-api` covered the whole repository (`Path: .`). With more parts
coming, every folder gets one owner. Two things change.

**Files that belong to no component** are named as shared paths. They say nothing about the design, so Alex
edits them directly in `specmaker/project.md`, in a pull request of their own:

```markdown
## Shared Paths

- `README.md`
- `AGENTS.md`
- `.gitignore`
- `tests/`
```

**The component shrinks to its own folder.** That is a change of the design: `describe-parts`, a docs-only one that
changes no requirement (`set describe-parts skip_specs true`). Section 8 of its record holds the new text:

```markdown
## Page: notes-api/index.md

## Component

### Component: notes-api
Change: modified

- Kind: application
- Path: src/notes
- Depends on: none
```

After a quick review, Alex signs once, and the signature writes the page. `archive` lists what it changed and closes the change:

```text
$ specmaker archive describe-parts
modified notes-api/index.md: Component: notes-api
archived to specmaker/archive/2026-11-30-describe-parts

$ specmaker design --lint
== master design: PASS (0 error(s), 0 warning(s))
== system map: PASS (0 error(s), 0 warning(s))
```

From now on, components change the same way as requirements: through section 8
of a change.

## Step 3: milestone 1, a shared library

```text
$ specmaker new extract-notes-core --track lite
created specmaker/changes/extract-notes-core/ (track=lite, phase=propose)
record: docs/design/decisions/extract-notes-core.md
appetite: at most 1 sprint(s) (from its row of the roadmap); agree it with the user before the design is approved (`set extract-notes-core appetite <sprints>`)
```

Before anything is designed, the agent writes down what the change touches, and Alex
confirms it. Section 2 of the record names `src/notes/`, and what must keep working:
SESS-01.1, signing in. The gates prove that one again at the end.

```text
$ specmaker impact extract-notes-core --confirm "Yes, that is all it touches."
L-001: the user confirmed section 2; if it changes, it is confirmed again
```

Section 8 of its record adds the folder `notes-core` with a page for its capability `notes/storage` (its
prefix, `NOTE`, joins the Spec Areas in `project.md`), takes "Notes" off the
master's list of what isn't covered yet, and changes `notes-api`:

```markdown
## Page: notes-core/index.md

## Component

### Component: notes-core
Change: added

- Kind: library
- Path: libs/notes-core
- Depends on: none
- Contracts:
  - api: `libs/notes-core/notes_core/__init__.py`

## Page: notes-api/index.md

## Component

### Component: notes-api
Change: modified

- Kind: application
- Path: src/notes
- Depends on: notes-core
```

The library gets its own gate, a command that must pass. Gates are about the repository, so they stand in
`project.md`, after those of the whole project:

```markdown
### notes-core

- test: `python3 -m pytest -q --junitxml=build/tests.xml tests` -> `build/tests.xml`
```

`notes-api` is finished already, and this change alters it. So section 2 has a row for it in the **rework table**, which Alex
confirms with the rest. It says what happens to finished code when the design it was built to changes:

```markdown
| Component | Implementation | Because | Outcome | What, or why not |
|---|---|---|---|---|
| notes-api | src/notes | section 8 changes its design | rework | in this change |
```

A modified block replaces the whole component, so the agent copies `notes-api`
from its page and changes one line. `design --map --change` shows the map as it
will be once this change is archived:

```text
$ specmaker design --map --change extract-notes-core
notes-api  (application, src/notes)
  signed r3, built r3, complete
  capabilities: identity/session
  depends on: notes-core
notes-core  (library, libs/notes-core)
  capabilities: notes/storage
  contract api: libs/notes-core/notes_core/__init__.py (used by notes-api)
shared: README.md, AGENTS.md, .gitignore, tests
```

The library's `api` file is a **contract**: other parts depend on it. It is new,
so nobody can be broken by it yet, and it needs no declaration.
`status` now names the milestone:

```text
$ specmaker status extract-notes-core
# extract-notes-core - Extract notes core
...
  milestone: m1-shared-core (0/1 archived, current)
```

## Step 4: someone starts early

Dana is keen and starts the search service while milestone 1 is still open:

```text
$ specmaker new search-service --track lite
created specmaker/changes/search-service/ (track=lite, phase=propose)
...

$ specmaker roadmap
m1-shared-core  CURRENT  0/1 archived  - note storage is a library that the API and later parts share.
  extract-notes-core                       propose  Must, 1 sprint(s)
m2-search  open  0/3 archived  - users find their notes by text.
...
WARN  roadmap.md: 'search-service' (m2-search) is active while earlier milestone 'm1-shared-core' is open (extract-notes-core propose); if work there was dropped, take it out of the roadmap
```

The warning refuses nothing: Alex and Dana agree that designing search in parallel is
fine. Its row says that it needs `extract-notes-core`, though, so its design can be
drafted now and is agreed only when the library is archived on main. By then its real
interface is known, and nothing rests on a guess.

## Step 5: the sprint runs the right gates

After the reviews and Alex's go-ahead for the design and the plan, sprint 1 writes
the library, its test and the one import in the API. `gates` works out what the changed files touch:

```text
$ specmaker gates extract-notes-core 1
note: components in scope: notes-api, notes-core
note: project.md gates run too: no gates of their own: notes-api
--> unit tests: PYTHONPATH=src python3 -m pytest -q --junitxml=build/tests.xml tests
    PASS
--> byte-compile: python3 -m compileall -q src
    PASS
--> security: trivy fs --exit-code 1 .
    PASS
--> notes-core/test: python3 -m pytest -q --junitxml=build/tests.xml tests (in libs/notes-core)
    PASS
PASS - recorded in reviews/sprint-01-gates.json
...
```

- `notes-core` runs its own gate, **in its own folder**. The part after the arrow
  names the results file. That is how `gates` knows that `NOTE-01.1` has a passing test.
- The gate `security` runs the project's scanner in every sprint. A finding fails it. What
  someone hides with a new line in `.trivyignore`, a person accepts by name.
- `notes-api` changed too but has no gates of its own, so the project-wide
  gates from `project.md` run as well. No component goes unchecked.

`impact` lists the components touched and the contracts changed:

```text
$ specmaker impact extract-notes-core
...
## Components

- Touched: notes-api, notes-core
- Depend on them (re-run their gates, check their scenarios): none
- Tools and scripts that support them: none
- Contracts changed:
  - notes-core/api (new): used by notes-api
```

## Step 6: the archive completes milestone 1

After Alex's signature and the retro, `archive` marks the design as built and reports the
milestone:

```text
$ specmaker archive extract-notes-core
removed  index.md: Notes
added    notes-core/index.md: Component: notes-core
modified notes-api/index.md: Component: notes-api
added    notes-core/notes/storage.md: Purpose
added    notes-core/notes/storage.md: Requirement: [NOTE-01] Notes belong to their owner
added    notes-core/notes/storage.md: NoteStore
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
- Depends on: none
- Contracts:
  - search: `proto/acme/search/v1/search.proto`
```

Its gates in `project.md`:

```markdown
### search-proto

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
$ specmaker design --map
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
shared: README.md, AGENTS.md, .gitignore, tests
```

`search-service` uses the proto because it **depends on** the contract library.
Nobody had to write a `Uses` line for it.

The master also said that Acme Notes is "one process". With a second application that
is no longer true, so the same design replaces that block of `docs/design/index.md`, and
the master stays right where nobody would have looked.

## Step 9: a breaking change, caught before any code

While planning the reindex tool, the team finds that large accounts get
thousands of hits in one response. Search must return pages, and the response
message changes shape. The new change brings its own row for milestone 2, which its
signature will cover:

```markdown
| search-paging | Answers of a bounded size | Must | search-service | It changes that service's API | High | 1 |
```

Changing a contract always takes the full track, so this change starts in ideate:

```text
$ specmaker new search-paging --track full --appetite 1
created specmaker/changes/search-paging/ (track=full, phase=ideate)
...
```

On lite, `check` would have refused the design with "lite isn't enough". The first
backlog edits the proto, but the record declares no change of the contract.
The backlog check stops it. The story also names a decision `D1` that nobody has written yet:

```text
$ specmaker check search-paging backlog
== backlog: FAIL (2 error(s), 0 warning(s))
  ERROR   backlog.md:5 S1: **Design** names 'D1', which neither the record nor the master has; write D2, <change>/D1, EXP-01, EXP-01.2, a page and its group (billing/export Data), a block (billing/export#export file), a contract (billing/api), or Build
  ERROR   backlog.md: S1 changes contract 'search-proto/search', which the record does not declare: `amend` the design with '- search-proto/search: compatible' or 'breaking (D<n>)' under Contracts in section 7
```

The agent declares it breaking under Contracts in section 7, but the
decision is still missing:

```text
$ specmaker check search-paging design
== design: FAIL (1 error(s), 0 warning(s))
  ERROR   record: breaking contract 'search-proto/search' needs its decision: 'breaking (D<n>)'
```

With `- search-proto/search: breaking (D1)` and the decision D1 in section 6
(option 1: page the response; option 2: keep the old RPC next to a new one), the
design passes. Then the backlog check names
the part that would break:

```text
$ specmaker check search-paging backlog
== backlog: FAIL (1 error(s), 0 warning(s))
  ERROR   backlog.md: 'search-service' uses 'search-proto/search', which this change breaks, but no task changes 'search-service': add a story that updates it in this change
```

A second task updates `apps/search/search.py`, and the plan is complete. The
proto and its only caller change together, in one change, behind one decision:

```text
$ specmaker impact search-paging
...
- Touched: search-proto, search-service
...
- Contracts changed:
  - search-proto/search (breaking, D1): used by search-service
```

On the full track Alex decides twice. The first decision covers the design, the
plan and the appetite together:

```text
$ specmaker ask search-paging design
== ask design: PASS (0 error(s), 0 warning(s))
To decide: the design and plan of search-paging
...
  changes in search-service/notes/search.md: modified search api
...
  must keep working: SRCH-01.1
...
  sprint 1: S1 (M, 2 file(s), 1 contract(s)) Page search results
  roadmap: search-paging [m2-search] Answers of a bounded size; Must, needs search-service, risk High, 1 sprint(s)
...
  roadmap in total: 7 sprint(s), before: 6
  appetite: at most 1 sprint(s)
  design of search-proto: revision 2; it isn't complete until this change is archived
  design of search-service: revision 2; it isn't complete until this change is archived
  rework: search-proto (proto), 'Search answers in pages' applies to it; its contract `search` changes: in this change
  rework: search-service (apps/search), 'Search answers in pages' applies to it; section 8 changes its design; depends on search-proto: in this change
...
```

The last four lines say what this decision does to finished parts: both get a new revision of their design, and both are changed in
this change. Until it is archived, nothing else that needs them can be built.

The second one comes after the sprint, with the code and the evidence:

```text
$ specmaker gates search-paging 1
note: components in scope: search-proto, search-service
note: project.md gates marked (always) run too: security
note: section 2 names what must keep working, so every gate with results runs: unit tests, notes-core/test
--> security: trivy fs --exit-code 1 .
    PASS
--> search-proto/lint: buf lint (in proto)
    PASS
--> search-proto/breaking: buf breaking --against '../.git#branch=main,subdir=proto' (in proto)
    PASS
--> search-service/test: python3 -m pytest -q --junitxml=build/tests.xml tests (in apps/search)
    PASS
--> unit tests: PYTHONPATH=src python3 -m pytest -q --junitxml=build/tests.xml tests
    PASS
--> notes-core/test: python3 -m pytest -q --junitxml=build/tests.xml tests (in libs/notes-core)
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
```

- `Supports` brings the tool into `impact`, and its gates into the sprint,
  whenever `search-service` changes. It has a gate of its own in `project.md` too.
- `Uses` makes it a user of the HTTP contract, so a breaking change to
  `openapi.yaml` would need a task that updates the tool.

```text
$ specmaker archive reindex-tool
added    reindex/index.md: Component: reindex
archived to specmaker/archive/2026-11-30-reindex-tool
milestone 'm2-search' complete

$ specmaker roadmap
m1-shared-core  done  1/1 archived  - note storage is a library that the API and later parts share.
  extract-notes-core                       archived (2026-12-28-extract-notes-core)  Must, 1 sprint(s)
m2-search  done  4/4 archived  - users find their notes by text.
  search-contracts                         archived (2026-12-28-search-contracts)  Must, 1 sprint(s)
  search-service                           archived (2026-12-28-search-service)  Must, 1 sprint(s), needs extract-notes-core, search-contracts
  search-paging                            archived (2026-12-28-search-paging)  Must, 1 sprint(s), needs search-service
  reindex-tool                             archived (2026-12-28-reindex-tool)  Should, 1 sprint(s), needs search-service
m3-admin  CURRENT  0/1 archived  - operators manage accounts from a command line tool.
  admin-cli                                planned  Could, 2 sprint(s), needs extract-notes-core
```

## Where Acme Notes ends up

```mermaid
flowchart BT
  API[notes-api<br/>application] --> CORE[notes-core<br/>library]
  SEARCH[search-service<br/>application] --> CORE
  SEARCH --> PROTO[search-proto<br/>contract library]
  RE[reindex<br/>tool] -. "supports, uses contract http" .-> SEARCH
```

```text
$ specmaker design --map
notes-api  (application, src/notes)
  capabilities: identity/session
  depends on: notes-core
notes-core  (library, libs/notes-core)
  capabilities: notes/storage
  contract api: libs/notes-core/notes_core/__init__.py (used by notes-api, search-service)
reindex  (tool, tools/reindex)
  supports: search-service
  uses: search-service/http
search-proto  (library, proto)
  contract search: proto/acme/search/v1/search.proto (used by search-service)
search-service  (application, apps/search)
  capabilities: notes/search
  depends on: notes-core, search-proto
  contract http: apps/search/openapi.yaml (used by reindex)
shared: README.md, AGENTS.md, .gitignore, tests

$ specmaker doctor
...
PASS  design        docs/design/ is in order
PASS  system        5 component(s)
PASS  roadmap       roadmap.md: current milestone m3-admin
...
```

The table at the end of `docs/design/index.md` lists the parts in the order they are built. What others need comes first:

```markdown
| Component | Needs | Signed | Built |
|---|---|---|---|
| [notes-core](notes-core/index.md) | none | r1 | r1 |
| [search-proto](search-proto/index.md) | none | r2 | r2 |
| [notes-api](notes-api/index.md) | notes-core | r4 | r4 |
| [search-service](search-service/index.md) | notes-core, search-proto | r2 | r2 |
| [reindex](reindex/index.md) | search-service | r1 | r1 |
```

The same table is on the start page of the [website](../reference/setup.md#the-website), and its menu follows this order too.

Nobody ever edited a page of the design by hand. Every component arrived
through a change, was reviewed and approved with that change's design, and was
written by that signature. So the components, their behaviour and the code moved together. The
roadmap changed twice, each time by signature: the plan in Step 1, and the added row in
Step 9. Its progress came from the changes themselves.

## What to take away

- **Plan with a signed roadmap.** `roadmap` shows the order and the progress. `Needs` is a
  hard order: a part is built only when what it needs is archived on main.
- **Start from what exists.** One docs-only change gives the program its own folder; after that, components
  change with the code.
- **One folder for each part is the usual case, not a must.** The same library in two languages, or two parts that are built together:
  see [several places](../reference/system-map.md#when-a-component-isnt-simply-one-folder).
- **Gates follow the change.** A sprint runs the gates of the components its
  files touch, their dependents, the users of changed contracts and the tools
  that support them, each in its own folder. The `project.md` gates cover
  anything else.
- **Contracts make breaking changes explicit.** Declare them in section 7; a breaking
  one needs a decision and a task for every user, and specmaker finds the users.
- **Shared definitions are a contract library.** A folder of `.proto` files (or any
  schema) owns no capability; whatever depends on it is a user.

The rules behind each step are in the
guides `specmaker guide system-map` and `specmaker guide roadmap`, and
in the reference: [components](../reference/system-map.md) and [the roadmap](../reference/roadmap.md).

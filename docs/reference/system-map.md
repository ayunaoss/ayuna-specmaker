# Components

A **component** is one part of your system: an application, a library, a tool or a script. Each has its own folder in
`docs/design/`, and everything about it is there: what it is, where its code lies, what it needs, and how it behaves.
Together these folders are the **system map**.

**Is your project one program?** Then you have one component, and this is all you need to know: your agent
describes it in the first change. The rest of this page is for repositories with several parts. The full rules: `specmaker guide system-map`.

```text
docs/design/
  index.md            the overall design, with a table of all components
  lib-a/
    index.md          what lib-a is
    parsing.md        a capability: something that lib-a does
  app-b/
    index.md
    import.md
    contracts/        signed interface files, if any
```

```mermaid
flowchart BT
  B[app-b<br/>application] -- depends on --> A[lib-a<br/>library]
  D[script-d<br/>script] -. supports .-> B
  D -- "uses contract http" --> B
  T[tool-c<br/>tool] -. supports .-> B
```

| Kind | What it is | Path |
|---|---|---|
| `library` | Reusable code that others import or link | folder |
| `application` | A runnable or deployable product | folder |
| `tool` | A folder of supporting code: setup, configuration, deployment, operation | folder |
| `script` | One file that does one supporting job (`.sh`, `.py`, `.mjs`, `.mts`) | file |

A **capability** is something the component does, on a page of its own in its folder. Applications have at least one,
and so do libraries, except a contract library (shared definitions, below). **Depends on** names what
must be there first, of any kind: a library, or the deployment setup that an application runs on. Tools and scripts list the
components they set up or deploy under **Supports**.

**`Depends on` is always there.** A component that needs nothing says `Depends on: none`. The order of all work follows from this line, so
`check` refuses a component without it.

Two components can't need each other, not even by way of a third: none of them could be built first. specmaker counts
`Depends on` and `Uses` for that, and refuses the circle. The usual way out is a small library with what they share.

**The first change describes its component too.** You don't write this yourself: the agent puts it into section 8 of the change's
record, you approve it, and your signature writes the page. For an application it looks like this:

```markdown
## Page: app-b/index.md

## Component

### Component: app-b
Change: added

- Kind: application
- Path: apps/app-b
- Depends on: lib-a
- Contracts:
  - http: `apps/app-b/openapi.yaml`

## Page: app-b/import.md

## Overview

### Purpose
Change: added

Lets a signed-in person bring in a file and see what it contains.
```

A tool or a script names what it supports instead:

```markdown
## Page: script-d/index.md

## Component

### Component: script-d
Change: added

- Kind: script
- Path: scripts/seed.sh
- Depends on: none
- Supports: app-b
- Uses: app-b/http
```

**Is a component built in several places, or are several built in one?** Then say so on an extra page:
[When a component isn't simply one folder](#when-a-component-isnt-simply-one-folder).

**Files that belong to no component,** such as the README or the CI configuration, are *shared paths*. They are about the
repository and not the design, so they stand in `specmaker/project.md`, and you edit them there directly, in a pull request
of its own (`audit` refuses such an edit beside other work):

```markdown
## Shared Paths

- `README.md`
- `.github/`
```

To see who owns a file, and whether everything fits together:

```bash
specmaker design --lint
specmaker design --owner libs/lib-a/client.go docs/guide.md
```

```text
== master design: PASS (0 error(s), 0 warning(s))
== system map: PASS (0 error(s), 0 warning(s))
libs/lib-a/client.go: lib-a
docs/guide.md: UNOWNED
```

Your approval locks it with the design. `check <id> system` shows the map as
it will be; `impact <id>` adds a Components section (touched components,
those that depend on them, and the tools and scripts supporting them). Every
task file in the backlog and every file a sprint changes must lie in a
component or a shared path, so a new folder needs its component first. Retro
checks the paths exist, and `archive` writes all pages
together, all or nothing. It also brings the table in `docs/design/index.md` and the website up to date. Both list the components in
the order they are built: what others need comes first.

**Gates per component.** A component can have its own gates, the commands that must pass. They stand in `project.md` after
those of the project, under the name of the component:

```markdown
## Quality Gates

- test: `make test` -> `build/tests.xml`

### lib-a

- test: `gotestsum --junitfile build/tests.xml ./...` -> `build/tests.xml`
```

`gates <id> N` runs the gates of the components the
sprint's changed files touch, of the users of any contract they change, of
the components that depend on them, and of the tools and scripts that support
them. A folder component's gates run inside its folder, so `./...`
tests only that component, and its results file is looked for there; a script's gates run from the project root. The
`project.md` gates run as well when a shared path or a file outside every
component changed, when no component changed, or when a component in scope has no
gates of its own. If section 2 of the record names what must keep working, every
gate with a results file runs too, and the gate `security` always does. A
whole-repo check that must run in every sprint (a dependency guard, a licence
scan) is a `project.md` gate marked `(always)`: ``- guard (always): `<command>` ``. When the
scope is unknown (no git base, or a component change that does not fit the map), every
gate runs. A component whose folder a later sprint creates is skipped until
then:

```text
note: components in scope: app-b, lib-a, script-d
note: project.md gates run too: no gates of their own: app-b, script-d
--> test: make test
--> lib-a/test: gotestsum --junitfile build/tests.xml ./... (in libs/lib-a)
```

The signature needs a passing run of exactly these gates.

**Contracts.** `Contracts` lists the files a component exposes to others
(an OpenAPI file, a `.proto`, a header, an exports file); specmaker knows only
their paths. Its users are the components that list it under `Uses`, plus a
library's code dependents. A change that alters a contract declares it in
section 7 of its record:

```markdown
### Contracts

- app-b/http: breaking (D3)
```

A breaking contract needs that decision in section 6, and the backlog must update
every user (here `script-d`) in the same change. A backlog task or a sprint
that edits `apps/app-b/openapi.yaml` without that line fails its check (`amend`
the design); a contract the change adds needs no declaration.
`impact <id>` lists each changed contract with its users, and the users' gates
run with the sprint's. Whether a "compatible" change really is compatible is
for review to judge, or for a format-aware tool you add as a gate.

Shared definitions with no behaviour of their own, such as a folder of
`.proto` files and the code generated from them, form a **contract library**:
a library without capabilities that lists each definition under
`Contracts`. Components that import the generated code list it under
`Depends on`, which makes them users of every contract in it:

```markdown
### Component: proto
- Kind: library
- Path: proto
- Depends on: none
- Contracts:
  - greeting: `proto/acme/v1/greeting.proto`
```

Its gate in `project.md`, under `### proto`, is ``- breaking: `buf breaking --against '../.git#branch=main,subdir=proto'` ``.
It runs inside `proto/`, so the git input points one level up and
names the module folder; use your default branch's name.

**Signed interface files.** A change can also draft such a file itself. Your signature covers it, and puts it into
`docs/design/<component>/contracts/`, where the website shows it beside the component. Replacing it later counts as altering the contract.

A breaking edit to `greeting.proto` then needs a decision and a backlog task for
each importer, and the importers' gates run with the sprint's.

## Rework: when a design changes and the code is there already

Say `lib-a` is finished, and a new idea changes how it works. Its code is out of date the moment you sign the new design. So
may be the code of everything that relies on `lib-a`. Doing that work again is called **rework**, and specmaker
makes you see all of it **before** you sign.

The agent writes a table into section 2 of the record, with one row for each place that could now be wrong:

| Component | Implementation | Because | Outcome | What, or why not |
|---|---|---|---|---|
| lib-a | libs/lib-a | section 8 changes its design | rework | stories S1 and S2 |
| app-b | apps/app-b | depends on lib-a | not affected | it never reads that field, code:apps/app-b/read.py:40 |

- **Implementation** says where the component is built: its `Path`, or the name of an [implementation](#when-a-component-isnt-simply-one-folder). `change add-sso` there means a change that is still in progress.
- **Outcome** is `rework` or `not affected`. The second one needs a place in the code that shows it, and a reviewer opens that place.
- You confirm the table in chat, and `sign` shows it again in full.
- `check` refuses a design whose table lacks a row, and prints the missing rows.
- **What nobody has built yet needs no row.** It is simply built to the new design later, and `sign` tells you so:

    ```text
      not built yet: lib-b (libs), depends on lib-a: it is built to this design
    ```

Rework doesn't have to be done in the same change. What the plan leaves out **stays open**: the component counts as not
complete until a later change does it.

**Keep the table short.** What you write in the overall design, `docs/design/index.md`, under Cross-cutting, Technology and deployment or Key decisions
applies to every component. If it concerns only some, the block ends with a line that says so: `Applies to: lib-a, app-b`. A block under Structure is
a description and concerns none, unless it has such a line; `check` reminds the agent of it.

## When a component can be built

A component is built only when everything it needs is **complete**: built to its latest signed design, rework included. specmaker
follows the whole chain. If `app-b` needs `lib-b`, and `lib-b` needs `lib-a`, then `app-b` waits for open rework in `lib-a`.

Each signed change of a component's design gives it the next **revision** number. To see where all of them stand, run
`specmaker design --map` in your terminal, or ask the agent:

```text
$ specmaker design --map
notes-api  (application, src/notes)
  signed r3, built r3, complete
  capabilities: identity/session
shared: README.md, AGENTS.md, .gitignore, tests
```

Designing ahead is fine: you can sign the design of `app-b` while `lib-a` is still being built. Only building waits. `sprint-start`
refuses then and names the reason, and so does the signature of a sprint if something changes while you build. It looks at the files that really
changed, not only at those that the plan names.
The agent tells you what it waits for, and `specmaker next <id>` prints it too.

The website and `docs/design/index.md` show the same: one row for each component, with its **signed** and its **built** revision. A component's
own page says it under the title, and every part that isn't built yet ends with a link to the decision behind it:

```markdown
# lib-a

Signed: r3. Built: r2. Rework: open, from [add-sso](../decisions/add-sso.md).
```

## When a component isn't simply one folder

Usually each component has one folder of code, its `Path`, and you can skip this part. Sometimes that isn't how the code lies:

- The library `lib-c` exists twice, in Python and in JavaScript, and both must do the same.
- `lib-a` and `lib-b` are built together in one folder, `libs`, that can't be split.
- A deployment setup has a common part and a part for one application.

Each place where components are built is called an **implementation**. Tell your agent where the code lies ("lib-c is also built in
JavaScript, in `js`"). It writes the page `docs/design/implementations.md` into the change, and your signature puts it there, like
every page of the design:

```markdown
## Implementations

### Implementation: libs

- Project: here
- Folders: `libs`
- Covers: lib-a, lib-b

### Implementation: py

- Project: here
- Folders: `py`
- Covers: lib-c

### Implementation: js

- Project: here
- Folders: `js`
- Covers: lib-c

### Implementation: setup-core

- Project: here
- Folders: `setup`
- Covers: deployment-setup: DS-01, DS-02

### Implementation: setup-app-b

- Project: here
- Folders: `deploy`
- Covers: deployment-setup: DS-03
```

```mermaid
flowchart LR
  A[lib-a] --> L[(libs)]
  B[lib-b] --> L
  C[lib-c] --> P[(py)]
  C --> J[(js)]
  D[deployment-setup] -- "DS-01, DS-02" --> S[(setup)]
  D -- "DS-03" --> Y[(deploy)]
```

- **Project** is `here` for this project, or the name of another one: the code can lie in [other repositories](repositories.md).
- **Folders** lists one folder or several. Each belongs to one implementation only.
- **Covers** names whole components, or a component and some of its requirements. Each requirement must be built somewhere. If
  two implementations cover the same one, both have to do it.
- A component on this page has no `Path` line in its own page, so that only one place says where it is built.
- specmaker adds a table of it all at the end of the page, and the website shows it under **Implementations**.

**A component is complete when every place is finished.** Say you change `lib-c` and build only the Python part. Your table of rework has one row for
`py` and one for `js`, `archive` tells you what is left, and the page of `lib-c` says so under its title:

```text
Signed: r2. Built: r2. Rework: open, from [one](../decisions/one.md). Not finished in: js.
```

`app-b` uses `lib-c`, so it can't be built yet:

```text
== what this sprint needs: FAIL (1 error(s), 0 warning(s))
  ERROR   not ready: 'app-b' needs 'lib-c', and rework from 'one' is open in js: a change that builds it comes first
```

**Two components in one folder stay apart.** Rework in `lib-a` doesn't hold up what needs only `lib-b`. The stories of the plan say
which of the two they are about.

**Gates** belong to the implementation then. In `project.md` they stand under `### py` and `### js`, not under `### lib-c`. They run in that folder, or in the
project's root if the implementation has several folders.

To see who builds what, run this in your terminal (the output is shortened to two components and two places):

```bash
specmaker design --map
specmaker design --owner libs/x.py js/c.js
```

```text
lib-b  (library, built in libs)
  signed r1, built r1, complete
  capabilities: work
  depends on: lib-a
lib-c  (library, built in py, js)
  signed r2, built r2, not complete: rework from 'one' is open in js: a change that builds it comes first
  capabilities: work
implementation libs: libs (covers lib-a, lib-b)
implementation js: js (covers lib-c)
```

```text
libs/x.py: lib-a, lib-b (libs)
js/c.js: lib-c (js)
```

## Design first, build later

Usually one change designs a part and builds it. Sometimes you want the whole design first: several components that
have to fit together, or other people who build them. Then the agent uses two kinds of change:

```mermaid
flowchart LR
  D1[design change:<br/>lib-a] --> S1{{You sign}} --> W[(docs/design/<br/>signed, not built yet)]
  D2[design change:<br/>app-b] --> S2{{You sign}} --> W
  W --> B1[build change:<br/>lib-a] --> S3{{You sign}} --> B2[build change:<br/>app-b] --> S4{{You sign}}
```

| | `design` | `build` |
|---|---|---|
| You say | "Design the import first, we build it later" | "Build what we designed for lib-a" |
| The agent runs | `specmaker new import-design --kind design` | `specmaker new build-lib-a --kind build` |
| It writes | The record: why, decisions, the exact text of the design | `build.md`: which signed designs it builds, how it is tested, which files it touches |
| You sign | Once: the design | Full: the plan and each sprint. Lite: once, at the end |

- **A `build` change decides nothing.** If something is missing in the design, the agent stops and tells you. A `design` change adds it, you
  sign that, and the building goes on.
- **The table in `build.md` is filled in.** It names every component that waits, and where it is built. You can leave some rows to another change.
- **With a [roadmap](roadmap.md),** building starts when every feature of the milestone has a signed design. So no later design changes what
  was just built.
- **A component that waits** can't be changed by an ordinary `code` change. Its `build` change comes first.

[A growing system](../use-cases/growing-system.md) grows Acme Notes from one
service into a library, a contract library, two applications and a tool, with
every step's real output.

# The system map

A repository often starts as one library and grows into many libraries,
tools and applications that together make one system. The optional
**system map**, the page `docs/design/components.md`, names those parts (**components**), so
every change shows which parts it touches and no code lands outside a known
part. Without the file, the whole project is one component and nothing on this
page applies. The full rules: `specmaker guide system-map`.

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

Applications own at least one capability, and so do libraries, except a
contract library (shared definitions, below). Only libraries can
be under **Depends on** (code dependencies). Tools and scripts list the
components they set up or deploy under **Supports**.

**Start a map** in an existing repository with a docs-only change ([existing code](existing-code.md)) that
describes what exists. If it adds no requirement, set `specmaker set <id> skip_specs true`. Section 8 of its record holds the page:

```markdown
## Page: components.md

## Shared paths

### Shared paths
Change: added

- `README.md`
- `.github/`

## Components

### Component: lib-a
Change: added

- Kind: library
- Path: libs/lib-a
- Capabilities: area-x/core
- Depends on: none
- Gates:
  - test: `gotestsum --junitfile build/tests.xml ./...` -> `build/tests.xml`

### Component: app-b
Change: added

- Kind: application
- Path: apps/app-b
- Capabilities: area-x/api
- Depends on: lib-a
- Contracts:
  - http: `apps/app-b/openapi.yaml`

### Component: script-d
Change: added

- Kind: script
- Path: scripts/seed.sh
- Supports: app-b
- Uses: app-b/http
```

After `archive`:

```bash
specmaker design --lint
specmaker design --owner libs/lib-a/client.go docs/guide.md
```

```text
== system map: PASS (0 error(s), 0 warning(s))
libs/lib-a/client.go: lib-a
docs/guide.md: UNOWNED
```

**Add a part through a change.** In propose, the agent adds it to section 8 of the
record, next to the other pages:

```markdown
## Page: components.md

## Components

### Component: tool-c
Change: added

- Kind: tool
- Path: tools/tool-c
- Supports: app-b
```

Your approval locks it with the design. `check <id> system` shows the map as
it will be; `impact <id>` adds a Components section (touched components,
those that depend on them, and the tools and scripts supporting them). Every
task file in the backlog and every file a sprint changes must lie in a
component or a shared path, so a new folder needs its component first. Retro
checks the paths exist, and `archive` writes the page
together with the others, all or nothing.

**Gates per component.** `gates <id> N` runs the gates of the components the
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
a library with `Capabilities: none` that lists each definition under
`Contracts`. Components that import the generated code list it under
`Depends on`, which makes them users of every contract in it:

```markdown
### Component: proto
- Kind: library
- Path: proto
- Capabilities: none
- Contracts:
  - greeting: `proto/acme/v1/greeting.proto`
- Gates:
  - breaking: `buf breaking --against '../.git#branch=main,subdir=proto'`
```

The gate runs inside `proto/`, so the git input points one level up and
names the module folder; use your default branch's name.

A breaking edit to `greeting.proto` then needs a decision and a backlog task for
each importer, and the importers' gates run with the sprint's.

[A growing system](../use-cases/growing-system.md) grows Acme Notes from one
service into a library, a contract library, two applications and a tool, with
every step's real output.

A **single repo** works the same way: leave the map out, or list folders
inside it as components when you want those boundaries checked.

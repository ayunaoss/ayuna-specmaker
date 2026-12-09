# System map

Optional. Use it when the repository holds, or will hold, more than one part,
for example a monorepo of libraries, tools and applications. A single repo
(one `go.mod`, `pyproject.toml` or `package.json`) can use it too, to name the
folders inside it. Without `specmaker/system.md`, the whole project is one
component and nothing on this page applies.

## Component kinds

| Kind | What it is | Path | Owns capabilities |
|---|---|---|---|
| `library` | Reusable code that other components import or link; not run on its own | folder | at least one, or none for a contract library |
| `application` | A runnable or deployable product that delivers the system's behaviour to users or other systems | folder | at least one |
| `tool` | A folder of supporting code for setting up, configuring, deploying or operating the system, not part of its product behaviour (a volume initializer, a licence gate) | folder | optional |
| `script` | One file that does one supporting job (`.sh`, `.py`, `.mjs`, `.mts`, ...) | one file | optional |

Two relationships, kept apart on purpose:

- **Depends on**: a code dependency (import, link, build input). Only a
  library can be depended on, so a library depends only on other libraries.
- **Supports**: tools and scripts only. Names the components they set up,
  configure or deploy. A change to a supported component brings its tools and
  scripts into `impact`, so they are kept in step.

## Contracts

A component's **Contracts** are the files it exposes to others: a `.proto`,
an OpenAPI or JSON Schema file, a header, an exports or types file, a CLI
usage doc. specmaker does not read their format; it knows only their paths,
which lie inside the component or under a shared path (such as `schemas/`).

- **Users** of a contract: components that list it under **Uses**
  (`<component>/<contract>`, for use that is not a code dependency: HTTP,
  events, a CLI), and, for a library, every component that depends on it.
- **Declaring a change:** a change that alters a contract declares it in the
  LLD's Interfaces section, `- lib-a/api: compatible` or
  `- app-b/http: breaking (ADR 0003)`. A breaking one needs that ADR in the
  change, and every user needs a backlog task that updates it in the same
  change.
- **Enforced:** a backlog task, or a sprint at sign-off, that changes an
  existing contract the LLD does not declare fails (`amend` the design);
  design checks fail when the system delta moves or removes an undeclared
  contract. A contract the change adds has no users yet and needs no
  declaration. Users of a changed
  contract join the sprint's gate scope.
- Whether a change is really compatible is judged by review, or by a
  format-aware tool you add as a gate (for example `buf breaking`).
- A **contract library** holds shared definitions with no behaviour of its
  own (a folder of `.proto` files and their generated code, a schema
  package). It owns no capability and lists its files under Contracts; every
  component that depends on it is a user, so it needs no `Uses` lines.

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

Gates run in the component's folder, so the git input points one level up
and names the module folder.

## Rules the script checks

- Names are unique and kebab-case. Paths are relative and plain (no patterns).
- A path belongs to exactly one component: no component or shared path lies
  inside another. `Path: .` (the root) only works for a one-component map;
  that component owns everything the shared paths do not.
- Each capability has at most one owner. A capability no component lists is
  system-level, which is allowed. A listed capability must have a living spec,
  or a delta spec in the change.
- Depends on and Supports name known components, with no cycles. Uses names
  a contract that exists; a contract path lies in its component or a shared
  path.
- On disk (`retro`, `archive`, `doctor`, `system --lint`): every path,
  contract paths included, exists; folder kinds are folders and a script is
  one file.
- Every file a sprint changes, and every task file in the backlog, lies in a
  component or a shared path.
- A change answers only for the components its delta names: problems with
  other components are warnings in its checks (fix them in the living map),
  while `doctor` and `system --lint` report them as errors.

## The living map: `specmaker/system.md`

Front matter holds map-wide settings only, in a strict subset of YAML:
`key: value` lines and `  - item` lists. Components are Markdown blocks.

```markdown
---
schema: 1
shared:
  - README.md
  - .github/
---
# System map

## Components

### Component: lib-a
- Kind: library
- Path: libs/lib-a
- Capabilities: area-x/core
- Depends on: none
- Contracts:
  - api: `libs/lib-a/api`
- Gates:
  - test: `<test command for lib-a>`

### Component: app-b
- Kind: application
- Path: apps/app-b
- Capabilities: area-x/api
- Depends on: lib-a
- Contracts:
  - http: `apps/app-b/openapi.yaml`

### Component: script-d
- Kind: script
- Path: scripts/seed-data.sh
- Supports: app-b
- Uses: app-b/http
```

`shared` lists paths that belong to no component (root manifests, CI config,
docs). A folder covers everything inside it. Patterns match one folder level
per segment: `*.md` is Markdown at the root only, `docs/*.md` one level down.

## Gates per component

`gates <id> N` runs the gates of every component the sprint's changed files
touch, of the users of any contract they change, of the components that
depend on them, and of the tools and scripts that support them. A folder
component's gates run in its folder; a script's from the project root. The
`project.md` gates run as well when a shared path or a file in no component
changed, or a component in scope has no gates. A `project.md` gate named
`<name> (always)`, such as ``- guard (always): `<whole-repo check>` ``, runs
in every sprint: use it for checks that span components. When the scope is unknown (no git base, or a delta that
does not merge), every gate runs. A component whose folder does not exist yet
(added in a later sprint) is skipped. Sign-off needs a passing run of exactly
that set, and warns about components in scope that no gate covers.

**Adopting:** write `system.md` by hand to describe what exists, check it
with `system --lint`, and commit it as one reviewed change. After that,
components change only through changes, as below. Settings (front matter)
change only by a direct reviewed edit.

## The system delta: `changes/<id>/system.md`

Written in propose when a change adds, alters or retires a component. It
mirrors delta specs, is locked by accreditation, and is merged by `archive`:

```markdown
## ADDED Components

### Component: tool-c
- Kind: tool
- Path: tools/tool-c
- Supports: app-b

## MODIFIED Components

### Component: app-b
- Kind: application
- Path: apps/app-b
- Capabilities: area-x/api, area-x/admin
- Depends on: lib-a

## REMOVED Components

### Component: legacy-e
- Reason: replaced by tool-c
```

A MODIFIED block replaces the whole component, so copy it from the map first.
A REMOVED component's capabilities must move to another component, or their
requirements must be REMOVED in a delta spec. Its path must be gone by
retro. Front matter is allowed in a delta only when the change creates the
map.

## Commands

- `system`: the living map; `--change <id>`: the map after that change.
- `system --owner <path>...`: which component owns each path.
- `system --lint` (or `--lint --change <id>`): every rule above.
- `check <id> system`, `impact <id>`: per change. `impact` lists touched
  components, everything that depends on them, the tools and scripts that
  support them, and each changed contract with its users.

# System map

Optional. Use it when the repository holds, or will hold, more than one part,
for example a monorepo of libraries, tools and applications. A single repo
(one `go.mod`, `pyproject.toml` or `package.json`) can use it too, to name the
folders inside it. Without `specmaker/system.md`, the whole project is one
component and nothing on this page applies.

## Component kinds

| Kind | What it is | Path | Owns capabilities |
|---|---|---|---|
| `library` | Reusable code that other components import or link; not run on its own | folder | at least one |
| `application` | A runnable or deployable product that delivers the system's behaviour to users or other systems | folder | at least one |
| `tool` | A folder of supporting code for setting up, configuring, deploying or operating the system, not part of its product behaviour (a volume initializer, a licence gate) | folder | optional |
| `script` | One file that does one supporting job (`.sh`, `.py`, `.mjs`, `.mts`, ...) | one file | optional |

Two relationships, kept apart on purpose:

- **Depends on**: a code dependency (import, link, build input). Only a
  library can be depended on, so a library depends only on other libraries.
- **Supports**: tools and scripts only. Names the components they set up,
  configure or deploy. A change to a supported component brings its tools and
  scripts into `impact`, so they are kept in step.

## Rules the script checks

- Names are unique and kebab-case. Paths are relative and plain (no patterns).
- A path belongs to exactly one component: no component or shared path lies
  inside another. `Path: .` (the root) only works for a one-component map;
  that component owns everything the shared paths do not.
- Each capability has at most one owner. A capability no component lists is
  system-level, which is allowed. A listed capability must have a living spec,
  or a delta spec in the change.
- Depends on and Supports name known components, with no cycles.
- On disk (`retro`, `archive`, `doctor`, `system --lint`): every path exists;
  folder kinds are folders and a script is one file.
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
- Gates:
  - test: `<test command for lib-a>`

### Component: app-b
- Kind: application
- Path: apps/app-b
- Capabilities: area-x/api
- Depends on: lib-a

### Component: script-d
- Kind: script
- Path: scripts/seed-data.sh
- Supports: app-b
```

`shared` lists paths that belong to no component (root manifests, CI config,
docs). A folder covers everything inside it. Patterns match one folder level
per segment: `*.md` is Markdown at the root only, `docs/*.md` one level down.

## Gates per component

`gates <id> N` runs the gates of every component the sprint's changed files
or the change's delta touch, of the components that depend on them, and of
the tools and scripts that support them. A folder component's gates run in
its folder; a script's from the project root. The `project.md` gates run as
well when a shared path or a file in no component changed, or a component in
scope has no gates. When the scope is unknown (no git base, or a delta that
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
  components, everything that depends on them, and the tools and scripts that
  support them.

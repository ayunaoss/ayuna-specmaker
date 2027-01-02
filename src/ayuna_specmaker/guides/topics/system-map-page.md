# A component: its page, paths and changes

## The page: `docs/design/<component>/index.md`

```markdown
# app-b

## Component

### Component: app-b

- Kind: application
- Path: apps/app-b
- Depends on: lib-a
- Uses: billing/events
- Contracts:
  - http: `apps/app-b/openapi.yaml`

## Overview

### What it is for

Shows imported files to signed-in people.

## Structure

### Two processes

A web server, and a worker that reads the queue.

## Pages

- [import](import.md)
```

Three groups: `Component` holds that one block. `Overview` and `Structure` hold any number, and can be left out.
The list `Pages` at the end belongs to the script, as does the table of all components in `docs/design/index.md`, in the
order they are built. A tool or script says `- Supports: app-b` instead of `Depends on`.
`- Capabilities:` isn't needed: the pages in the folder say it. `- Path:` goes when `implementations.md` says where it is built.

## Shared paths: `project.md`

Paths that belong to no component: root manifests, CI config and `AGENTS.md`. They are about the repository and not
the design, so they stand in `project.md`, and a person edits them directly, in a pull request of its own.
`audit` refuses an edit beside other work.

```markdown
## Shared Paths

- `README.md`
- `.github/`
```

A folder covers everything inside it. Patterns match one folder level per segment: `*.md` is Markdown at the root only,
`docs/*.md` one level down. `docs/design/`, `docs/index.md`, `zensical.toml` and the workspace need no entry.

## Changing a component

Only through a change: section 8 of its record lists the blocks (`guide page-format`), and the signature on it updates the pages.

```markdown
## Page: tool-c/index.md

## Component

### Component: tool-c
Change: added

- Kind: tool
- Path: tools/tool-c
- Supports: app-b

## Page: app-b/index.md

## Component

### Component: app-b
Change: modified

- Kind: application
- Path: apps/app-b
- Depends on: lib-a, lib-b

## Page: legacy-e/index.md

## Component

### Component: legacy-e
Change: removed

Reason: replaced by tool-c

Migration: none
```

A modified block replaces the whole component, so copy it from the page first. When a component is removed, the same
section 8 removes the blocks of its other pages, or moves them to another component. Its path must be gone by retro.

**The first change of a project** adds the component too: a page `<component>/<capability>.md` needs its `<component>/index.md`.

**Adopting:** describe what exists in a docs-only change with one block per component. An application or library
needs at least one capability page, so take the first capability of each along. A change that adds or changes no
requirement needs `set <id> skip_specs true`.

## Commands

- `design --map`: the map as signed, with the signed and the built revision of each component and whether it is complete; `--change <id>`: the map after that change.
- `design --owner <path>...`: which component owns each path, and the implementation if it has one.
- `design --lint` (or `--lint --change <id>`): every rule of `guide system-map`.
- `check <id> system`, `impact <id>`: per change. `impact` lists touched
  components, everything that depends on them, the tools and scripts that
  support them, and each changed contract with its users.

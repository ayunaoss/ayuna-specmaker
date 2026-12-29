# The system map: page format and changes

## The page: `docs/design/components.md`

One block of shared paths, and one per component:

```markdown
# Components

## Shared paths

### Shared paths

- `README.md`
- `.github/`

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

Shared paths belong to no component: root manifests, CI config, docs and
`AGENTS.md`. A folder covers everything inside it. Patterns match one folder
level per segment: `*.md` is Markdown at the root only, `docs/*.md` one level
down.

## Changing the map

Like the rest of the master, the page changes only through a change: section 8
of its record lists the blocks (`guide page-format`), and `archive` updates the
page.

```markdown
## Page: components.md

## Components

### Component: tool-c
Change: added

- Kind: tool
- Path: tools/tool-c
- Supports: app-b

### Component: app-b
Change: modified

- Kind: application
- Path: apps/app-b
- Capabilities: area-x/api, area-x/admin
- Depends on: lib-a

### Component: legacy-e
Change: removed

Reason: replaced by tool-c

Migration: none
```

A modified block replaces the whole component, so copy it from the page first.
A removed component's capabilities must move to another component, or their
requirements must be removed in the same section 8. Its path must be gone by
retro.

**Adopting:** describe what exists in a docs-only change that adds the shared
paths and one block per component. If it adds no requirement, run
`set <id> skip_specs true`.

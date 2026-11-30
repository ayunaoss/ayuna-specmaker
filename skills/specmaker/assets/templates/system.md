---
schema: 1
shared:
  - README.md
  - AGENTS.md
---
# System map

<!-- Optional (references/system-map.md). One block per library, application, tool or script.
     Kinds: library | application | tool | script. Only libraries can be under "Depends on";
     "Supports" is for tools and scripts. "Contracts" lists the files a component exposes to
     others (any format: .proto, OpenAPI, a header, an exports file); "Uses: <component>/<contract>"
     records use that is not a code dependency (HTTP, events, a CLI). Check with `specmaker.py system --lint`.
     shared: files that belong to no component (AGENTS.md is written by `init`). Add CLAUDE.md if
     you have one, your root manifests (go.work, package.json,
     pyproject.toml, nx.json ...), CI config (.github/) and docs folders. A pattern matches one
     folder level per segment: *.md is Markdown at the root only.
     A single repo may use one component with "Path: ." instead; it owns what shared does not. -->

## Components

### Component: <name>
- Kind: library
- Path: <folder, or the file for a script>
- Capabilities: <area/feature from specmaker/specs>
- Depends on: none
- Contracts:
  - api: `<file or folder inside the component, or under a shared path>`
- Gates:
  - test: `<test command for this component>`

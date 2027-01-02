# System map

Every part of the system is a **component** with a folder in `docs/design/`. Its page
`<component>/index.md` says what it is, where its code lies and what it needs; the other pages
there are its capabilities. Together those pages are the system map. A project that is one
program has one component with `Path: .`; then the rules between components never apply. Not one
folder each? `guide implementations`.

## Component kinds

| Kind | What it is | Path | Owns capabilities |
|---|---|---|---|
| `library` | Reusable code that other components import or link; not run on its own | folder | at least one, or none for a contract library |
| `application` | A runnable or deployable product that delivers the system's behaviour to users or other systems | folder | at least one |
| `tool` | A folder of supporting code for setting up, configuring, deploying or operating the system, not part of its product behaviour | folder | optional |
| `script` | One file that does one supporting job (`.sh`, `.py`, `.mjs`, `.mts`, ...) | one file | optional |

Two relationships:

- **Depends on**: what must be there before it, of any kind: code (import, link, build input), a deployment setup.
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
  events, a CLI), and every component that depends on its owner.
- **Declaring a change:** a change that alters a contract declares it in
  section 7 of its record under `### Contracts`: `- lib-a/api: compatible` or
  `- app-b/http: breaking (D3)`. A breaking one needs that decision in
  section 6, and every user needs a backlog task that updates it in the same
  change.
- **Signed interface files:** a change can draft the file itself as
  `changes/<id>/contracts/<component>/<contract>.<ending>`, or a folder of that name.
  The signature puts it into `docs/design/<component>/contracts/`. Replacing one alters the contract.
- **Enforced:** a backlog task, or a sprint when it is asked for approval, that changes an
  existing contract the record does not declare fails (`amend` the design);
  design checks fail when section 8 moves or removes an undeclared contract. A contract the change adds has no users yet and needs no
  declaration. Users of a changed
  contract join the sprint's gate scope.
- Whether a change is really compatible is judged by review, or by a gate (for example `buf breaking`).
- A **contract library** holds shared definitions with no behaviour of its
  own (a schema package). It owns no capability and lists its files under Contracts; every
  component that depends on it is a user, so it needs no `Uses` lines.

```markdown
### Component: proto
- Kind: library
- Path: proto
- Contracts:
  - greeting: `proto/acme/v1/greeting.proto`
```

## Rules the script checks

- Names are kebab-case and equal the folder. `areas`, `decisions`, `implementations`, `index` and
  `roadmap` are taken. Paths are relative and plain (no patterns).
- A path belongs to exactly one component: no component or shared path lies
  inside another. `Path: .` (the root) only works for a one-component map;
  that component owns everything the shared paths do not.
- A capability belongs to the component whose folder holds its page. Two components can have a page of
  the same name. A folder with such a page needs its `index.md`.
- Depends on and Supports name known components. No cycles, also not through Uses. Uses names
  a contract that exists; a contract path lies in its component or a shared
  path.
- On disk (`retro`, `archive`, `doctor`, `design --lint`): every path of what is built exists, also of
  contracts; folder kinds are folders and a script is one file.
- Every file a sprint changes, and every task file in the backlog, lies in a
  component or a shared path.
- A change answers only for the components its section 8 names: problems with
  other components are warnings in its checks, while `doctor` and `design --lint` report them as errors.

## Gates per component

They stand in `project.md` under `## Quality Gates`, after the project's own, as `### <component>`
with lines like ``- test: `<command>` -> `results.xml` ``. A person edits them and
`## Shared Paths` directly, in a pull request of its own: `audit` refuses such an edit beside other work.
For the contract library above, ``- breaking: `buf breaking --against '../.git#branch=main,subdir=proto'` ``: gates run
in the component's folder, so the git input points one level up and names the module folder.

`gates <id> N` runs the gates of every component the sprint's changed files
touch, of the users of any contract they change, of the components that
depend on them, and of the tools and scripts that support them. A folder
component's gates run in its folder; a script's from the project root. The
`project.md` gates run as well when a shared path or a file in no component
changed, or a component in scope has no gates. A `project.md` gate named
`<name> (always)`, such as ``- guard (always): `<whole-repo check>` ``, runs
in every sprint: use it for checks that span components. When the scope is unknown (no git base, or a section 8
that does not fit the page), every gate runs. A component whose folder does not exist yet is skipped. Sign-off needs a passing run of exactly
that set, and warns about components in scope that no gate covers.

The commands are in `guide system-map-page`.

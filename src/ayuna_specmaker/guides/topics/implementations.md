# Where components are built

A component with a `Path` is built there and nowhere else. Most projects need nothing more. Use
`docs/design/implementations.md` only when that isn't so:

- one component is built in several places (a client library in Python and in JavaScript)
- one place builds several components, and can't be split
- a place builds only some requirements of a component (a shared setup, and the part for one application)

Each such place is an **implementation**. Recommend it only when one of these is true, and tell the user why.

## The page

It changes like every page of the master: through section 8, with the signature on the design.

```markdown
## Page: implementations.md

## Implementations

### Implementation: libs
Change: added

- Project: here
- Folders: `libs`
- Covers: lib-a, lib-b

### Implementation: setup-core
Change: added

- Project: here
- Folders: `setup`, `deploy/common`
- Covers: deployment-setup: DEP-01, DEP-02
```

- **Project** is `here`, the project of the design, or the name of another one (`guide repositories`). Without the line it is `here`.
- **Folders**: one or more, or a file, in backticks. A folder belongs to one implementation, and no component's `Path` or
  shared path lies inside it or around it.
- **Covers**: component names. `<component>: <ID>, <ID>` covers only those requirements. Every requirement needs at least
  one implementation. If two cover the same one, both must be finished.
- A covered component has no `Path`: the same section 8 takes that line out of its block. An implementation may have
  a component's name only if it covers that component.
- **Contracts** says where the code has a copy of a signed contract, or something made from it (`guide repositories`).
- The table `Who builds what` at the end of the page belongs to the script.
- A change that touches no requirement needs `set <id> skip_specs true`.
- To remove one: `Change: removed`, with Reason and Migration, in a `code` change that deletes its files.
  Open work there passes to the places that remain. Their rows in the rework table say whether it concerns them.

## What follows from it

- **Rework table** (`guide impact`): one row for each implementation, with its name in the column Implementation.
  A change of a requirement has no row for an implementation that doesn't cover it. Any other block concerns all of them.
- **Complete** means built in every implementation. Until then the page of the component says `Not finished in: js.`, and
  nothing that needs the component can be built.
- **Two components in one implementation** stay apart: rework in one leaves the other complete. Specmaker knows which one a story is about by
  the requirements in **Covers** and **Removes** and by the parts in **Design** (`lib-a Component`). A story that names
  neither component counts for all that the implementation covers, so name them.
- **build.md** (`guide building`) has one row for each component and implementation. Two `build` changes can build one component in
  different implementations at the same time. Each covers only the requirements of its own.
- **Gates** stand in `project.md` under `### <implementation>`, not under the components it covers. They run in its folder,
  or in the project's root when it has several folders.
- A story names a block as `implementations#libs`.
- `design --map` shows where each component is built, and `design --owner <path>` which implementation has a file.

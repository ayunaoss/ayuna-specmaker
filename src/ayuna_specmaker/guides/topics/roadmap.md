# Roadmap: one idea, several features

A milestone is the **epic**, and each feature is one change (`guide sizing`). A roadmap is needed
when an idea takes several changes, or when one change needs another. Without
`docs/design/roadmap.md` nothing on this page applies.

## The file: `docs/design/roadmap.md`

```markdown
# Roadmap

## Milestone: m1-import
- Goal: files can be imported and checked.

| Feature | What it gives | Priority | Needs | Because | Risk | Sprints |
|---|---|---|---|---|---|---|
| spike-parser-limits | Spike: does the parser stream files over 1 GB? | Must | none | | High | 1 |
| file-import | Import a file | Must | spike-parser-limits | Decides how files are read | Low | 2 |
| import-report | Show what was imported | Should | file-import | Reports on its results | Low | 1 |
```

Agree each cell with the user:

- **Priority:** Must, Should or Could. **Risk** (High, Medium, Low): could an unknown change its shape?
- **Needs** names features, and **Because** says exactly what is used from them. Nothing
  may need a later milestone or something of lower priority. It also names each feature that is changing a
  component which this one's components depend on: `check` refuses the design otherwise.
- **Sprints:** a rough number. More than three means: split the feature.
- Every milestone gives something usable, and every goal of the idea has a feature.

`roadmap` works out the order: milestone, then needs, priority, higher risk, position.
Correct a wrong need; don't work around it.

## A change of kind `roadmap`

`new <id> --kind roadmap`, or `set <id> kind roadmap` when an idea turns out to be several
features. Its ID is no feature: a row needs another name. Drafts of sections 6 to 8, the
backlog and `contracts/` are then set aside in the change folder for the features to use. It
stays in ideate until it is signed:

1. The ideate conversation, impact first. Fill sections 1 to 5 of the record: what all
   features share. Section 3 has a row for each feature too.
2. Write the features into `docs/design/roadmap.md`. `roadmap --lint` checks the file.
3. The challenger reviews both (`guide challenge`).
4. `ask <id> design`: the user sees the features, their order and the total number of
   sprints, and signs. A rejection stays in ideate.
5. `archive <id>`. Then `new <feature>` starts each feature. Section 1 of its record says
   again what it relies on; what the user kept against a challenge comes along in its ledger.

## Changing it later

The roadmap changes only by signature:

| Change | Signed with |
|---|---|
| Rows of features that haven't started, a goal, the order of milestones | A `roadmap` change |
| A feature's own row, also a new one | That feature's design. `sign` shows the old and new figures and totals |
| Rows that the answer of a spike changes | The spike |

The rows that a `roadmap` change or a spike signed stay as signed until it is archived, except
the rows of other open changes. Dropping it leaves its rows in force: a `roadmap` change takes
them out. A row that no signature covers can't be started, and a design with more sprints than its row
is refused: raise the row, and `sign` shows it.

- A design is approved only when everything it needs is signed and not dropped, and each spike is archived on
  main. Its sprints start only when all of it is archived on main.
- A feature can be designed and built in two changes (`guide building`).
- A lite change needs a row only if it needs another change, or another needs it.
- A row keeps its feature id: after `new <id> --again`, the newest attempt counts, with
  the kind that it had.

## Progress

`roadmap` (`--json` for tools) shows each feature as planned, active, designed (signed and waiting for its `build` change), archived or dropped. A
milestone is done when all its features are archived; the first open one is current. A
dropped feature holds its milestone open: start it again, or take the row out. It warns
when work runs ahead of an open milestone, and when an active change is in none.

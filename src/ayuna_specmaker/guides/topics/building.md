# Designing and building in separate changes

A change of kind `code` designs something and builds it. Use it only when section 8 changes one
component, or a few that are built together here. Split it when the design covers a whole milestone, when other people build it, or when a part is built in another
repository: the script refuses `code` for the last.

| Kind | Product | Signatures |
|---|---|---|
| `design` | The signed design in `docs/design/`, marked as not built yet | One, on the design |
| `build` | Code for signed designs, here or in another repository (`guide repositories`). It decides nothing | Full: the plan, and each sprint. Lite: one, at the end |

## `new <id> --kind design`

1. Work as for `code`, on the same track: impact, challenge, decisions, section 8, reviewers. Section 7 has
   only Migration and rollout, and Contracts. There is no test strategy, file boundary, backlog or sprint.
2. `phase <id> accredit`, the reviewers, then `ask <id> design`. The signature puts the text into `docs/design/`.
3. `phase <id> retro`, then `archive <id>`. The components it changed are signed and not complete, so
   nothing that needs them can be built before a `build` change is done.

It can't remove a component that is built here, because the code would stay: that takes a `code` change.

## `new <id> --kind build`

It starts in propose, on either track, when a finished `design` change waits to be built.

1. Complete `changes/<id>/build.md`:
   - **Components** is filled in: each row has a component, the implementation (its `Path`, or a name of
     `guide implementations`), the signed revision and the designs that wait.
     Take out the rows that another change builds. Change nothing else in a row; `check <id>` prints the right one.
     A breaking contract and the components that the design marked `rework` belong into the same change.
   - **Build:** test strategy, phases (full) and the file boundary, as `guide propose`, step 4, says.
2. `phase <id> accredit`. The reviewers check whether the plan builds the whole signed design. There is no
   challenger and no impact to confirm: both were done for the design.
3. Backlog, sprints and verifier as always (`guide scrum`, `guide sprint`). Stories cover the requirements of the
   signed designs, and name a decision as `<design-id>/D<n>`.
4. `archive <id>` marks the text as built.

**Something is missing or wrong in the design:** stop that story and tell the user. A `design` change corrects it
and is signed. Then `check <id>` prints the new row for build.md. Never decide it in build.md, the backlog or the code.

**With a roadmap:** sprints start when every feature of the milestone has a signed design, so that components
are built in the order of what they need. `roadmap` shows a feature as `designed` until it is built.

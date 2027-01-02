# Impact: what the change touches

When the change touches something that exists, settle that before you shape anything:

1. Fill only Problem and section 2. `impact <id>` lists what the script knows; read the
   code for the rest, and mark which is which. Name each requirement, contract and
   file the change will touch, and under `### Must keep working` the scenario IDs or
   the exact names of tests. Nothing existing? `none`, with the reason.
2. Add the rework table below, also for the components you mean to change, so that the user confirms once.
3. Show it to the user. On their yes: `impact <id> --confirm "<their words>"`.

`check` refuses the other sections until then. If later work touches more, extend
section 2 and have it confirmed again.

## The rework table

A changed design can make built components wrong. So section 2 has a table, before `### Must keep
working`, with a row for each place where one of them is built:

| Component | Implementation | Because | Outcome | What, or why not |
|---|---|---|---|---|
| lib-a | libs/lib-a | section 8 changes its design | rework | S1 and S2 |
| app-b | apps/app-b | depends on lib-a | not affected | it never reads that field, code:apps/app-b/read.py:40 |

- `impact <id>` prints the rows to copy, and `check` names each one that is missing. A new component needs none, and one that nobody has built yet
  neither: the script adds that to the signature.
- **Implementation** is the `Path` of the component, or a name from `implementations.md`, with a row for each (`guide implementations`).
- **Outcome** is `rework`, or `not affected` with the line that shows it, as `code:<path>:<line>` inside the folder of that row. Read that code; never guess. Code in another project: `guide repositories`.
- If the rework of a component changes what it offers to others, section 8 changes it too, and its dependents get rows.
- `change <id>` under Implementation is work in progress. `rework` there means that it must amend its design.
- Rework that this plan doesn't build stays open, and nothing that needs that component can be built until a later
  change does it. Tell the user. That change gets a row that names it ("open rework from ...").
- A block of `index.md` applies to every component. A line `Applies to: lib-a, app-b` at its end limits it, and
  keeps the table short. A block under `Structure` concerns only the components on such a line.

Section 2 of the record holds it all: requirements, scenarios, components, contracts, files; who
needs a migration or a notice; decisions and open changes concerned. Under `### Must keep
working`, one bullet for each check, with its name in backticks. If something that must keep
working has no test, writing it is the first task of the plan.

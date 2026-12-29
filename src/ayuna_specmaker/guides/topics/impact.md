# Impact: what the change touches

When the change touches something that exists, settle that before you shape anything:

1. Fill only Problem and section 2. `impact <id>` lists what the script knows; read the
   code for the rest, and mark which is which. Name each requirement, contract and
   file the change will touch, and under `### Must keep working` the scenario IDs or
   the exact names of tests. Nothing existing? `none`, with the reason.
2. Show it to the user. On their yes: `impact <id> --confirm "<their words>"`.

`check` refuses the other sections until then. If later work touches more, extend
section 2 and have it confirmed again.

Section 2 of the record holds it: requirements, scenarios, components, contracts, files; who
needs a migration or a notice; decisions and open changes concerned. Under `### Must keep
working`, one bullet for each check, with its name in backticks. If something that must keep
working has no test, writing it is the first task of the plan.

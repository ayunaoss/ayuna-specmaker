# Drift check (master design against code)

Use this when code may have changed outside specmaker (hotfixes, other
changes), before starting a change in an area, or on a schedule.

1. `trace [--capability <path>] --out <file>`, without an ID, lists every scenario of the
   master with no test that names its ID. Missing tests are the cheapest drift
   signal.
2. For each capability in scope, read its page and the code that
   implements it, one capability at a time to keep context small. Report only
   the differences:
   - behaviour, data, interfaces or flows on the page that are missing or
     different in the code
   - fields, codes or limits that differ
   - hardcoded values where the page implies configuration
   - behaviour in the code that no page covers
   - code that departs from a block under Key decisions, Cross-cutting or
     Technology and deployment in `index.md` (a different datastore, library
     or pattern)

   If you cannot find the code for a requirement, ask the user where it
   lives, and suggest naming that file on the page in the next change, so
   later checks are cheaper.
3. Write `specmaker/drift-YYYY-MM-DD.md`: one section per capability, listing
   each divergence with `code:<path>:<line>` evidence, or "No drift found".
4. For each divergence, the user decides:
   - **Code is wrong:** fix it now, or as a lite change.
   - **Page is outdated:** open a change (lite, or docs-only if behaviour is
     already in production and no test or code names a scenario it drops)
     that modifies the block.

Never edit the master directly. It changes only with the signature on a design, so every
change to the source of truth has a review trail.

## Page hygiene (optional, occasional)

When such a page grows too large (dozens of requirements), or has
requirements that overlap, propose a docs-only change that reorganises it:
split it into child capabilities (`billing/invoices`, `billing/refunds`) or
merge duplicates. An ID is never reused or renumbered in place. Moving a
requirement between capabilities is `removed` on one page and `added` with a
**new** ID on the other. Note the old ID in the Migration line. If tests or
code name the old scenario IDs, use a lite change (its sprint updates them),
not docs-only: `check` refuses a docs-only change that retires named IDs.

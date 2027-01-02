# Writing requirements

Requirements describe **observable behaviour**: what users or other systems
can rely on. Quick test: if the implementation could change without anyone
outside noticing, it is no requirement. Data, interfaces and flows have their
own groups.

- A capability is one or more kebab-case segments (`billing`,
  `identity/session`), named after a lasting behaviour, not after this
  change's work. Pick one ID prefix per area and list it in `project.md` under
  "Spec Areas".
- Each requirement states **one** behaviour, using SHALL or MUST. Keep it
  short; examples and edge cases go in scenarios.
- Each has at least one scenario, with a `**WHEN**` (or `**GIVEN**`) step and a
  `**THEN**` step. `**AND**` and `**BUT**` steps are allowed. Scenario IDs
  extend the requirement ID: `[AUTH-01.1]`, `[AUTH-01.2]`.
- Inside a requirement, only `#### Scenario:` headings are allowed. Close every
  code fence.
- Cover failure and edge behaviour (invalid input, limits, concurrency,
  permissions), not only the happy path.
- State non-functional needs (latency, availability, privacy) as requirements
  with measurable scenarios when others rely on them.
- An ID is never used again after its requirement was removed.
- A modified requirement that leaves out a scenario retires it, and a removed
  one retires them all. Tests and code that still name a retired scenario block
  retro and archive (see `trace`).

## Validation

`check <id> record` checks the IDs, SHALL or MUST and the form of the scenarios. One behaviour for each requirement, its
failure cases and the right area are yours to check, and the reviewers'. It also tests the master as it would be
after the change. It warns when another open change touches the same
requirement. `sign` refuses when a block that the change modifies or removes
is no longer the one the design was based on, then verifies the result, and
writes all files or none. `design --lint` checks the master as it is.

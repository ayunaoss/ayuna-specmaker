# Stories: slicing, sizing and planning

## Hierarchy

| Level | Size | Test of a good one |
|---|---|---|
| Epic: a roadmap milestone | Not sized | States an outcome someone cares about, not a component name |
| Feature: a change | Its appetite, one to three sprints | A coherent slice of behaviour you could switch on behind one flag |
| Story | XS to L | INVEST, below |
| Task | Not sized | One clear action on named files; done or not done |

## INVEST (stories)

- **Independent:** can be built and released without waiting for another
  unfinished story, except through `Depends`.
- **Negotiable:** says what and why; the design already settled how.
- **Valuable:** a user or client can observe the result. Enablers are the
  exception, and say which stories they enable.
- **Estimable:** the team can size it. If it can't, an unknown is hiding: settle it first.
- **Small:** L or less.
- **Traceable:** `Design` names each decision, requirement or block it builds. Everything that
  section 8 adds or changes has a story.
- **Testable:** its `Covers` scenarios are its acceptance tests.

## Splitting a story that is too large

Try these in order:

1. **By scenario:** happy path first, then the error and edge scenarios.
2. **By data variation:** one type, format or locale first.
3. **By operation:** create, then read, then update and delete.
4. **By interface:** API first, then the UI on top.
5. **By rule:** the simple business rule first, then the complex ones.
6. **Learn, then build:** when the uncertainty is technical, a probe answers it before
   the review. What needs real work is a spike, a change of its own that comes first.

Never split into horizontal layers ("the database story", "the API story"),
except for enablers. A layer has no observable behaviour, so it cannot cover a
scenario.

## Estimation

- Sizes, their points and the limits: `guide sizing`.
- Size what a person has to do: read the change, check its edge cases and
  integration, and stand behind it. How long the agent takes to write it does
  not matter.
- Anchor on a known small story (XS or S) and compare.

## Sprint planning

- One sprint is one phase of the record, or a slice of one. A sprint must
  end with the system building and its quality gates passing.
- Give each sprint a goal that can be demonstrated: "A user can sign in with
  SSO and see their dashboard", not "Auth work".
- Put risky or uncertain stories early, so problems surface while there is
  time to adjust.
- Capacity is a ceiling, not a target. Plan below it when a story is uncertain.
- Keep sprints short. The more an agent builds between two signatures, the
  harder each one is.

## Priority (MoSCoW)

Every story has one.

- **Must:** the change fails its goals without it.
- **Should:** important, with a workaround available.
- **Could:** nice to have, and dropped first.
- **Won't:** explicitly not this time. Kept in the file so the decision is
  visible.

## Definition of Ready and Definition of Done

Use the ones in `project.md`. The script checks the mechanical parts: coverage,
sizes, limits, files and dependencies. You check the rest.

## Changing the backlog later

The backlog is not locked, because plans change. During the sprint phase:

- Changes asked for by people outside the team go through change requests
  `guide requests`): they are parked during a sprint and
  folded in at the boundary.
- Re-planning by the team itself (splitting, reordering, re-sizing) is
  fine between sprints. Run `check <id> backlog`, then `ask <id> design`:
  a changed plan is signed again. The design isn't reviewed again.
- Never delete a story that has finished tasks. Mark it `Won't` with a reason.
- Removing scenario coverage is not a backlog change. It is a design change,
  so `amend` the design.

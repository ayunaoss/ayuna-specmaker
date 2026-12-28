# Recipes (read when the situation applies)

## Repair paths

| Situation | Path |
|---|---|
| A stakeholder asks for something different mid-change | [change-requests.md](change-requests.md): record, freeze, batch triage, then backlog, amend or a new change |
| The intent or design was wrong, and the change is past accredit | Record it as a request, decide `amend`, then `amend --cr ... --to ideate\|propose` → re-accredit (only changed sections are re-reviewed) |
| The implementation is wrong but the design is right | Stay in the sprint and fix the code; the verifier checks it again |
| A sprint needs a small design decision the record did not make | Record a deviation (sprint skill). If it changes a requirement, a decision or a contract, it is a change request |
| A typo or wording fix in a locked design | `amend --wording-only` (a human gate; refused if any requirement or scenario ID changes) |
| Code was edited by hand outside specmaker | Run the retro skill's drift check; fix the code, or open a change for the design |
| A change will not be built | "Dropping a change", below |
| Two open changes touch the same requirement | `set <id> depends_on <other>`; the dependent change archives second |

## Dropping a change

When the user decides that a change will not be built, use
`archive <id> --dropped "<reason>"` in any phase (`--dry-run` shows what it would
do). The master stays as it is, and the roadmap row is free.

- A draft on which no person decided anything yet is **deleted** with its record:
  ask the user first, and show them what `--dry-run` says about code changed on
  main.
- Otherwise the change keeps its record, marked Dropped, and dropping it is a
  human gate (conventions §4).
- Its code goes first: rewind its sprints (`change-requests.md` §4). The script
  lists files that still differ from what they would be without the change. Put back
  what belongs to this change. Never undo work of a teammate or another change;
  the person accepts such a file:
  `--accept unchanged:<file> "<reason>"`.

To take the feature up again later, run `new <id> --again`: it becomes `<id>-2`,
and the roadmap and `depends_on` follow it.

## Adopt: describe an existing codebase

1. Run `init`, then fill in `project.md` from what the repository shows
   (stack, CI, test command). Ask about anything you cannot verify.
2. Pick one capability at a time, starting with the area about to change.
   Never describe the whole system in one go.
3. Run `new baseline-<capability> --track lite`, then
   `set baseline-<capability> docs_only true`.
4. Fill the record. In section 8, add requirements that describe **current**
   behaviour, each citing the code that proves it
   (`<!-- code:src/auth/session.ts:42 -->`), and the data, interfaces and flows
   worth knowing. Sections 5 and 7 are left out.
5. In a repository of several parts, describe them the same way in
   `components.md` (`system-map.md`); a change that adds no requirement needs
   `set <id> skip_specs true`.
6. Accredit with the quick preset; a human confirms the behaviour is real.
7. Go `phase <id> retro` (a docs-only change skips scrum and sprint), write a
   short `retro.md` (`specmaker-retro`), then archive.
   Tag existing tests with scenario IDs over time.
8. When every area has its page, remove the block "Everything else" under Not
   covered yet in the last of these changes.

## Starting again without `specmaker/`

`docs/design/` is complete without the workspace. If `specmaker/` is gone, `init`
keeps the design and creates a new, empty workspace:

- It stops when `docs/design/` holds files in another format, and lists them,
  or when a record there isn't on main as it is.
- It lists the existing records in `specmaker/old-records.json`. They are
  history: never edit them.
- It prints records that were never built. Ask the user about each: drop it
  (`archive <id> --dropped "<reason>"`), or start it with `new <id> --again`.
- Fill in `project.md` again with the user, with the master as the starting
  proposal. Then go on with new changes as usual.

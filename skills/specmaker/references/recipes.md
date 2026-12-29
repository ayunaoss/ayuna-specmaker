# Recipes (read when the situation applies)

## Repair paths

| Situation | Path |
|---|---|
| A stakeholder asks for something different mid-change | [change-requests.md](change-requests.md): record, freeze, batch triage, then backlog, amend or a new change |
| The intent or design was wrong, and the design is approved | Record it as a request, decide `amend`, then `amend --cr ... --to ideate\|propose` → review → approve again |
| The implementation is wrong but the design is right | Stay in the sprint and fix the code; the verifier checks it again |
| A sprint needs a small design decision the record did not make | Record a deviation (sprint skill). If it changes a requirement, a decision or a contract, it is a change request |
| A typo or wording fix in a locked design | "A wording fix in an approved design" in the accredit skill |
| Evidence says "the code changed since" | Run `gates` and a new verifier round, then ask again |
| A signed sprint's files changed afterwards | Put them back, or `sprint-start <id> N`: the sprint runs again |
| "The starting point is gone" | Usually a shallow clone: `git fetch --unshallow`. Really gone: `ask <id> baseline --reason "..."`, and a person signs |
| Lite turns out too small for the change | Before the go-ahead: `set <id> track full`. After it: `amend` first |
| Code was edited by hand outside specmaker | Run the retro skill's drift check; fix the code, or open a change for the design |
| A change will not be built | "Dropping a change", below |
| Two open changes touch the same requirement | one of them gets the other under `Needs` in the roadmap, and is designed after it is archived |

## Dropping a change

When the user decides that a change will not be built, in any phase. The master stays
as it is, and the roadmap row is free.

- **A draft on which nobody signed or agreed anything:** `archive <id> --dropped "<reason>"`
  **deletes** it with its record. Ask the user first, and show them what `--dry-run`
  says about code changed on main.
- **Otherwise** the change keeps its record, marked Dropped:
  1. If a sprint started, take its code back: `ask <id> rewind --to change` (`change-requests.md` §4), and sign.
  2. `ask <id> drop --reason "<reason>"`, and sign. It lists files that still differ from
     what they would be without the change. Put back what belongs to this change. Never
     undo work of a teammate or another change; the person accepts such a file:
     `--accept unchanged:<file> "<reason>"`.

To take a feature that was marked Dropped up again, run `new <id> --again`: it becomes
`<id>-2`, and the roadmap row follows it. After a deleted draft, `new <id>` is enough.

## Adopt: describe an existing codebase

1. Run `init`, then fill in `project.md` from what the repository shows
   (stack, CI, test command). Ask about anything you cannot verify.
2. Pick one capability at a time, starting with the area about to change.
   Never describe the whole system in one go.
3. Run `new baseline-<capability> --track lite --kind docs`.
4. Fill the record. In section 8, add requirements that describe **current**
   behaviour, each citing the code that proves it
   (`<!-- code:src/auth/session.ts:42 -->`), and the data, interfaces and flows
   worth knowing. Sections 5 and 7 are left out.
5. In a repository of several parts, describe them the same way in
   `components.md` (`system-map.md`); a change that adds no requirement needs
   `set <id> skip_specs true`.
6. Review it (accredit skill). The person who signs confirms that the behaviour is real.
7. Go `phase <id> retro` (a docs-only change skips scrum and sprint), write a
   short `retro.md` (`specmaker-retro`), then archive.
   Put scenario IDs into the names of existing tests over time.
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

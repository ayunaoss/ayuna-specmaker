# Repairs: when something went wrong

| Situation | Path |
|---|---|
| A stakeholder asks for something different mid-change | `guide requests`: record, freeze, batch triage, then backlog, amend or a new change |
| The intent or design was wrong, and the design is approved | Record it as a request, decide `amend`, then `amend --cr ... --to ideate\|propose` → review → approve again |
| The implementation is wrong but the design is right | Stay in the sprint and fix the code; the verifier checks it again |
| A sprint needs a small design decision the record did not make | Record a deviation (sprint guide). If it changes a requirement, a decision or a contract, it is a change request |
| A typo or wording fix in a locked design | `guide wording-fix` |
| Evidence says "the code changed since" | Run `gates` and a new verifier round, then ask again |
| A signed sprint's files changed afterwards | Put them back, or `sprint-start <id> N`: the sprint runs again |
| "The starting point is gone" | Usually a shallow clone: `git fetch --unshallow`. Really gone: `ask <id> baseline --reason "..."`, and a person signs |
| Lite turns out too small for the change | Before the go-ahead: `set <id> track full`. After it: `amend` first |
| Code was edited by hand outside specmaker | Run the drift check (`guide drift`); fix the code, or open a change for the design |
| A change will not be built | "Dropping a change", below |
| Two open changes touch the same requirement | one of them gets the other under `Needs` in the roadmap, and is designed after it is signed |

## Dropping a change

When the user decides that a change will not be built, in any phase. Design that it signed goes
back to the text from before, and the roadmap row is free.

- **A draft on which nobody signed or agreed anything:** `archive <id> --dropped "<reason>"`
  **deletes** it with its record. Ask the user first, and show them what `--dry-run`
  says about code changed on main.
- **Otherwise** the change keeps its record, marked Dropped:
  1. If a sprint started, take its code back: `ask <id> rewind --to change` (`guide amending`), and sign.
  2. `ask <id> drop --reason "<reason>"`, and sign. It lists files that still differ from
     what they would be without the change. Put back what belongs to this change. Never
     undo work of a teammate or another change; the person accepts such a file:
     `--accept unchanged:<file> "<reason>"`. It is refused when a later design changed the
     same text: then write the design that is right now as a change of its own. Show the user what was designed on top of it.

To take a feature that was marked Dropped up again, run `new <id> --again`: it becomes
`<id>-2`, and the roadmap row follows it. After a deleted draft, `new <id>` is enough.

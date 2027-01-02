# Amending: changing an approved design

## The path (class 2)

```text
ask request CR-NNN --outcome amend, sign
   -> impact                       (what is affected)
   -> ask rewind, sign (optional)  (take back code that the change makes wrong)
   -> amend --cr CR-NNN[,..] --to ideate|propose --reason "..."
   -> ideate: update sections 1 to 5   (only when goals, scope or solution shape change)
   -> propose: update sections 6 to 8, contracts (only what the request needs)
   -> accredit: all reviewers of the preset read it again and mark what changed
   -> scrum: re-plan the affected stories; ask design, sign (lite: agreed in chat)
   -> sprint: run reopened or rewound sprints first, then continue
```

**Choosing where to re-enter:**

- `--to ideate` when the request changes a goal, a non-goal, the success
  measures, or the solution's shape.
- `--to propose` for everything else: behaviour, interfaces, data or decisions
  inside the same shape.

**Rewinding** takes back the sprints' own files. Everything under `specmaker/`, `docs/design/`
and teammates' work stays. Choose the smallest one that removes the wrong work:

| `ask <id> rewind --to` | Takes back | Use when |
|---|---|---|
| `head` | uncommitted changes only | work in progress is now pointless |
| `sprint:N` | sprint N and every later one | the design they were built on was wrong |
| `change` | all sprints | the design changes so much that a clean start is cheaper |

A person signs it; `ask` lists every file first. `sign` saves everything as it was,
also uncommitted work, in a branch `specmaker-backup/<id>/<time>`, restores the files,
and commits. History is not rewritten. `git checkout <backup branch> -- <file>` brings a
file back. The sprints get status `rewound`, and their tasks are open again.
It refuses when a sprint is merged already (undo it with a new sprint), or when a
teammate changed one of the files on main.

**Not rewinding** is often right. Code that still satisfies the changed
scenarios can stay. The new approval reopens every signed sprint with a story that covers a
changed requirement, names a changed part in its line `Design`, or depends on such a story.
That sprint runs again, with fresh gates, a new
verifier and a new signature; the script refuses old evidence.

**Amendment limit.** A change has three amendments. Past them, each
one needs a person's signature: `ask <id> amend --over-budget --reason "<why>"`. Hitting the
limit usually means the approach was wrong. Say so, and suggest dropping the change
(`guide repairs`) and starting it again with `new <id> --again`.

## In each phase

**Ideate** (goals, scope or the solution's shape changed) **and propose:** read the requests being
applied (`cr list` and `requests/CR-NNN.md`), the ledger since the last approval, and any
rejection or review report that caused the amendment. In ideate revise only the affected
sections (1 to 5), with the user, one question at a time. Record each revised decision in the
ledger with `--ref CR-NNN`. Change only what the requests require. The script lists what
changed for the reviewers.

**Scrum,** after the new review:

1. Run `impact <id>`: the changed requirements, their stories, and the
   reopened sprints.
2. For each affected story, add tasks for the new or changed scenarios. Adjust
   `**Covers**` when scenario IDs were added or removed, and size it again.
   Stories that the change does not touch keep their ticks.
   A part of the design that changed must be named by a story in `**Design**`; `check` refuses the plan otherwise.
   If a signed story is right as it is although a part that it names changed, or a story before it runs again, say so in
   the table of section 2, before the review: `| lib-a | S1 | D2 changes | not affected | <reason> |`. A changed
   requirement always opens it.
3. Requests decided as `backlog` (class 1) are folded in now as new or changed
   stories. Name the request in the story text, for example "(CR-004)".
4. Reopened and rewound sprints keep their numbers and run first. Re-check the
   capacity of the remaining sprints.
5. Run `check <id> backlog`, then get the approval again (scrum guide).

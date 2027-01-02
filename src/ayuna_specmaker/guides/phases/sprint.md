# Sprint: build what was approved

**Goal:** each story built exactly as the record says, with its proof.

**Someone asks for something new or different?** Don't change course. Record it with `cr add` (`guide requests`), say it is
parked until the sprint boundary, and continue. Only a **blocker** (continuing would build something known to be wrong) is
triaged at once, with the user.

## 1. Start

- To start sprint N: commit, then `sprint-start <id> N`. It writes the sprint file with the goal and the stories, and starts
  the first story's clock. Tell the user the goal, the stories, and any `owner: human` tasks.
- It refuses when the design or plan changed since the approval, when a decision isn't committed, or when code changed that
  no approved design lists. Never write code before a sprint starts. Show the user those files: they revert them, or accept
  them with a reason: `sprint-start <id> N --accept early-code:all "<their words>"`.
- A sprint starts only when everything that its components need is complete, rework included. `next <id>` says what it
  waits for. Tell the user; never build around it.
- `reopened` or `rewound` sprints run before any later sprint. `impact <id>` shows what changed; only affected stories need
  work, but evidence and signature start over, in files of the new run (`sprint-NN-run2...`).

## 2. Build, one story at a time

`next <id>` prints the **work packet** of the current story: its tasks, scenarios, parts of the design, allowed files and
rules. The packet is a start, not a limit: read more of the design when you need it.

1. **Read** the story's scenarios and the decisions and blocks it touches, and its tasks.
2. **Tests first:** one test per covered scenario, with the ID in its **name** (`test_idle_session_expires__AUTH_01_1`, or
   `AUTH-01.1` in a title). The results file proves it; a comment proves nothing. One failed test fails the gate. Watch them fail for the right reason.
3. **Implement** exactly as the record says, with the names and values it fixed, and only the tasks listed. Name anything
   new by `guide naming`, after the repository's own rules.
4. **Run** the story's tests and the relevant existing suite.
5. **Finish:** `next <id> --done T3.1 T3.2` ticks tasks that are done and passing, logs them, and prints what follows. The
   last one closes the story and starts the next one's clock. Never tick `owner: human` tasks; the user does. Commit at story
   boundaries if the user's workflow allows.

**Stop rule** (`guide sizing`): run `attempt <id> S3` when you go on with a story after a break, and
`attempt <id> S3 --failed "<what still fails>"` after each fix that did not work. After 3 failed attempts or 6 hours it says
STOP: report to the user and end your turn. Never use `--resume` before they answer. Whenever you end your turn with a story
unfinished, first run `attempt <id> S3 --wait "<what you need>"`, so waiting does not count.

You may delegate a story to a subagent: give it the packet that `next <id>` prints and the rules below, and review its diff
before you run `--done`.

## 3. Stay inside the design

- **One approach:** no second way, fallback or parallel version that the record doesn't name. If the chosen one doesn't work,
  the stop rule ends the attempts, and the user decides on a change request.
- **Build nothing extra** (`guide rules`, Scope). Before `--done`, read the diff: each added block traces to a line of the
  record or the task. Remove what does not. If the design seems wrong or incomplete, say so; do not fix it in the code.
- Change only files in the sprint's task `files:` lists. If another file must change, ask the user first, then record it under
  `## Deviations` in the sprint file with the reason. The person who signs sees every deviation.
- If a design decision is missing:
  - **Small and invisible** (a private helper's name): decide, and note it as `- [x] <decision> - reason`. In deployment,
    configuration and pipeline files no setting is invisible: ask.
  - **Anything observable, or contradicting the record or a contract:** stop. Add `- [ ] <question>`, record
    `ledger <id> --kind deviation`, and ask the user. Design changes go through a change request. Never edit a locked design
    file to fit the code, and never weaken a test to pass a wrong scenario.
- **A spike** changes no project file (`guide spikes`). An unknown the design never listed is also recorded with
  `ledger <id> --kind escaped "<what, and what it affects>"` (`guide unknowns`).

When every story is done, `next <id>` prints the verify guide.

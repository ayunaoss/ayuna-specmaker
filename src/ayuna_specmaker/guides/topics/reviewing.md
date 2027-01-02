# Reviewing: fresh-context reviewers

You, the drafting agent, are the **author**. You remember the whole
conversation, which is exactly why you cannot see the gaps in what you wrote. A
**fresh-context reviewer** starts with an empty context. It knows only the
files you hand it. If the documents do not explain something, the reviewer
notices, because it has nowhere else to look.

Three phases use fresh-context reviewers:

- ideate: the challenger, on every full-track change and every roadmap; more lenses
  are optional.
- accredit: mandatory design review.
- sprint: mandatory design-to-code verification.

## Dispatch

`check <id> --prepare-review` and `gates` write one instruction file per reviewer in
`reviews/instructions/`. Spawn each reviewer with your harness's subagent tool, in a **new** child
session. Never reuse a reviewer session. Its whole prompt is:

```text
Read specmaker/changes/<id>/reviews/instructions/<file>.md and do exactly what it says.
```

Pass **nothing else**: no chat history, no reasoning, no earlier findings (the file names those that the reviewer needs), no opinion of the
design. Never edit an instruction file: `sign` renders it again and compares.

| Harness | Tool | Agent |
|---|---|---|
| OpenCode | the subagent tool (`task` in V1, `subagent` in V2) | `general`, or the agent named by `Reviewer agent` in `project.md` |
| Claude Code | `Agent` | `general-purpose` |
| Codex | `spawn_agent` | default |
| Antigravity | `invoke_subagent` | default |

Run independent reviewers in parallel when the harness allows it. Each one
writes its own report file, so a run that is cut off can resume. Before you
dispatch, check which reports already exist for the round and skip those
reviewers, but only **complete** reports count (see "Failed reviewers").

**Reviewers are read-only, and you check it.** Record `git status --porcelain`
before dispatching and compare it afterwards. If a reviewer changed anything
outside `reviews/`, restore those files from git, discard that report, and
re-dispatch.

**Failed reviewers.** A report without its `Verdict:` line and `## Findings`
heading means the reviewer did not finish. Retry once. If it fails again,
use the cold-read fallback below. The script goes on only with a complete report
from every reviewer it named.

In OpenCode 2.x the `subagent` tool returns immediately and the reviewer works
in the background. Wait for each `<background-result kind="subagent">`
message, then check that its report file exists, before you triage. Do not
read a report while it is still being written.

### Isolation probe

Before the first dispatch in a session, run `specmaker doctor --isolation
start` and send the probe prompt it prints, verbatim, to one fresh subagent.
Then run
`doctor --isolation check`. `none` (the probe saw the canary, so it
sees this conversation): it is not a fresh-context reviewer; use the fallback below.
`partial` (it sees `AGENTS.md` or similar) or `full`: continue. Each reviewer says in its report
how fresh it is (`Isolation:`). The script refuses `none`, and one that is left out.

### Model diversity

If `project.md` names a reviewer model and the harness lets you choose a model
per subagent, use it. A second model catches different issues. Record the model
in each report header.

### Fallback: cold-read mode

If the harness has no subagent tool, or the probe fails, do not review in your
own context. That would not be a fresh-context review. Instead:

1. Tell the user to open a **new** session in the same project and send the prompt above.
2. Continue once the report exists.

## Budget

Before dispatching, tell the user how many reviewers will run and which ones,
for example: "Round 1: 5 reviewers (standard preset)". The cost of a review
grows with the number of reviewers. `project.md` sets the default preset;
the user may change it for this change.

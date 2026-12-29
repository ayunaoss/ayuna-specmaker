# Reviews

Reviewers start with an empty context. They see the files, never your conversation, so they find what the
author can't see.

```mermaid
flowchart TD
  D[Design] --> V["check --prepare-review:<br/>version, list of changes, instructions"]
  V --> R1[reviewer] & R2[reviewer] & R3[reviewer]
  R1 & R2 & R3 --> F{Blocker, Major<br/>or weaker?}
  F -- no --> P[Plan]
  F -- yes --> Y{{You decide each one}}
  Y -- fix --> D
  Y -- "decline, with a reason" --> L[(Ledger: not raised again)] --> P
```

## Handle findings

Every finding must cite **evidence**: `doc:`, `code:`, `absent:`, or it is
filed as a `question`. Questions never block. The agent goes through the
Blockers and Majors one at a time, with a recommendation for each:

```text
Agent: Finding 1 of 1 (Major, raised by comprehension and consistency):
       "When both limits pass, the client gets session_lifetime_exceeded, but no
       scenario says so." Evidence:
       doc:docs/design/decisions/idle-session-timeout.md#8.
       Options: FIX (add a scenario to SESS-03), CONTEST, DECLINE (accept the trade-off), ESCALATE.
       I'd FIX it: reason codes are part of the client contract (goal G3).
You:   Decline. Clients do the same thing for both codes.
```

```bash
specmaker ledger idle-session-timeout --kind declined \
  --ref "accredit-r1-comprehension#G1, accredit-r1-consistency#G1" \
  "Precedence stays in the validation flow only: both reasons trigger the same client action."
```

Declined and decided items are in the ledger, and every reviewer but *comprehension* reads the
ledger, so the next round won't re-raise them. After an edit,
`check <id> design --prepare-review` names who reviews it: consistency, each reviewer whose
Blocker or Major was fixed, and zoom-out if the preset has it. New defects are hunted
for two re-review rounds at most. What is still open then, you have fixed or
carry into the plan, and `sign` shows it.

**A Blocker is never declined.** Until it is fixed and reviewed again, or settled in the ledger,
the change doesn't move on: `--kind contested` with evidence, `escalated` with your ruling, or
`condition`, which carries it into the plan as a story that names the entry (`L-NNN`). The
ledger is append-only, so the latest entry for a finding stands. The script also refuses
incomplete reports (no `Verdict:` line or no `## Findings`), a report about another version,
one that leaves an item unmarked, and one whose verdict disagrees with its findings.

**"Weaker" is a finding of its own.** When a reviewer marks an item as weaker, restore it, or
accept it by name at the approval: `--accept weaker:SESS-02.1 "<your reason>"`. It stays
on the list until then, however often the text is edited.

## Cost and reviewer model

| Preset | Reviewers | Typical use |
|---|---|---|
| quick | consistency, readiness | lite track, docs-only baselines |
| standard | zoom-out, comprehension, critic, consistency, readiness | most full-track changes |
| deep | standard + security + codebase | auth, payments, personal data, migrations, public APIs |

Set the default in `project.md`:

```markdown
## Review Policy
- Default preset: standard
- Reviewer model: a different model family from the drafting model, when available
```

Lite changes always start with `quick`. For one change, ask for a **stronger** preset:
"use the deep preset for this one" (`specmaker set <id> preset deep`). A weaker one than the
project's default is refused. The script adds `security` to any preset when the record
names a new dependency or service and, on full, when it says that login, secrets,
personal data or payments are touched. The agent always states the reviewer count before
dispatching. Check that number before you say yes.

**What specmaker costs in context.** Only the short description of the one skill is always
loaded. The skill has at most 600 words and each guide at most 1,000; `next` prints the one that is needed now.
Reviewers load their own instructions, in their own fresh context.

**Different reviewer model in OpenCode (optional).** Define a subagent and tell
specmaker to use it. Create `.opencode/agents/reviewer.md`:

```markdown
---
description: Fresh-context specmaker reviewer. Reads only the files it is given and writes one report.
mode: subagent
model: <provider>/<model>
---
You are a fresh-context reviewer. Follow the instruction file named in your prompt exactly.
```

Then add this line to `project.md` under Review Policy:
`- Reviewer agent: reviewer`. OpenCode's permission syntax differs between
versions, so check its agents documentation before adding edit or shell
restrictions. The verifier needs read-only shell access for `git diff`.

## Without subagents

Before the first review in a session, the agent checks that its subagents
really start fresh:

```bash
specmaker doctor --isolation start
```

This prints a random canary (now in the agent's context) and a probe prompt
without it. The agent sends the prompt to one fresh subagent, which writes
what it can see to a file. Then:

```bash
specmaker doctor --isolation check
```

```text
isolation: partial (instruction files visible: AGENTS.md)
Write it into each report header: Isolation: partial
```

If the probe repeats the canary, it sees the parent conversation: the result
is `NONE` (exit 1), and reviews use cold-read mode. Only the canary's hash is
stored, outside the repository, so a reviewer reading files cannot find it.

If your agent cannot spawn subagents, or the isolation probe finds that a
"fresh" reviewer can see your chat, the agent will not review the design in its
own context. Instead it asks you to open a new session for each reviewer:

```text
Agent: I can't run an isolated reviewer here. Open a NEW session in this project and send:
       Read specmaker/changes/idle-session-timeout/reviews/instructions/design-r1-readiness.md and do exactly what it says.
       Tell me when the report exists.
```

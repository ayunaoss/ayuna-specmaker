# Reviews

Reviewers start with an empty context. They see the files, never your conversation, so they find what the
author can't see.

```mermaid
flowchart TD
  D[Design] --> V["check --prepare-review:<br/>version, list of changes, instructions"]
  V --> R1[reviewer] & R2[reviewer] & R3[reviewer]
  R1 & R2 & R3 --> F{Anything<br/>open?}
  F -- no --> P[Plan]
  F -- "a clear fix" --> X[The agent makes it,<br/>and shows you later] --> N
  F -- "everything else" --> Y{{You decide,<br/>in one list}}
  Y -- fix --> N{Fourth<br/>round?}
  Y -- "leave it, with a reason" --> L[(Ledger: not raised again)] --> P
  N -- no --> V
  N -- yes --> S{{STOP: you decide<br/>how to go on}}
```

## Handle findings

A **finding** is a problem that a reviewer reports. A *Blocker* must be settled before the change goes on. A *Major* must be fixed, or
you decide to leave it. A *Nit* is small and blocks nothing; `sign` lists the Nits, so that you see if one is more than that. Each Blocker and Major says two things:

- **Evidence:** where it is. `doc:` is a place in a document, `code:` a place in the code, and `absent:` something that
  a requirement or a rule asks for and that isn't there. What a reviewer can only ask is a question, and questions never block.
- **Breaks:** what it violates, by name: a goal (`G1`), a requirement (`SESS-03`), a decision (`D2`), a block of a page, a
  heading of `project.md`, or a numbered rule of the reviewer's guide (`rule:consistency-2`).

The script checks that these names exist. So "consider adding a cache" can't stop your change: it breaks nothing.
If a finding doesn't say enough, the agent sends the report back to its reviewer, once:

```text
  reviewer critic -> reviews/accredit-r2-critic.md (goes back to its reviewer)
    G1 breaks 'a nicer design', and nothing has that name
```

If it still says too little after that, **you decide** what becomes of it: fix it, carry it into the plan, or leave it. Until then the design can't be approved.

### Who decides on a fix

| The fix | Who |
|---|---|
| **Clear:** it removes the problem and changes nothing that the design promises | The agent makes it. You see all of them together before you approve |
| **Any other:** it changes a goal, requirement, example, decision, contract, dependency, limit, unknown, or the list of files | You. The agent shows one list with a recommendation for each, and you can talk about any of them |

```text
Agent: I corrected two things: a wrong file name in section 5, and a missing exit check in phase 2.
       One is for you. "When both limits pass, the client gets session_lifetime_exceeded, but no
       scenario says so." (Major, raised by comprehension and consistency.) I'd add a scenario
       to SESS-03, because reason codes are part of goal G3.
       You can also say that the reviewers are wrong, or leave it with a reason.
You:   Leave it. Clients do the same thing for both codes.
```

The agent records your answer in the *ledger*, the diary of the change:

```bash
specmaker ledger idle-session-timeout --kind declined \
  --ref "accredit-r1-comprehension#G1, accredit-r1-consistency#G1" \
  "Precedence stays in the validation flow only: both reasons trigger the same client action."
```

If you choose a fix, the kind is `fix`, and `--ref` also names what changes. Without that entry the script refuses the next round:

```text
no new round yet: only the user changes what the design promises, and since the last round changed:
  AUTH-01
```

Before you approve, you read every correction with the text before and after:

```text
  corrected after a review: 5/solution
    before: The session middleware checks last-seen time on every request.
    after: The session middleware checks last-seen time once per request.
  corrected after a review, as you decided (L-004): AUTH-01
    before: The system SHALL end a session 30 minutes after its last authenticated request.
    after: The system SHALL end a session 20 minutes after its last authenticated request.
```

(`5/solution` is the part "Solution" of section 5 of the record.)

**A Major is never just left open.** The change moves on when the same reviewer calls it fixed in the next round, or when your answer is in the
ledger. An agent that contests a finding has to point at a place that shows why it is wrong: `doc:<file>#<section>` or `code:<path>:<line>`.

**A Blocker is never declined.** Until it is fixed and reviewed again, or settled in the ledger,
the change doesn't move on: `--kind contested` with evidence, `escalated` with your ruling, or
`condition`, which carries it into the plan as a story that names the entry (`L-NNN`). The
ledger is append-only, so the latest entry for a finding stands. The script also refuses
incomplete reports (no `Verdict:` line or no `## Findings`), a report about another version,
one that leaves an item unmarked or marks it without a reason, and one whose verdict disagrees with its findings.

**A report can't be changed afterwards.** The script notes what each finished report says. If a finding disappears from it, or a whole report
is deleted to get a better one, the work stops until the report is back:

```text
put the report back as its reviewer wrote it. A finding is fixed and reviewed again, or settled in the ledger, and its report stays
```

**Each round answers the round before.** In a re-review the reviewer says under `## Earlier findings` of each Blocker and Major whether it is
fixed or still open.

**Questions of a reviewer go to you.** The agent asks you, and writes your answer into the ledger. The comprehension reviewer also says
in its own words what the design proposes. You read that and say whether it is what you meant. `sign` shows all of these answers again.

**"Weaker" is a finding of its own.** When a reviewer marks an item as weaker, restore it, or
accept it by name at the approval: `--accept weaker:SESS-02.1 "<your reason>"`. It stays
on the list until then, however often the text is edited.

### Three rounds, then you decide

Every edit is reviewed again, also a small one. `check <id> --prepare-review` names who does it: consistency, each
reviewer whose Blocker or Major was fixed, and zoom-out if the preset has it. So that this comes to an end, a review has
three rounds:

| Round | What can block |
|---|---|
| 1 | Every finding |
| 2 and 3 | Only an earlier finding that isn't fixed, and a problem that the last edit caused |
| 4 | There is none, unless you ask for it |

Each finding of round 2 or 3 says which of these it is, in a line `Origin:`, and the script checks it.

**Found late.** Reviewers still read the whole design each time, and may see something that everybody missed in round 1. That
starts no round. It comes to you as a list, and for each you choose: fix it now (`--kind fix`), do it as a story of the plan
(`--kind condition`), or leave it with a reason (`--kind declined`, for a Major only). Until you did, nobody can approve the design.

**The stop.** After three rounds the agent ends its turn with what is open and these choices:

```text
STOP: this review used its 3 rounds. Don't start another one, and don't edit further. Tell the user what is open, and let them choose:
  edited since round 4, not reviewed: 5/solution
  1. one more round: `check session-expiry --prepare-review --one-more "<their words>"`
  2. settle what is open without an edit, and put the last edit back: `ledger --kind contested|escalated|condition --ref <report>#G<n>`
  3. the approach doesn't hold: `phase session-expiry propose --back "<their words>"`, or ideate; the rounds count anew after the work there
  4. drop the change: `ask session-expiry drop --reason "<their reason>"`
```

(Rounds are numbered through the whole change, and the first one belonged to ideate. So this is round 4 of the change,
and the third of the design.) You answer in the chat, and the agent runs the command. An amendment, a design that you
sent back, and one that you rejected start a new count.

**Small things.** A Nit never starts a round. It waits for the next edit that is needed anyway, or the agent corrects all of
them in one edit of the wording: `--prepare-review --wording-only` asks only the consistency reviewer, and uses up no
round. If that edit changed the meaning of something, it gets an ordinary round.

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
Each report says in its line `Isolation:` what the probe found: `full`, `partial` or `cold-read`. Without that line, or with another word,
the report doesn't count.

If your agent cannot spawn subagents, or the isolation probe finds that a
"fresh" reviewer can see your chat, the agent will not review the design in its
own context. Instead it asks you to open a new session for each reviewer:

```text
Agent: I can't run an isolated reviewer here. Open a NEW session in this project and send:
       Read specmaker/changes/idle-session-timeout/reviews/instructions/design-r1-readiness.md and do exactly what it says.
       Tell me when the report exists.
```

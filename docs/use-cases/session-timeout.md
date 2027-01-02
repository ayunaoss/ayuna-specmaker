# Session timeout: from idea to archive

> **New here?** **This is the story of one change over six days, with every file it left behind.** The agent runs the commands; people talk, decide and sign. You don't need to understand
> every line of the outputs. Words such as *gate* or *ledger* are explained in [Words](../words.md), and
> [your first change](../first-change.md) shows how to start by yourself.

This follows one real change through all six phases. Every file mentioned
exists in [`examples/acme-notes`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes). Open them side by
side as you read. The conversation excerpts are shortened but faithful to how
the agent behaves.

The story keeps its design in one file, the **record**
[`docs/design/decisions/idle-session-timeout.md`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/docs/design/decisions/idle-session-timeout.md),
and ends with an update of the **master design**, the other pages in
[`docs/design/`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/docs/design/index.md). An earlier change,
`baseline-session`, described how sessions behaved before.
[The full walkthrough](../walkthrough-full.md) shows how the same team
runs its next full-track change, with a probe and a spike before the design is
approved.

```mermaid
flowchart TB
  D1["<b>Day 1 · ideate</b><br/>talk, impact, challenger"] --> D2["<b>Day 2 · propose</b><br/>decisions, exact text"]
  D2 --> D3["<b>Day 3 · accredit and scrum</b><br/>4 fresh reviewers, 3 stories, 2 sprints"]
  D3 --> S1{{Alex signs the design and the plan}} --> D4["<b>Day 4 · sprint 1</b><br/>idle limit"]
  D4 --> S2{{Alex signs}} --> D5["<b>Day 5 · sprint 2</b><br/>12-hour limit"] --> S3{{Alex signs}} --> D6["<b>Day 6 · retro and archive</b>"]
```

**The setup.** Acme Notes is a small Python service. Its sessions never expire.
A security review found five-week-old tokens on a shared laptop that still
worked. Alex, the tech lead, opens OpenCode in the repository, where specmaker
is set up (`specmaker init --tools opencode`, which also asked for the URL of the repository). Alex works on a branch, `idle-session-timeout`.

---

## Day 1: triage and ideate

> **Alex:** @specmaker Session tokens never expire. Security found five-week-old tokens on a
> shared laptop that still work. I want sessions to time out.
>
> **Agent:** This changes how every request is authorised and has security sign-off
> implications, so I recommend the **full track** (all six phases) over lite. Shall I start
> change `idle-session-timeout`?
>
> **Alex:** Yes.

The agent runs `specmaker new idle-session-timeout`. From here on, `specmaker next` prints
the step to take and the guide for it. The agent starts asking questions, **one at a time**:

> **Agent:** What does "time out" mean to security: after inactivity, after a fixed period, or
> both? A fixed period alone would still leave a stolen token usable for that whole period.
>
> **Alex:** After inactivity. 30 minutes, same as the laptop lock.
>
> **Agent:** An idle limit alone has a gap: a script replaying the token every 29 minutes keeps
> it alive forever. Do you also want an absolute lifetime? One working day (12 hours) is common.
>
> **Alex:** Good point. Yes, 12 hours. Dana from security agrees with both.

Each firm decision goes into the append-only ledger
([`ledger.md`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/ledger.md),
L-001 and L-002). The agent challenges the obvious alternatives: self-expiring
signed tokens would break the no-dependency rule in
[`project.md`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/project.md), and a proxy timeout
works on connections, not sessions. Those rejections become the Alternatives in
section 5 of the record.

Before the shape is worked out, the agent shows Alex what the change would touch:
SESS-02, `session.py` and its tests, and everyone signs in once more after the
release. Signing in and signing out must keep working; the gates will prove that in
every sprint. Alex confirms, and `impact idle-session-timeout --confirm` puts the
answer on record (L-003).

When nothing important is left open, the agent writes the rest of sections 1 to 5 of
[the record](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/docs/design/decisions/idle-session-timeout.md). They hold:

- a TL;DR with the one decision to make
- three goals, three non-goals and measurable success criteria
- the impact: what changes, and that sign-in and sign-out must keep working
- the challenge: what happens without each goal, what simpler option was checked, and
  `Contradictions:`
- the one unknown, already answered, and the risks
- the approach, with a context diagram

Sections 6 to 8 stay empty: `check` refuses content there before the approach is
settled. `check idle-session-timeout record` passes.

Then somebody who didn't write it argues against it. One fresh reviewer, the
[challenger](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/accredit-r1-challenger.md),
asks of every goal whether it has to exist:

> **Agent:** The challenger says that the 12-hour limit goes beyond the finding: the idle limit
> alone ends the five-week-old tokens. Drop it, or keep it?
>
> **Alex:** Keep it. Dana worries most about a copied token that a script keeps using.

The reason goes into the ledger as `KEPT` (L-004), so no later reviewer raises it again
without new evidence. The agent runs `phase idle-session-timeout propose`.

## Day 2: propose

Now the exact text is written. That is the slowest part to read, and the one that prevents most mistakes.

> **Alex:** @specmaker let's propose
>
> **Agent:** Section plan: modify `SESS-02 Session validity` (it currently says "until sign-out")
> and add `SESS-03 Absolute session lifetime`, both on the page `notes-api/identity/session`, with its
> data, interface and validation flow. Two decisions are open: where expiry state lives, and
> how code gets the current time. No contracts: the API shape is unchanged. Agree?

The decisions come first (section 6), so the rest can build on them. D1 keeps
server-side timestamps. It is costly to reverse, so it compares two options, and
the master gets a block about it under Key decisions. D2 passes in a clock instead of
patching `datetime.now`. D3 deletes an expired session when it is found.

Then comes section 8, the exact new text for the master, with Alex's go-ahead
after each group. SESS-02 is written in full and marked `Change: modified`,
keeping the sign-out scenario SESS-02.2 and adding SESS-02.3. SESS-03 is `added`.
All of it is in present tense, because this text becomes the master word for
word. The details that matter most to the implementer are exact:

- the order of the checks (lifetime first)
- inclusive bounds (exactly 30 minutes means expired)
- three reason codes

No new dependency is needed, and the record says so. Section 7 plans the build: two phases, a file boundary of three paths, and how
the tests are named.

`check design` passes, and the agent runs `phase idle-session-timeout accredit`.

## Day 3: fresh eyes

Four agents that know nothing of the conversation read the design. If something is only in Alex's head, they stumble over it.

The agent runs `check idle-session-timeout design --prepare-review`. The script
keeps this version of the design, names the reviewers, and writes
[a list of everything the change alters](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/design-r2-changes.md)
in the master, with the old text next to the new.

> **Agent:** Your default preset is *quick*: consistency and readiness. The record says this
> touches login, so the script adds *security*. The text has to explain itself to people who
> were not here, so I suggest *comprehension* as well: 4 reviewers. Go?
>
> **Alex:** Go.

The agent first spawns an isolation probe to confirm that the subagents cannot
see the conversation. Then it spawns the fresh-context reviewers in parallel.
Each gets one sentence: read this instruction file and do what it says. The script wrote the
file. It names what this reviewer looks for, the design files, the list of changes, the
ledger and the charter. The comprehension reviewer gets only the design files.
The others mark each item on the list as same, stronger or weaker. One "weaker"
would hold the design until the item is restored or Alex accepts it by name.

- [Comprehension](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/accredit-r2-comprehension.md)
  paraphrases the design back. The paraphrase matches Alex's intent. It raises a
  Major: what a client sees when both limits pass is in the validation flow, but in no
  scenario.
- [Consistency](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/accredit-r2-consistency.md)
  independently raises the same Major.
- [Readiness](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/accredit-r2-readiness.md)
  finds no open decisions.
- [Security](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/accredit-r2-security.md)
  finds nothing either.

> **Agent:** One Major, raised by two reviewers: the precedence of `session_lifetime_exceeded`
> over `session_expired` is client-observable but no scenario covers it. I recommend FIX: add a
> scenario. Your call: FIX, CONTEST, DECLINE or ESCALATE?
>
> **Alex:** Decline. Clients do the same thing for both codes.

The decline goes into the ledger (L-005 and L-006), so a later round would not raise it
again. Two more things need Alex: the comprehension reviewer asked whether the HTTP layer passes new reason codes on (L-007), and the agent shows the
reviewer's paraphrase of the design. "Yes, that is what I meant" (L-008). Without these answers the script would not go on. There is no verdict yet: Alex will decide on the design and the plan together.

## Day 3, later: scrum, and the first signature

Only now is the work cut into steps, so that Alex sees the design and its cost together.

> **Alex:** @specmaker plan it: two-day sprints, about 5 points each.

The agent builds the
[backlog](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/backlog.md):

| Story | Covers | Size | Depends |
|---|---|---|---|
| S3: enabler, injectable clock | none (enabler) | XS, 1 point | none |
| S1: idle sessions end | SESS-02.1, SESS-02.2, SESS-02.3 | M, 3 points | S3 |
| S2: 12-hour limit | SESS-03.1 | S, 2 points | S1 |

Each story names the parts of the design it builds, its first task writes the failing tests, and every
task names its files and what it needs. The Sprint Plan follows the record's two phases. `check backlog` confirms
that every scenario is covered, there are no cycles, and no dependency is
planned in a later sprint.

Then the agent runs `ask idle-session-timeout design`. It checks everything once
more, writes the
[accreditation record](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/design-r2-accreditation.md)
from the reviews and the ledger, and leaves the question for Alex:

> **Agent:** The design and the plan are ready for your decision. Please run this in your own
> terminal: `specmaker sign idle-session-timeout`
>
> **Alex:** Done.

`sign` shows Alex what is being approved: the design files, what changes in the
master, the declined finding, the stories with their sizes, the quality gates.
Alex approves with an SSH key. The decision becomes
[a statement](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/approvals/001-design.json)
that later steps verify, and the record is locked: from now on, an edit below its
header stops the work until someone runs `amend` on purpose.
(The example itself is `unsigned`, so that it needs nobody's key.)

## Days 4 and 5: two sprints

The building starts. Each *sprint* is a small batch of work that ends with a proof and a signature.

> **Alex:** @specmaker start sprint 1

`sprint-start` records where the code stood and writes the sprint file. For S3 and then S1, `next`
prints a work packet: tasks, scenarios, the text of the design it builds, and the files that may change.
The agent:

1. writes tests with the scenario in their names, such as `test_idle_session_expires__SESS_02_3`
2. watches them fail
3. implements [`session.py`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/src/notes/session.py)
    exactly as the record says
4. reports them with `next idle-session-timeout --done T1.1 T1.2`; the script ticks the tasks and
    logs progress in [`sprint-01.md`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/sprints/sprint-01.md)

One small, local choice (a test helper's signature) is noted as a resolved
deviation.

Evidence, not claims:

- `gates idle-session-timeout 1` does all that needs no judgement: it runs the two Quality Gates from
  `project.md`, reads in the test results which scenarios passed, checks the sprint, and writes the
  instructions of the verifier:
  [`sprint-01-gates.json`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/sprint-01-gates.json).
- The trace maps each scenario to its story, its result and its test:
  [`sprint-01-trace.md`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/sprint-01-trace.md).
- A fresh verifier reads the record, the diff and the tests:
  [`sprint-01-verification.md`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/sprint-01-verification.md).
  It passes, with one Nit: the "AND the token is rejected from then on" step of
  SESS-02.3 isn't asserted.

> **Agent:** Sprint 1: gates PASS, 3/3 scenarios proven by a test, verifier PASS with one Nit.
> Demo: `PYTHONPATH=src python3 -m pytest -v`. S1 is of size M, so please read its code first;
> `ask` printed the `git diff` command. Then run `specmaker sign idle-session-timeout`.
>
> **Alex:** Read it, and signed.

Acme Notes has no scanner for vulnerable packages or leaked secrets yet. The script doesn't pass
over that: until `project.md` names a gate `security`, Alex accepts the gap by name in each sprint
(`--accept security:no-gate "..."`).

Sprint 2 adds the 12-hour limit in the same way. The verifier raises the Nit
from sprint 1 again, now as a Major, because nobody turned it into a task. An open
Major stops the question until it is fixed or accepted by name. Alex accepts it:
`ask idle-session-timeout sprint 2 --accept finding:G1 "a follow-up test ..."`. The
[statement](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/approvals/003-sprint.json)
holds the reason. That slip becomes a retro lesson.

## Day 6: retro and archive

Look back for a few minutes, then mark the design as built.

> **Alex:** @specmaker close it with a retro

`phase idle-session-timeout retro` writes the retro with the numbers filled in (6/6 points, 2 review
rounds, 0 gate failures). The agent asks what helped and what hurt. Two lessons become new rules in
`project.md`, after Alex agrees:

- "Every client-visible error code appears in a scenario."
- "Each verifier finding becomes a task or a ledger decision before sign-off."

See [`retro.md`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/retro.md).

Last, the agent shows Alex what the archive will do, and then does it:

```bash
specmaker archive idle-session-timeout --dry-run
# added    index.md: Time
# added    index.md: Sessions live on the server
# modified notes-api/identity/session.md: Requirement: [SESS-02] Session validity
# added    notes-api/identity/session.md: Requirement: [SESS-03] Absolute session lifetime
# modified notes-api/identity/session.md: Session
# modified notes-api/identity/session.md: SessionStore
# added    notes-api/identity/session.md: Validating a token
```

The text of these blocks has been in `docs/design/` since Alex signed the design, with the line "Signed, and not built yet" under each. Without
`--dry-run`, archive checks that they are still there word for word, and marks them as built. The record's header
says Built, and the change moves to `specmaker/archive/`, where you find it in the example. The page
[`notes-api/identity/session.md`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/docs/design/notes-api/identity/session.md)
then says, in plain present tense, how sessions work today, and each changed block
names the record that explains why. The next change to sessions starts from there.

## What to take away

- **The conversation shapes the design; the files remember it.** Any new
  session can resume from `status` and the ledger.
- **Fresh eyes review; a human decides.** Reviewers find gaps the author can't
  see. The ledger stops them from re-raising settled points. Only a person
  approves, and here Alex did so three times: the design with its plan, and two sprints.
- **Evidence over claims.** The test results say which scenarios passed. Gates,
  verifier and signature are all bound to the same code, and changed files are
  checked against the plan.
- **The master accumulates.** Each change updates its pages, so the
  source of truth grows with the system instead of being thrown away with the
  change.

Next, [skip, lite or full](../walkthrough-lite.md): smaller requests on the same
project, and how much process each one gets. Then
[Acme Notes grows into a system](../use-cases/growing-system.md): a roadmap of
milestones, and a system that grows from one component to five.

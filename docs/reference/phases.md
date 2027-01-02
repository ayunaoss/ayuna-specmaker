# The six phases

This page follows one full change, the idle session timeout of
[Acme Notes](../use-cases/session-timeout.md), and shows what you type, what the agent runs and what you get.

```mermaid
flowchart TB
  subgraph design [Design: changing your mind is cheap]
    direction LR
    I[ideate<br/>sections 1 to 5] --> P[propose<br/>sections 6 to 8] --> A[accredit<br/>fresh reviewers] --> S[scrum<br/>backlog]
  end
  subgraph build [Build: the design is locked]
    direction LR
    SP[sprints 1 to N,<br/>each signed] --> R[retro] --> AR[(archive:<br/>marked as built)]
  end
  design == "you sign" ==> build
  build -. "the design was wrong" .-> am["amend: back to propose,<br/>and you sign again"]
```

## Start and triage

```text
/specmaker Tokens in Acme Notes never expire. Security found five-week-old tokens on a
shared laptop that still work. I want sessions to time out.
```

The agent recommends a track and says why: here, **full**, because this changes
security behaviour for every request. It then runs:

```bash
specmaker new idle-session-timeout --title "Idle session timeout"
```

## Ideate

The agent asks **one question at a time** and pushes back on weak points.
Expect questions like these:

```text
Agent: Before choosing a timeout: what is the company's screen-lock policy? If laptops
       lock after 30 minutes but sessions live for 8 hours, the lock is the weaker control.
You:   30 minutes. Security confirmed they want the same.
Agent: Then an idle timeout alone still lets an always-busy token live for weeks if a script
       replays it. Do you also want an absolute lifetime? I'd suggest 12 hours (one working day).
You:   Yes, 12 hours.
```

Decisions go straight into the ledger:

```bash
specmaker ledger idle-session-timeout --kind decision "Idle timeout is 30 minutes ... Absolute lifetime 12 hours."
```

`new` created the change's **decision record**,
`docs/design/decisions/idle-session-timeout.md`. When the shape is clear, the
agent fills its first five sections:

| Section | Holds |
|---|---|
| 1. Why | problem, users, goals, non-goals, success measures, constraints and assumptions |
| 2. Impact | which requirements, contracts and files change, which finished components need [rework](system-map.md#rework-when-a-design-changes-and-the-code-is-there-already), and what must keep working. **You confirm it first** |
| 3. Challenge | every goal, feature and requirement: what happens without it, what simpler option was checked, and whether it stays; `Contradictions:` |
| 4. Unknowns and risks | what is not known yet (`U1`, `U2`…), and what could go wrong |
| 5. Approach | the chosen approach, and the alternatives with why not |

**The impact comes first.** Before anything else is written, the agent shows you what the
change would touch, and puts your answer on record:

```bash
specmaker impact idle-session-timeout --confirm "Yes. Support knows that everyone signs in again."
```

If the design later touches more, `check` names it, section 2 is extended, and you confirm it again.
The tests of what must keep working have to pass in every sprint.

**Then a fresh reviewer, the challenger, argues against what you asked for:** does each goal need to
exist, and is there something simpler? You decide what is dropped and what stays; what you keep goes
into the ledger with your reason (`--kind kept`). For a risky idea, the agent offers more **lenses** (cost,
security, migration and so on).

Sections 6 to 8 stay empty until this is settled, and so does the folder for drafts of contracts: `check` refuses content there.
`specmaker check idle-session-timeout record` checks the rest.

You say "the approach looks right", and the agent runs:

```bash
specmaker phase idle-session-timeout propose
```

## Propose

```text
/specmaker the sections are settled: go on with the design
```

The agent works in this order:

1. **Section plan:** which pages and requirements change (here, modify `SESS-02`
    and add `SESS-03`), which decisions are open, and whether contracts are needed.
    You confirm the plan.
    **Unknowns, then probes:** before anything that depends on them, the agent
    completes the table in section 4 and recommends a class for each unknown:
    `resolve` (read or ask now), `probe` (a time-boxed experiment now, written to
    `probes/U<n>-<slug>.md`), `spike` (it needs real work: a small change of its own, [roadmap](roadmap.md)) or `assume`
    (with a tripwire). Probes run before the review and need no approval, so
    their answers shape the design while changing it is still an edit.
    `check <id> design` fails a row without a class or an answer, an answer that doesn't say where it comes from,
    an assumption without a tripwire, and a probe without an answered note. Details: `specmaker guide unknowns`; a replayed example:
    [the full walkthrough](../walkthrough-full.md).
2. **Decisions (section 6):** `D1`, `D2`… with why, who decided and the
    consequences. "Decided by" names a person, never an agent. One that is costly to reverse, here server-side records versus
    self-expiring tokens, compares at least two options and also gets a block under Key
    decisions in the master. You choose. For everything else the agent takes the first
    that fits: what the project uses, the standard library, a maintained tool, own code. A new
    dependency or service is listed with its **security check**: source, known weaknesses (CVEs), date of
    the last release, the alternatives it was compared with, licence, reach, pinned version. The agent
    recommends the one with the best security record that is well maintained. A permissive licence (MIT, BSD,
    Apache-2.0) comes first: `check` refuses any other until the table gives the reason ("because ...").
3. **Changes to the design (section 8):** the exact new text for the master, block
    by block, pausing for your go-ahead. This includes exact values (30 minutes,
    inclusive bounds) and reason codes. Every requirement has scenarios:

    ```markdown
    ## Page: notes-api/identity/session.md

    ## Requirements

    ### Requirement: [SESS-02] Session validity
    Change: modified

    The system SHALL accept a session token only until the user signs out or the session has
    been idle for 30 minutes, and every accepted request SHALL restart the idle period.

    #### Scenario: [SESS-02.3] Idle session expires
    - **GIVEN** a user whose last request was 30 minutes ago or more
    - **WHEN** a request arrives with their token
    - **THEN** it is rejected with 401 and reason `session_expired`
    ```

    Topics this change leaves alone (structure, data, interfaces, flows,
    cross-cutting, technology and deployment) get one line saying so, with the reason.

4. **Build plan (section 7):** the phases, the tests, contracts, rollout, and the
    File Boundary, the list of files the sprints may touch.
    Open ends are refused anywhere in the design: `TBD`, `to be decided`, `as needed`, `an appropriate library`. Whoever builds it would have
    to guess. A change that says "nobody will see a difference" (`skip_specs`) writes why: `No behaviour change: <why>`. You see that line when you sign.

5. **Self-consistency pass**, then `specmaker check idle-session-timeout design` and
    `specmaker phase idle-session-timeout accredit`.

Result: [the record](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/docs/design/decisions/idle-session-timeout.md)

## Accredit

```text
/specmaker have it reviewed
```

1. The agent runs `specmaker check idle-session-timeout design --prepare-review`. The script
    keeps this version of the design with its fingerprint, writes a list of
    everything the change alters, and names the reviewers:

    ```text
    round 1, version 9f0c…: 4 item(s) to mark
    list: specmaker/changes/idle-session-timeout/reviews/design-r1-changes.md
      reviewer consistency -> reviews/accredit-r1-consistency.md
      reviewer readiness -> reviews/accredit-r1-readiness.md
      reviewer security -> reviews/accredit-r1-security.md
    each gets exactly this prompt, with the name of its own file in reviews/instructions/:
      Read specmaker/changes/idle-session-timeout/reviews/instructions/design-r1-consistency.md and do exactly what it says.
    this is round 1 of 3
    ```

2. It tells you how many reviewers will run, asks you once for the whole review (in autopilot it doesn't ask), and spawns them. They are **fresh
    sessions**: they see only the files, the ledger and the charter, never your
    conversation; *comprehension* gets only the design files. The script writes the instructions of each one, so the author of the
    design doesn't decide what a reviewer is told. `ask` and `sign` check that nobody changed them.
3. Each reviewer reads the whole design and marks every item on the list as **same**,
    **stronger** or **weaker** (*comprehension* has no list). That way no requirement gets softer unnoticed, not even
    in the third round of fixes. One "weaker" stays open until the item is
    restored or you accept it by name.
4. The same command, run again, counts the findings, lists what isn't settled and says whether another
    round is due. The agent makes the clear fixes, and brings you everything else in one list (see
    [findings](reviews.md#handle-findings)). Any edit after a review gets reviewed again, for
    [three rounds at most](reviews.md#three-rounds-then-you-decide). After that you decide how to go on.

There is no verdict in this phase. When every finding is settled, the change moves
on, and you decide on the design and the plan together:

```bash
specmaker phase idle-session-timeout scrum
```

A wording fix in a design that is approved already needs one reviewer and one
signature, and no sprint runs again: `specmaker check <id> design --prepare-review --wording-only`,
then `specmaker ask <id> design --wording-only`.

Results: [`reviews/`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/),
[`ledger.md`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/ledger.md)

## Scrum

```text
/specmaker plan it: sprints are 2 days, capacity about 5 points
```

The agent turns the record's phases into stories. The epic is the roadmap milestone
([roadmap](roadmap.md)) and the feature is the change itself, so a backlog needs neither; a large
one may still group its stories under `## E1` and `### F1` headings. Each story
lists the scenario IDs it **covers** and the parts of the **design** it builds, and each task lists its **files**:

```markdown
#### S1 - As a team member, I want idle sessions to end, so that a token left on a shared laptop stops working
- **Covers**: SESS-02.1, SESS-02.2, SESS-02.3
- **Design**: D1, D3, SESS-02, notes-api/identity/session Data, notes-api/identity/session Flows and errors
- **Size**: M
- **Priority**: Must
- **Depends**: S3
- [ ] T1.1 Write failing tests for SESS-02.1, SESS-02.2, SESS-02.3 - files: tests/test_session.py - needs: none
- [ ] T1.2 Add `created_at`/`last_seen` ...; implement idle check ... - files: src/notes/session.py - needs: T1.1

## Sprint Plan

| Sprint | Goal | Stories | Points |
|---|---|---|---|
| 1 | Idle sessions expire; active ones keep working | S3, S1 | 4 |
| 2 | No session outlives 12 hours | S2 | 2 |
```

`specmaker check idle-session-timeout backlog` refuses a backlog that:

- isn't a complete tree: a story with no tasks, or an empty group
- has a story larger than L, a sprint over its capacity, or more sprints than
  the appetite
- leaves a scenario uncovered
- has a story without a `**Design**` line, or one that names something the design doesn't have
- after an amendment: has no story that names a part of the design that changed
- has a task without files
- has a story without a `**Depends**` line or a task without `needs:` (`none` is an answer)
- has a dependency cycle, or a dependency planned in a later sprint
- builds a component before the component it needs, when both are in this plan
- marks the design of a component as built, although no story changes a file of it
- gives a story a size that is too small for the number of files and contracts it touches
- plans a story with the priority `Won't`

**Sizes and limits.** A size is the human effort to review and verify a story,
not the time to write it. Each size has a number of points, so capacity can be
summed and trackers get the number they expect. A team that keeps points writes
`**Points**` instead of `**Size**`.

| Size | XS | S | M | L | XL |
|---|---|---|---|---|---|
| Review effort (a guide) | 2 hours | half a day | a day | two days | more |
| Points | 1 | 2 | 3 | 5 | 8 or 13: refused, split it |

| Limit | Default | Change it |
|---|---|---|
| Appetite: the most sprints a change is worth | 3 (full), 1 (lite) | `specmaker set <id> appetite 4`; signed again once the design is approved |
| Capacity of a sprint | 8 points; 5 on lite | `project.md` → `Sprint capacity`; a backlog may state less |
| Failed attempts at one problem | 3 | Fixed |
| Hours of work on one story | 6, without the time spent waiting for a person | Fixed |

The limits do not depend on how fast the agent writes. The appetite and the
capacity are starting points: adjust them from what your retros show. Points leave out the effort of writing
code, so if people write much of it, set a capacity that allows for that.

Details: `specmaker guide sizing`.

**One decision starts the build.** Nothing is built until you approve the design, the
complete plan and the appetite, all in one signature. The agent asks:

```bash
specmaker ask idle-session-timeout design
```

```text
To decide: the design and plan of idle-session-timeout
  new or changed: design, plan, appetite
  design file: record
  changes in notes-api/identity/session.md: modified SESS-02
  ...
  reviews: 2 round(s), 1 since the design was written, preset quick, 4 report(s) in the last one
  sprint 1: S3 (XS, 3 file(s)) Enabler: injectable UTC clock for the session store
  sprint 1: S1 (M, 2 file(s)) As a team member, I want idle sessions to end, ...
  sprint 2: S2 (S, 2 file(s)) As a security officer, I want every session to end ...
  appetite: at most 3 sprint(s)
waiting in specmaker/changes/idle-session-timeout/pending.json: a person runs `specmaker sign idle-session-timeout`
```

**Was code written before you approved the design?** Then `ask` stops and names the files. (Documentation, `.md` and `.rst`, is only listed.) The agent reverts them, or you accept them in your own
words: `--accept early-code:all "<your reason>"`.

`ask` repeats every check first and refuses while anything is open. Something you accept
although a check objects is named, with your reason:
`--accept weaker:SESS-02.1 "29 minutes is enough"`.

You answer in **your own terminal**:

```bash
specmaker sign idle-session-timeout
```

`sign` runs the checks once more, shows the same list, and asks: approve, reject or
cancel. On approve, touch your security key when it blinks. On reject, you say what is
wrong, the design or the plan, and why; the change goes back to that phase.

From then on the design is **locked**. An edit of the record, a probe note or a contract
draft stops the work until it is put back or the design is reopened on purpose (`amend`).
Ticking tasks doesn't count as a plan change. Adding, removing or editing stories, tasks
or the sprint plan does: `ask design` and `sign` again. That shows only what changed, and
no design review runs again.

Each decision is **committed on its own**, before any other work. `sign` prints the
command.

**Order.** In a sprint, stories are built by their needs, then priority, then their place in the plan;
`sprint-start` prints the order. `check` warns when two stories change the same file and neither
says that it comes second.

Result: [`backlog.md`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/backlog.md)

What your signature covers: [decisions and signatures](signing.md).

## Sprint

```text
/specmaker start sprint 1
```

```bash
specmaker sprint-start idle-session-timeout 1    # records where the code stood, and writes sprints/sprint-01.md
specmaker next idle-session-timeout              # the work packet of the first story
```

`sprint-start` refuses if code changed since the last signature that no approved
design lists. Work of teammates that is on main doesn't count.
Code written before its sprint is unplanned work:

```text
specmaker: this code was changed, and no signature covers it:
    src/session.py
  Revert it, or the user accepts it: `sprint-start idle-session-timeout 1 --accept early-code:all "<their words>"`
```

```mermaid
flowchart TD
  N["next: the work packet of a story"] --> T[Failing tests, then code] --> D["next --done"]
  D -- next story --> N
  D -- all built --> G["gates"]
  G -- something to correct --> T
  G -- pass --> V[Fresh verifier]
  V -- FAIL --> T
  V -- PASS --> K["ask sprint"] --> S{{You read the code and sign}}
```

For each story, the agent:

1. writes failing tests with the scenario IDs in their names
2. implements the code
3. runs the tests
4. reports the tasks: `specmaker next idle-session-timeout --done T3.1 T3.2`

The **work packet** holds the story, its tasks and scenarios, the text of the design it names and the files it
may change. `--done` ticks the tasks, logs them in `sprints/sprint-01.md` and prints what follows; the last
task closes the story and starts the clock of the next. It refuses while a file outside the story changed
without being recorded, a deviation is open, or the story is stopped. Tasks of a person are never ticked this way.

When the same problem has failed three times, or the agent has worked on a story
for six hours (time spent waiting for you does not count), it stops and asks you
instead of trying again (`specmaker attempt <id> S1 --failed "..."`; `gates` counts by itself). Answer with a
hint, a smaller story or a design change; it records your answer with
`--resume` and carries on.

It builds what the approved design names, with the same values, and nothing
else: no extra resource, setting, dependency or option. It changes only the
files the tasks name. If another file must change it asks you first, and
records a deviation (see [change requests](requests.md)).

Then it collects evidence:

```bash
specmaker gates idle-session-timeout 1
```

It runs the Quality Gates and reads which scenarios passed, writes the trace (scenario → story → result → test),
checks the sprint and then writes the verifier's instructions. It stops at the first thing to correct, so no
verifier looks at a sprint that isn't ready.

A **fresh-context verifier** compares the record with the diff and
the tests, in both directions: is everything the design fixes built with the
same values, and does the design ask for everything that was built? It writes
`reviews/sprint-01-verification.md`, ending with `Verdict: PASS`, and names the code it looked at
(`- Code: <fingerprint>`, printed by `gates`). Code that changes afterwards needs new gates and
a new report.

If the report names a Blocker or a Major, the agent fixes the code and runs `gates` again. That counts as a failed attempt,
and the next verifier also checks whether the earlier findings are fixed. **After three failed attempts the sprint stops**,
and the agent asks you how to go on. Once the report is clean, or you accept what is left, the agent asks:

```bash
specmaker ask idle-session-timeout sprint 1
```

```text
To decide: sprint 1 of idle-session-timeout
  stories: S3, S1
  changed files: 3
  a person reads the code of S1 (M): git diff 34a5171959... -- src/notes/session.py tests/test_session.py
```

**Read the code of every M and L story before you sign**, with the `git diff` command
that `ask` prints. `sign` asks for each one whether you did, and without a yes it can't be
approved. For XS and S stories the evidence is enough.

`ask` refuses if:

- a task is open, or a deviation is unresolved
- the sprint file still has an empty field: TL;DR, scenarios verified by hand, known issues, demo
- a gate failed, or the code changed since the gates or the verifier ran
- the verifier said FAIL, or its report has no Design conformance table
- the design was edited, or a file outside the plan changed without being recorded
- any test failed
- a file changed in a component whose needs aren't complete, also if no task names that file
- the verifier's report has no row for a scenario or a part of the design that the sprint builds

and until you accept it by name, with your reason, also if:

| Open | Accept it with |
|---|---|
| a covered scenario whose test is missing or was skipped | `--accept gap:SESS-02.3 "checked by hand on ..."` |
| a Major finding of the verifier | `--accept finding:G1 "..."` |
| a finished story none of whose files changed, or that builds a design and changed nothing there | `--accept unchanged:S2 "..."` |
| `project.md` names no gate `security` | `--accept security:no-gate "..."` |
| a new line in the ignore file of your scanner | `--accept security:".trivyignore: CVE-2026-1234" "..."` |

`sign` shows all of that, every deviation, and new lines in the ignore files of scanners. It
becomes part of what you sign. If you **reject**, say whether the code or the design is wrong. The
sprint stays active: the code is corrected and checked again, or the design is reopened with
one `amend`.

Results: [`sprints/`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/sprints/),
[`sprint-01-gates.json`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/sprint-01-gates.json),
[`approvals/`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/approvals/),
[`sprint-01-trace.md`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/sprint-01-trace.md)

## Retro

```text
/specmaker close it with a retro
```

The agent:

1. runs `specmaker phase idle-session-timeout retro`, which writes `retro.md` with the facts filled in (points, appetite, stops,
    review findings, deviations, gate failures)
2. asks what helped and what hurt, and fills in the rest; `archive` refuses empty fields
3. proposes exact `project.md` rule edits for you to accept
4. archives the change:

```bash
specmaker archive idle-session-timeout --dry-run
# added    index.md: Time
# added    index.md: Sessions live on the server
# modified notes-api/identity/session.md: Requirement: [SESS-02] Session validity
# added    notes-api/identity/session.md: Requirement: [SESS-03] Absolute session lifetime
# modified notes-api/identity/session.md: Session
# modified notes-api/identity/session.md: SessionStore
# added    notes-api/identity/session.md: Validating a token
# dry run: nothing written
specmaker archive idle-session-timeout
```

The text itself has been in the master since you signed the design, each block with the line "Signed, and not built yet". Archive lists
the blocks that count as built now, and replaces that line with "Last changed by". It refuses if the signed text isn't there word for word any more.
The record's header says Built, and the change folder moves to
`specmaker/archive/2026-11-13-idle-session-timeout/`.

Result: [`retro.md`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/retro.md)

## Tasks for a person

Some tasks need a person: creating a vendor account, rotating a credential, or a
manual accessibility check. Mark them in the backlog:

```markdown
- [ ] T4.3 Create the SSO app registration in the IdP console - files: docs/sso-setup.md - owner: human
```

The agent never ticks these. It asks you to do the task and tick it.

## Resume after a break

Everything lives in files, so a fresh session can pick up where the last one
stopped:

```text
/specmaker where are we?
```

```bash
specmaker status
# idle-session-timeout - Idle session timeout
#   track full, phase SPRINT, decisions: signed
#   artifacts: record, backlog.md, retro.md (missing), 2 requirement(s), 3 decision(s), 10 review(s)
#   design: approved by Alex Chen at 2026-11-06T... (approvals/001-design.json)
#   backlog: 2/3 stories, 4/6 tasks, 2 sprint(s) planned
#   appetite: at most 3 sprint(s), 5 points each
#   sprint 1: signed-off by Alex Chen
#   sprint 2: active
#   next: Build S2 of sprint 2; ...
```

`specmaker next idle-session-timeout` adds the guide for that step, and in a sprint the work packet. `specmaker status` without an ID
lists all changes. The agent also reads `ledger.md`, so it knows what was decided. A half-written
record keeps its open questions in section 4, and the next session starts from
those.

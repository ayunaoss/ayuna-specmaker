# Walkthrough: a lite change

One Monday at Acme Notes: three requests, and each takes a different track. The lite one is followed from the request to
the archive.

```mermaid
flowchart LR
  R1["README lacks<br/>a hint"] --> S[Skip] --> D1([done])
  R2["rename an<br/>error code"] --> L[Lite] --> G{{"yes" in chat}} --> SP[sprint] --> SI{{Alex signs}} --> D2([archived])
  R3["share notes"] --> F[Full] --> D3([goes on in the<br/>full walkthrough])
```

Before any work starts, specmaker asks how much process the request deserves.
There are three answers:

| Track | For | Signals |
|---|---|---|
| **Skip** | Just do it, with no change folder | A typo, an obvious small fix, a dependency bump, no behaviour change |
| **Lite** | A short change: `new <id> --track lite` | One capability, one sprint of at most 5 points, no new infrastructure, a clear design |
| **Full** | All six phases: `new <id> --track full` | A new capability or system, data or infrastructure decisions, real uncertainty |

The agent recommends one in a sentence or two, and you can overrule it.
Process that doesn't fit the change is the main reason teams give up on a
spec-driven workflow.

There is one hard rule. **If a request changes behaviour the master design
describes, it is not a skip**, however small the edit. The master changes only
through a change, so it stays the source of truth.

This walkthrough follows one Monday at Acme Notes, the project from
[the session timeout story](use-cases/session-timeout.md), after its idle-timeout change was
archived. Three requests arrive, and each takes a different track. Every
command output comes from a real run on a copy of
[`examples/acme-notes`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes), trimmed where marked `...`,
and the test suite replays that run. The recording ran with `Human gates: unsigned`, so that it needed
nobody; in practice Alex signs.

## What each track runs

| | Skip | Lite | Full |
|---|---|---|---|
| Change folder | none | yes | yes |
| First phase | - | propose | ideate |
| Decision record | - | the same eight sections, short: problem, goals, non-goals, approach in a sentence or two, tests, file boundary | eight sections with all their fields; 1 to 5 are settled first |
| Unknowns register (resolve, probe, spike, assume) | - | `none` with the reason, or the table; no spikes | the table, or why there are none; probes answered before the approval |
| Changes to the master, requirements with IDs | - (it may not change described behaviour) | yes; structure and interfaces are answered, other topics when they change | yes; all six topics are answered |
| Decisions | - | what, why and who decided; `none` with the reason | also consequences and what they supersede |
| Fresh reviewers of the design | - | consistency and readiness | the project's preset: 2, 5 or 7 |
| `security` reviewer | - | for a new dependency or service | also when login, secrets, personal data or payments are touched |
| Backlog | - | a flat list of stories | stories, grouped only when there are many |
| Appetite (the most sprints it is worth) | - | 1 | 3 by default |
| Go-ahead for the design and the plan | - | the user says yes in chat, and the script records the words | a signature |
| Every task names its files | - | yes | yes |
| Gates, test evidence, trace and a fresh verifier for each sprint | - | yes | yes |
| Signatures | none | **1**, after the sprint; it covers the design too | **1**, and one for each sprint |
| Retro | - | short form | full form |
| Archive updates the master | - | yes | yes |

**Lite has limits, and the script checks them.** It refuses the go-ahead, and names
`set <id> track full`, when the change:

- needs more than one sprint of 5 points, or a spike
- has a decision that is costly to reverse
- changes a contract, or removes a requirement
- touches login, secrets, personal data or payments

What the design alone shows is refused earlier, by `check <id> design`, before any review.

---

## Monday, 9:00: three requests

> **Sam (support):** The README doesn't say how to run the tests.
>
> **Priya (mobile):** Can you rename the idle-timeout error from `session_expired` to
> `session_idle_timeout`? The app can't tell an idle sign-out from the 12-hour one.
> It's a one-line change.
>
> **Dana (product):** Customers want to share notes with teammates.
>
> **Agent:** The README is a **skip**: no behaviour changes. The rename looks like a skip,
> but let me check the design first. Sharing is **full**: a new capability with a data model,
> permissions and open questions.

## 1. Skip: the README

```text
$ specmaker status
no active changes. Start one with `specmaker new <id>`.
```

The agent adds the test command to `README.md` and commits it. No change
folder, no review, no signature. A README describes no behaviour, so no page
of the master can be wrong afterwards.

## 2. Looks like a skip, is lite: the reason code

Before calling the rename a skip, the agent reads the requirement:

```text
$ specmaker design SESS-02
# areas/identity/session.md

### Requirement: [SESS-02] Session validity
...
#### Scenario: [SESS-02.3] Idle session expires
- **GIVEN** a user whose last request was 30 minutes ago or more
- **WHEN** a request arrives with their token
- **THEN** it is rejected with 401 and reason `session_expired`
- **AND** the token is rejected with `session_invalid` from then on
```

> **Agent:** SESS-02.3 names `session_expired`. Renaming it changes described behaviour,
> and the mobile app depends on it, so this is not a skip. I recommend **lite**: one
> capability, one line of code, a clear design. Start `idle-reason-code`?
>
> **Alex:** Yes.

```text
$ specmaker new idle-reason-code --track lite
created specmaker/changes/idle-reason-code/ (track=lite, phase=propose)
record: docs/design/decisions/idle-reason-code.md
...
```

A lite change has no ideate phase. It starts at propose, with a short record. The
impact comes first: the change touches SESS-02, two files and the mobile app, which
ships the new value in the same release, and SESS-03.1 must keep working. Alex
confirms that before the agent designs anything. Then the rest follows: a small table
that says why each requirement is needed, and section 8, which has SESS-02 marked `Change: modified`, with the new
reason in SESS-02.3. The design check names what is missing:

```text
$ specmaker check idle-reason-code design
== design: FAIL (1 error(s), 0 warning(s))
  ERROR   record: section 8 doesn't answer 'interfaces': add a block, or the line '- Interfaces: N/A: <reason>' before the first page
```

The page's `SessionStore` block lists the reasons, and its flow "Validating a
token" names them too. The agent adds both blocks with the new value.

```text
$ specmaker check idle-reason-code design
== design: PASS (0 error(s), 0 warning(s))
```

Two fresh reviewers read the design. The script names them, and lists what the
change alters in the master, so that nothing gets weaker unnoticed:

```text
$ specmaker check idle-reason-code design --prepare-review
== design: PASS (0 error(s), 0 warning(s))
round 1, version 2496742554a2afc6: 3 item(s) to mark
list: specmaker/changes/idle-reason-code/reviews/design-r1-changes.md
  reviewer consistency -> reviews/accredit-r1-consistency.md
  reviewer readiness -> reviews/accredit-r1-readiness.md
each gets exactly this prompt, with the name of its own file in reviews/instructions/:
  Read specmaker/changes/idle-reason-code/reviews/instructions/design-r1-consistency.md and do exactly what it says.
```

The script writes one instruction file for each reviewer, so the agent that wrote the design can't
colour what they are asked. Each reviewer marks every item on the list as same, stronger or weaker. One
"weaker" would hold the change until the item is restored or Alex accepts it by name.

The backlog is a flat list of stories. Its first
draft covered only SESS-02.3, the scenario that changed:

```text
$ specmaker check idle-reason-code backlog
== backlog: FAIL (2 error(s), 0 warning(s))
  ERROR   backlog.md: scenario SESS-02.1 (Active session continues) of [SESS-02] is not covered by any story
  ERROR   backlog.md: scenario SESS-02.2 (Sign-out invalidates the token) of [SESS-02] is not covered by any story
```

A modified requirement replaces the whole requirement, so every one of its
scenarios must still be proven, on the lite track too. The story now covers
SESS-02.1, SESS-02.2 and SESS-02.3; their tests already exist.

> **Agent:** The design and the plan are ready, and both reviewers passed them: one story, two
> files, one sprint. Shall I build it?
>
> **Alex:** Yes, both look right. Build it.

On lite, that answer is the go-ahead. The script checks everything again, locks the
design, and puts Alex's words into the ledger:

```text
$ specmaker phase idle-reason-code sprint --agreed "Yes, both look right. Build it."
== gate scrum -> sprint: PASS (0 error(s), 0 warning(s))
agreed in chat, not signed (L-002): the signature after the sprint confirms it
idle-reason-code: phase scrum -> sprint
next: Start sprint 1: `sprint-start idle-reason-code 1`.
```

## 3. A skip while a change is in flight

Before the sprint starts, someone fixes a misleading comment in
`src/notes/clock.py` and commits it. That's a skip, but the next
`sprint-start` refuses:

```text
$ specmaker sprint-start idle-reason-code 1
specmaker: this code was changed, and no signature covers it:
    src/notes/clock.py
  Revert it, or the user accepts it: `sprint-start idle-reason-code 1 --accept early-code:all "<their words>"`
```

specmaker can't tell a harmless comment from code written ahead of an approved
plan, so the user decides. Alex looks at the diff and accepts it, with the
reason on record:

```text
$ specmaker sprint-start idle-reason-code 1 --accept early-code:all "a comment in clock.py, no change of behaviour"
idle-reason-code: sprint 1 active with S1
...
```

The same check runs at every `sprint-start`: code that changed since the last
signature, and that no design covers, needs a word from the user. Alex will see the
file again when signing. A skip fix lands most smoothly while no change is waiting
for its next sprint, or on a branch of its own. Otherwise, expect this question.

## 4. The lite change finishes like any other

`next` printed the story, its tasks, the scenarios, the text of the design it builds and the files
it may change. The sprint is one line of code and one test assertion. The agent reports it, and the
script ticks the tasks and logs them:

```text
$ specmaker next idle-reason-code --brief --done T1.1 T1.2
T1.1, T1.2 done, noted in sprints/sprint-01.md
S1 is built
...
```

Then the evidence counts as much as on the full track:

```text
$ specmaker gates idle-reason-code 1
--> unit tests: PYTHONPATH=src python3 -m pytest -q --junitxml=build/tests.xml tests
    PASS
--> byte-compile: python3 -m compileall -q src
    PASS
--> security: trivy fs --exit-code 1 .
    PASS
PASS - recorded in reviews/sprint-01-gates.json
Code: 310589821d4516e6
trace: reviews/sprint-01-trace.md
== sprint 1: PASS (0 error(s), 0 warning(s))
verifier: one new reviewer -> reviews/sprint-01-verification.md, with exactly this prompt:
  Read specmaker/changes/idle-reason-code/reviews/instructions/sprint-01-verification.md and do exactly what it says.
```

That one command ran the gates, traced the scenarios, checked the sprint and wrote the
instructions of the verifier. A fresh verifier follows them and compares the code with the design. Its report names the code it
looked at, so a later edit needs a new report. Then the agent asks, and Alex signs
**once**, for the design and the sprint together:

```text
$ specmaker ask idle-reason-code sprint 1
== ask sprint: PASS (0 error(s), 0 warning(s))
To decide: sprint 1 of idle-reason-code, and with it the design
  agreed in chat on 2026-12-28, and nobody signed it yet
...
  changes in areas/identity/session.md: modified SESS-02
...
  changed files: 2
  code that was there before this sprint: src/notes/clock.py
...

$ specmaker sign idle-reason-code --approve --by Alex
...
sprint 1 of idle-reason-code, and with it the design: approved by Alex
1 design file(s) are locked; a later edit needs `amend`
...

$ specmaker archive idle-reason-code
modified areas/identity/session.md: Requirement: [SESS-02] Session validity
modified areas/identity/session.md: SessionStore
modified areas/identity/session.md: Validating a token
archived to specmaker/archive/2026-12-01-idle-reason-code
```

The page now says `session_idle_timeout`, so the design and the code
agree again. A skip would have left the page stating a reason the code no
longer sends.

## 5. Full: sharing notes

Sharing adds a capability, a data model (who may read which note) and
permission questions nobody has answered yet. That is the full track:

```text
$ specmaker new share-notes --track full
created specmaker/changes/share-notes/ (track=full, phase=ideate)
record: docs/design/decisions/share-notes.md
...

$ specmaker status share-notes
# share-notes - Share notes
...
  next: Settle the impact (section 2) with the user first: `impact share-notes`, then `impact share-notes --confirm "<their words>"`.
```

It starts with the ideate conversation: the problem, the impact, and once Alex has
confirmed that, the rest of sections 1 to 5. The gate holds until each has an answer,
and a fresh reviewer, the challenger, has argued against what was asked for:

```text
$ specmaker check share-notes record
== record: FAIL (12 error(s), 0 warning(s))
  ERROR   record: the user hasn't confirmed the impact (section 2): settle section 2 with them, then `impact share-notes --confirm "<the user's words>"`
  ERROR   record: '### Problem' in section 1 (Why) is empty; if it doesn't apply, write 'none' with the reason
...
  ERROR   record: section 2 (Impact) is empty; if nothing applies, write 'none' with the reason
...
```

On either track, a story too large for one person to review safely is refused.
The agent's first draft puts all of sharing into one story:

```text
$ specmaker check share-notes backlog
== backlog: FAIL (2 error(s), 0 warning(s))
  ERROR   backlog.md:5 S1: XL (8 points) is too large to review safely: split the story
...
```

Before the first sprint, Alex signs the design and the plan together.
[The full walkthrough](walkthrough-full.md) follows this change to the
archive: a probe answered before the approval, a spike as a small change of its own, and one
unknown nobody listed. [The session timeout story](use-cases/session-timeout.md) tells an earlier
full-track change from start to end.

## 6. Started on the wrong track

A track can change until the design is approved. Here, a change started as
lite turns out to need the full track:

```text
$ specmaker new note-templates --track lite
created specmaker/changes/note-templates/ (track=lite, phase=propose)
...

$ specmaker set note-templates track full
appetite: now 3 sprint(s), the full track's default; `set note-templates appetite <sprints>` changes it
note-templates: phase propose -> ideate, because the full track opens with sections 1 to 5
note-templates: track = full

$ specmaker status note-templates
# note-templates - Note templates
  track full, phase IDEATE, decisions: unsigned
...
  next: Settle the impact (section 2) with the user first: `impact note-templates`, then `impact note-templates --confirm "<their words>"`.
```

The phase follows the track. The full track opens with the ideate
conversation, so the change goes back to ideate. What its record says already
stays, and is reviewed again. A change that finished ideate before stays in
propose. Going the other way, a full
change still in ideate moves to propose, because the lite track has no ideate
phase. Once the design is approved or agreed, the track is fixed; `amend` reopens
the design first.

## Choosing, in short

- **Check the master before calling anything a skip.** `specmaker design <ID>`
  shows the requirement in one command. If the request contradicts it, it's
  lite at least.
- **Lite is lighter in design, not in evidence.** It drops the ideate phase and one
  signature. It keeps IDs, fresh reviewers, gates, test evidence, a verifier and a
  person who signs the result.
- **A modified requirement brings all its scenarios.** The backlog proves the
  whole requirement again, not only the scenario that changed.
- **Full is for uncertainty.** New capabilities, data, permissions and
  infrastructure get the conversation, the full record and the wider review.
- **Skip fixes and running changes meet at `sprint-start`.** Code that changed
  since the last signature needs the user's word (`--accept early-code:all`), or a
  revert.

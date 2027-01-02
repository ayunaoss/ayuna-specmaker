# Walkthrough: a small change

One Monday at Acme Notes, a small company with a notes app. Three requests arrive, and each needs a different amount
of care. You watch one of them, a small change, from the request to the end.

```mermaid
flowchart LR
  R1["README lacks<br/>a hint"] --> S[<b>Skip</b><br/>just do it] --> D1([done])
  R2["rename an<br/>error code"] --> L[<b>Lite</b><br/>a little process] --> G{{"yes" in chat}} --> SP[build and check] --> SI{{Alex signs}} --> D2([done])
  R3["share notes"] --> F[<b>Full</b><br/>all the care] --> D3([goes on in the<br/>full walkthrough])
```

**How to read this page**

- **Alex** is the tech lead, the person who decides. You would be in Alex's place.
- The **agent** is Alex's coding agent. It types nearly all the commands you see here. Alex only talks, and signs.
- Grey blocks that start with `$ specmaker` show a command and its real answer. `...` means that lines were left out.
  You don't need to understand every line; the text says what matters.
- A word is new to you? See [Words](words.md). Haven't installed specmaker? Start with [your first change](first-change.md).

**How much process?** Specmaker always asks this first:

| Track | For | What it costs you |
|---|---|---|
| **Skip** | A typo, an obvious small fix, an updated library: nothing behaves differently | Nothing |
| **Lite** | A small, clear change, built in one go | A few answers, a yes in chat, one signature |
| **Full** | Something new, risky or uncertain | A real conversation, a signature for the design, and one for each sprint |

The agent recommends one, and you can overrule it. Two rules are fixed. Lite is refused for a change that is too large or too
risky for it (section 6 lists when). And **if a request changes behaviour that the
design describes, it is not a skip**, however small the edit. Otherwise the design would soon be wrong.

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

First the agent looks whether other work is going on. There is none:

```text
$ specmaker status
no active changes. Start one with `specmaker new <id>`.
```

The agent adds the test command to `README.md` and commits it. No change
folder, no review, no signature. A README describes no behaviour, so no page
of the master can be wrong afterwards.

## 2. Looks like a skip, is lite: the reason code

It is one line of code, so why not just do it? Before it says so, the agent reads what the design says about sessions.
The rule has the ID SESS-02, and each of its examples, the *scenarios*, has a number:

```text
$ specmaker design SESS-02
# notes-api/identity/session.md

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

The agent starts the change. That creates a folder for its files, and a *record*, the page that will say what changes
and why:

```text
$ specmaker new idle-reason-code --track lite
created specmaker/changes/idle-reason-code/ (track=lite, phase=propose)
record: docs/design/decisions/idle-reason-code.md
...
```

**First, the impact:** what does this touch, and what must keep working? Here it is SESS-02, two files, and the mobile app, which
ships the new name in the same release. The 12-hour limit, SESS-03.1, must keep working. Alex
confirms that before the agent designs anything.

**Does it touch the login?** Each record answers that. Here Alex and the agent answer *no*: only the name of an error changes, and
not who may sign in or for how long. An agent may see that more strictly and answer *yes*. Then the change needs the full track,
which costs more questions and loses nothing.

**Then, the exact change.** The agent writes the new text of SESS-02 into section 8 of the record. This text will replace
the old one, word for word. A check looks whether everything is answered, and something is missing:

```text
$ specmaker check idle-reason-code design
== design: FAIL (1 error(s), 0 warning(s))
  ERROR   record: section 8 doesn't answer 'interfaces': add a block, or the line '- Interfaces: N/A: <reason>' before the first page
```

A useful catch: the old name also stands in two other places of the design, the interface `SessionStore` and the flow
"Validating a token". The agent adds both with the new name, and the check passes:

```text
$ specmaker check idle-reason-code design
== design: PASS (0 error(s), 0 warning(s))
```

**Fresh eyes.** Two reviewers now read the design. They are new agents that know nothing of the conversation, so they notice
what the text leaves out. This command prepares their work, with a list of everything that changes:

```text
$ specmaker check idle-reason-code design --prepare-review
== design: PASS (0 error(s), 0 warning(s))
round 1, version 2496742554a2afc6: 3 item(s) to mark
list: specmaker/changes/idle-reason-code/reviews/design-r1-changes.md
  reviewer consistency -> reviews/accredit-r1-consistency.md
  reviewer readiness -> reviews/accredit-r1-readiness.md
each gets exactly this prompt, with the name of its own file in reviews/instructions/:
  Read specmaker/changes/idle-reason-code/reviews/instructions/design-r1-consistency.md and do exactly what it says.
this is round 1 of 3
```

The command writes the instructions for each reviewer, not the agent, so the author can't influence its own
review. Each reviewer marks every item on the list as same, stronger or weaker. One
"weaker" would hold the change until the item is restored or Alex accepts it by name.

**The plan.** The agent lists the building steps, called *stories*, in `backlog.md`. Its first draft covers only the
example that changed, SESS-02.3:

```text
$ specmaker check idle-reason-code backlog
== backlog: FAIL (2 error(s), 0 warning(s))
  ERROR   backlog.md: scenario SESS-02.1 (Active session continues) of [SESS-02] is not covered by any story
  ERROR   backlog.md: scenario SESS-02.2 (Sign-out invalidates the token) of [SESS-02] is not covered by any story
```

SESS-02 as a whole gets new text, so all three of its examples must still be proven. Otherwise a small edit could
quietly break one of the others. The story now covers all three; their tests exist already.

Now Alex is asked:

> **Agent:** The design and the plan are ready, and both reviewers passed them: one story, two
> files, one sprint. Shall I build it?
>
> **Alex:** Yes, both look right. Build it.

For a small change, this yes is enough to start. The command checks everything again and *locks* the design, so that nobody
changes it unnoticed. It keeps Alex's words in the *ledger*, the diary of the change:

```text
$ specmaker phase idle-reason-code sprint --agreed "Yes, both look right. Build it."
== gate scrum -> sprint: PASS (0 error(s), 0 warning(s))
agreed in chat, not signed (L-002): the signature after the sprint confirms it
idle-reason-code: phase scrum -> sprint
next: Start sprint 1: `sprint-start idle-reason-code 1`.
```

## 3. An interruption

Before the building starts, someone fixes a misleading comment in
`src/notes/clock.py` and commits it. It is harmless, but the change now refuses to go on:

```text
$ specmaker sprint-start idle-reason-code 1
specmaker: this code was changed, and no signature covers it:
    src/notes/clock.py
  Revert it, or the user accepts it: `sprint-start idle-reason-code 1 --accept early-code:all "<their words>"`
```

**Why so strict?** A program can't tell a harmless comment from code that an agent wrote without asking. So a person
decides. Alex looks at the diff and accepts it, with the
reason on record:

```text
$ specmaker sprint-start idle-reason-code 1 --accept early-code:all "a comment in clock.py, no change of behaviour"
idle-reason-code: sprint 1 active with S1
...
```

Alex will see that file again when signing. To avoid the question, make small fixes on a branch of their own, or
while no other change is waiting to be built.

## 4. Build it, check it, sign it

**Build.** The agent gets exactly what it needs for this step: the task, the text of the design, and the files it may change. It
is one line of code and one line in a test. It reports that both tasks are done:

```text
$ specmaker next idle-reason-code --brief --done T1.1 T1.2
T1.1, T1.2 done, noted in sprints/sprint-01.md
S1 is built
...
```

**Check.** "Done" is a claim, so now comes the proof. One command runs the project's *quality gates*, here the tests, a
compile check and a security scan:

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

It also looked up in the test results that all three examples passed. One more fresh agent, the *verifier*,
now compares the code with the design. If the code is edited after that, it must look again.

**Sign.** The agent leaves the question with `ask`. Alex answers it **once**, for the design and the code together. (This
recording ran without signatures, so that it needed nobody. In practice Alex types `specmaker sign idle-reason-code` in a
terminal, reads the same list, chooses *approve* and enters the passphrase.)

```text
$ specmaker ask idle-reason-code sprint 1
== ask sprint: PASS (0 error(s), 0 warning(s))
To decide: sprint 1 of idle-reason-code, and with it the design
  agreed in chat on 2026-12-01, and nobody signed it yet. The words that were written down (L-002): Yes, both look right. Build it.
...
  changes in notes-api/identity/session.md: modified SESS-02
...
  changed files: 2
  code that was there before this sprint: src/notes/clock.py
...

$ specmaker sign idle-reason-code --approve --by Alex
...
sprint 1 of idle-reason-code, and with it the design: approved by Alex
1 design file(s) are locked; a later edit needs `amend`
docs/design/ shows this design now, with what isn't built yet: 5 file(s)
...

$ specmaker archive idle-reason-code
modified notes-api/identity/session.md: Requirement: [SESS-02] Session validity
modified notes-api/identity/session.md: SessionStore
modified notes-api/identity/session.md: Validating a token
archived to specmaker/archive/2026-12-01-idle-reason-code
```

Between the two, the agent saved the decision in Git, noted one lesson in a short *retro*, and showed Alex which parts of the
design would count as built. Alex said yes to that. The signature had put the new text into the design, and `archive` marked it as built. The page and the code now both say `session_idle_timeout`.
Had this been done as a skip, the design would still name an error that the app never sends.

**What Alex did in total:** confirmed the impact, said yes three times (start, build, archive), accepted one harmless file, and signed
once.

## 5. Full: sharing notes

Sharing notes is new, and nobody has answered yet who may read what. That deserves the full track:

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

It starts with a conversation: what is the problem, whom does it touch, what could go wrong? The check lists what is
still open. Twelve errors look like a lot, but they are only the empty parts of a new form:

```text
$ specmaker check share-notes record
== record: FAIL (12 error(s), 0 warning(s))
  ERROR   record: the user hasn't confirmed the impact (section 2): settle section 2 with them, then `impact share-notes --confirm "<the user's words>"`
  ERROR   record: '### Problem' in section 1 (Why) is empty; if it doesn't apply, write 'none' with the reason
...
  ERROR   record: section 2 (Impact) is empty; if nothing applies, write 'none' with the reason
...
```

Steps that are too large for a person to review are refused, on every track. Here the agent's first draft puts all of
sharing into one story:

```text
$ specmaker check share-notes backlog
== backlog: FAIL (2 error(s), 0 warning(s))
  ERROR   backlog.md:5 S1: XL (8 points) is too large to review safely: split the story
...
```

How it goes on: [the full walkthrough](walkthrough-full.md). [The session timeout story](use-cases/session-timeout.md) tells an earlier
full-track change from start to end.

## 6. Started on the wrong track

No harm done: until you approve the design or say yes to building it, the track can change. After that, the agent has to reopen
the design first (`amend`). Here, something that looked small turns out to be
larger:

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

The change goes back to the conversation that the full track starts with. What was written already stays, and is reviewed again. You don't have to
notice this yourself: if a change is too large or too risky for lite, the check refuses it and says so. That is the case when it

- needs more than one sprint of 5 points, or a spike
- has a decision that is costly to reverse
- changes a contract, or removes a requirement
- touches login, secrets, personal data or payments

Exactly what each track runs, side by side: [tracks](reference/tracks.md#what-each-track-runs).

## What to remember

- **Small doesn't mean unimportant.** If the design describes it, it is at least lite. `specmaker design <ID>` shows what
  the design says.
- **Lite saves talk, not proof.** Reviewers, tests, the verifier and your signature stay.
- **When in doubt, let the agent recommend,** and ask it why.

Next: [a larger change with open questions](walkthrough-full.md), or [use cases](use-cases/index.md) to find one like yours.

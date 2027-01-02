# Walkthrough: a larger change with open questions

Customers of Acme Notes want to share notes with teammates. That is new, it touches security, and several things about it
are unknown. You watch how the team finds the answers **before** building, and what happens when one surprise comes late
anyway.

**Read first:** [the lite walkthrough](walkthrough-lite.md). It is shorter and explains the basic steps, which are not repeated here.

**How to read this page**

- **Alex** decides. **Dana** speaks for the customers, **Priya** owns the mobile apps, **Kim** is from the web team. The
  **agent** types nearly all the commands.
- Every block that starts with `$ specmaker` is a real command with its real answer; `...` means lines were left out. Skim
  them, and read the text between them.
- The recording ran without signatures (`--approve --by Alex`), so that it needed nobody. In practice Alex runs `specmaker sign
  share-notes` in a terminal and enters a passphrase.
- For words, see [Words](words.md).

```mermaid
flowchart TD
  ID[ideate: 4 unknowns listed] --> PR[propose]
  PR --> U1[U1: read<br/>the code]
  PR --> U2[U2: probe,<br/>20 minutes]
  PR --> U3[U3: spike,<br/>2 hours, signed]
  PR --> U4[U4: assume,<br/>with a tripwire]
  U1 & U2 & U3 & U4 --> RV[review and plan] --> S1{{Alex signs}} --> SP[sprint 1]
  SP -- "an unknown nobody listed" --> CR{{CR-001: Alex decides to amend}} --> S2{{Alex signs the new design}}
  S2 --> SP2[sprint 1, run 2] --> S3{{Alex signs}} --> AR([archived])
```

## Why look for unknowns early?

Because the same answer gets more expensive the later it comes:

| When you find out | What it costs |
|---|---|
| While talking about the idea | You edit a draft |
| By a quick experiment before the approval | An hour of the agent's time |
| By a small investigation of its own, before the approval | A few hours |
| After code was built on a wrong guess | The design is changed, reviewed and approved again, and the finished sprints that depend on it run again |

So specmaker asks early: **what are we guessing?**

## 1. Ideate: write the guesses down

While they talk about the idea, the agent and Alex collect four open questions, U1 to U4. The agent writes them into a
table in the record, and gives each a *class*, which says how to get the answer:

```markdown
| ID | Unknown | Affects | Class | Answer, assumption or tripwire |
|---|---|---|---|---|
| U1 | Can a share link reuse the session token machinery? | G1 | resolve | |
| U2 | Does signing out end all of a user's sessions, or one? | G2 | probe | |
| U3 | Does the token survive the mobile apps' in-app browser? | G1 | spike | |
| U4 | Do teammates share links only inside the workspace? | NG2 | assume | |
```

| Class | Meaning | Here |
|---|---|---|
| **resolve** | Somebody or some file knows it already: ask or read | U1 |
| **probe** | A quick experiment of about an hour can answer it | U2 |
| **spike** | It needs real work, so it becomes a small change of its own | U3 needs real phones, and Priya |
| **assume** | We guess, because being wrong would be cheap. We note a *tripwire*: the sign that shows we were wrong | U4 |

Before the agent shapes any of this, Alex confirms the impact: no existing page or file
changes. But `notes-api`, the one component of this project, is finished, and it gets something new to do. The agent writes
that into a small table, the **rework table**: it lists every finished component that a new design touches, and what happens to it. The dot is its folder, here the whole repository.

```markdown
| Component | Implementation | Because | Outcome | What, or why not |
|---|---|---|---|---|
| notes-api | . | it gets share links | rework | in this change, a new module |
```

The answers themselves can wait for the next phase, so the check only warns:

```text
$ specmaker new share-notes --track full
created specmaker/changes/share-notes/ (track=full, phase=ideate)
record: docs/design/decisions/share-notes.md
...

$ specmaker impact share-notes --confirm "Yes, that is all it touches."
L-002: the user confirmed section 2; if it changes, it is confirmed again

$ specmaker check share-notes record
== record: PASS (0 error(s), 4 warning(s))
  WARN    record unknown U1: no answer yet: settle it before accreditation (the answer)
  WARN    record unknown U2: no answer yet: settle it before accreditation (the answer the probe found)
...
```

The phase ends with the **challenger**, a fresh agent whose job is to argue against every goal.
"Why must the owner withdraw a link, if links could expire?" Dana wants it at once, so
it stays, with that reason on record.

## 2. Propose: answer what can be answered now

The answers come **first**, because the design depends on them.

**U1: just read the code.** The agent reads `src/notes/session.py`: `validate` returns a
user id and refreshes the idle timer. A share link that reused it would sign
the reader in. That answer becomes decision D1 ("share links are their own
tokens") and a ledger entry.

**U2: a quick experiment.** The design for revoking links depends on what sign-out does.
The design check names what is still open:

```text
$ specmaker check share-notes design
== design: FAIL (2 error(s), 0 warning(s))
  ERROR   record unknown U2: class probe needs a probe note: probes/U2-<slug>.md with a '## Answer' section
  ERROR   record unknown U3: names no spike under 'Needs' in this feature's row of the roadmap: start it with `new spike-<what> --kind spike`, and add it there and here
```

The agent writes a throwaway script under `probes/U2/`, never in `src/`, and
runs it against the real code:

```console
$ PYTHONPATH=src python3 specmaker/changes/share-notes/probes/U2/probe.py
first token after sign_out: session_invalid
second token after sign_out: valid for u1
```

Signing out ends one session, not all of them, so revoking a link cannot
ride on sign-out. The agent records method, findings, answer and effect on
the design in `probes/U2-sign-out-scope.md`, from the probe template, and
SHARE-02 revokes per link. Twenty minutes, before anything is locked.

**U4: a guess, with a tripwire.** It stays open, but not vague. Its row says what shows that it is wrong:

```markdown
| U4 | Do teammates share links only inside the workspace? | NG2 | assume | Assumed yes. Tripwire: support sees a request to share with an outside address; Dana watches |
```

Rows are never removed, so the reviewers see what was asked and how it was settled.

## 3. The spike: two hours that save days

**U3: real work.** Do share links survive when somebody opens them inside a mobile app? If not, the links must look
different, so the design waits for the answer. A spike is a small change whose product is that answer, not code. It also
adds a row to the *roadmap*, the list of planned features:

```text
$ specmaker new spike-link-token --kind spike --title "Spike: does the token survive the in-app browsers?"
created specmaker/changes/spike-link-token/ (kind=spike, track=lite, phase=propose)
record: docs/design/decisions/spike-link-token.md
roadmap.md: added the milestone 'm1-answers' with a row for 'spike-link-token'; correct both with the user
...
```

The agent names the milestone with Alex, and `share-notes` gets a row that needs the spike:

```markdown
## Milestone: m1-sharing
- Goal: a note is shared without copying it.

| Feature | What it gives | Priority | Needs | Because | Risk | Sprints |
|---|---|---|---|---|---|---|
| spike-link-token | Spike: does the token survive the in-app browsers? | Must | none | | High | 1 |
| share-notes | Read-only links to a note | Must | spike-link-token | The form of the link depends on the answer | Medium | 1 |
```

The record of the spike says before anyone starts what is tried, its limit, and what each
result would mean. That way nobody can talk the result into something else afterwards:

```markdown
### Limit

- Hours: 2
- Money: 0

### Results

| Result | What it means | Changes in the roadmap |
|---|---|---|
| survives | The token stays a path segment | none |
| changed | The link carries it as a query parameter | share-notes |
```

One reviewer reads it. The backlog of a spike is always the same single story, so the
script writes it, and Alex agrees in chat:

```text
$ specmaker phase spike-link-token scrum
== gate accredit -> scrum: PASS (0 error(s), 0 warning(s))
backlog.md has the one fixed story of a spike
...

$ specmaker phase spike-link-token sprint --agreed "Yes, two hours with Priya's phones."
== gate scrum -> sprint: PASS (0 error(s), 0 warning(s))
agreed in chat, not signed (L-002): the signature after the sprint confirms it
...
```

Priya opens a test link in both apps. The server log goes into the `experiment/` folder of the
change, and the result into the Answer section of its record. Then Alex signs once:

```text
$ specmaker ask spike-link-token sprint 1
== ask sprint: PASS (0 error(s), 0 warning(s))
To decide: sprint 1 of spike-link-token, and with it the design
...
  experiment: at most 2 hour(s), money: 0; possible results: survives, changed
...
  the answer: survives
    Both apps delivered the full path (experiment/server-log.txt). Android dropped a `#fragment`, so a link must not use one.
    To repeat it, open any `/s/<token>` link in both apps and read the log of the test server.
...
  changed files: 0
...

$ specmaker sign spike-link-token --approve --by Alex
...
sprint 1 of spike-link-token, and with it the design: approved by Alex
...
```

`share-notes` can only use that answer once the spike is archived on main. Had the token been
changed on the way, the same signature would have covered the corrected row of
`share-notes`.

## 4. Review and plan: Alex approves once

The record says that sharing touches login ("a link opens a note without signing
in"), so the script adds a security reviewer to the project's `quick` preset:

```text
$ specmaker check share-notes design
== design: PASS (0 error(s), 0 warning(s))

$ specmaker check share-notes design --prepare-review
== design: PASS (0 error(s), 0 warning(s))
round 2, version 602b495e7f90aa10: 4 item(s) to mark
list: specmaker/changes/share-notes/reviews/design-r2-changes.md
  reviewer consistency -> reviews/accredit-r2-consistency.md
  reviewer readiness -> reviews/accredit-r2-readiness.md
  reviewer security -> reviews/accredit-r2-security.md
...
this is round 1 of 3
...
```

Round 1 of the change was the challenger's, so the change is at round 2 and the design at round 1 of 3. If the reviewers had found
something, each correction would have been reviewed again, and after the third round the agent would have asked Alex how to go on.

The list names what ideate had already settled and now reads differently, such as the
answers in the register. The three reviewers find no Blocker, and the change moves on to the
plan. Nobody has approved anything yet: Alex will decide on the design and the plan together, because only the plan shows what the design costs.

The plan consists of *stories*, small steps with a visible result. Each says which other steps it needs. The agent's first plan forgets
one, and the check refuses:

```text
$ specmaker check share-notes backlog
== backlog: FAIL (1 error(s), 1 warning(s))
  ERROR   backlog.md:14 S2: has no '- **Depends**: ...' line: name the stories it needs, or write 'none'
  WARN    backlog.md: S1 and S2 both change src/notes/sharing.py, tests/test_sharing.py: say under **Depends** which one goes first
```

Revoking needs a link to revoke, so S2 depends on S1. Now the agent asks, and what Alex
gets to see includes the result of the spike and the assumption with its tripwire:

```text
$ specmaker check share-notes backlog
== backlog: PASS (0 error(s), 0 warning(s))

$ specmaker ask share-notes design
== ask design: PASS (0 error(s), 0 warning(s))
To decide: the design and plan of share-notes
  new or changed: design, plan, appetite, roadmap
  design file: record
  design file: probes/U2-sign-out-scope.md
...
  Touches login, secrets, personal data or payments: yes. A link opens a note without signing in.
  reviews: 2 round(s), 1 since the design was written, preset quick, 3 report(s) in the last one
...
  challenge: G2, withdraw: Kept: Dana wants it withdrawn at once
...
  result of the spike spike-link-token: survives
  assumption U4: Do teammates share links only inside the workspace? - Assumed yes. Tripwire: support sees a request to share with an outside address; Dana watches
  sprint 1: S1 (M, 2 file(s)) As a teammate, I want to open a shared note, so that I can read it without an account
  sprint 1: S2 (S, 2 file(s)) As an owner, I want to revoke a link, so that a leaked link stops working
  roadmap: share-notes [m1-sharing] Read-only links to a note; Must, needs spike-link-token, risk Medium, 1 sprint(s)
...
  appetite: at most 3 sprint(s)
  design of notes-api: revision 3; it isn't complete until this change is archived
  rework: notes-api (.), it gets share links: section 8 changes its design, and 'Share links are not sessions' applies to it: in this change, a new module
...

$ specmaker sign share-notes --approve --by Alex
To decide: the design and plan of share-notes
...
the design and plan of share-notes: approved by Alex
2 design file(s) are locked; a later edit needs `amend`
docs/design/ shows this design now, with what isn't built yet: 6 file(s)
next: `phase share-notes sprint`
...
```

In a signed project, the agent stops after `ask`. Alex runs `specmaker sign
share-notes` in a terminal, sees the same list, and approves with the SSH key.

The design is in `docs/design/` from now on. Until the change is archived, each new part says "Signed, and not built yet" there.

**Locked** means: an edit from now on is noticed, and stops the work. The two locked files are the record and the probe note, so an answer the reviewers
relied on cannot change quietly later. The decision is committed on its own, and
the sprint can start:

```text
$ specmaker phase share-notes sprint
== gate scrum -> sprint: PASS (0 error(s), 0 warning(s))
share-notes: phase scrum -> sprint
next: Start sprint 1: `sprint-start share-notes 1`.
```

## 5. The surprise

As sprint 1 starts, Kim from the web team mentions that the web router
lower-cases URL paths. The design fixed `secrets.token_urlsafe`, whose tokens
mix upper and lower case: on the web, half the links would break. No one had
asked how links are routed, so it was never in the register.

This is the moment when an agent on its own would quietly change the code, and the design would be wrong from then on. Here
the agent stops and writes two things down: an **escaped** unknown, one that nobody had listed, and a **change request**. It is a
*blocker*, because going on would build something wrong. Alex decides about it:

```text
$ specmaker sprint-start share-notes 1
share-notes: sprint 1 active with S1, S2
in this order: S1, S2
sprint file: sprints/sprint-01.md, with the goal and the stories

$ specmaker ledger share-notes --kind escaped "The web router lower-cases URL paths (Kim, web team), so the mixed-case tokens of token_urlsafe break on the web. Not in the register; affects SHARE-01 and the block Share link."
L-004 recorded

$ specmaker cr add share-notes --title "Share tokens must survive a lower-casing router" --by Kim --reason "The web router lower-cases paths; the design fixes token_urlsafe." --blocker
CR-001 recorded as PARKED (blocker): requests/CR-001.md
blocker: triage it now (impact analysis, then `ask share-notes request CR-001 --outcome ...`).

$ specmaker ask share-notes request CR-001 --outcome amend --reason "Wrong token alphabet in the design; no code yet."
== ask request: PASS (0 error(s), 0 warning(s))
To decide: CR-001 of share-notes: AMEND
  CR-001: Share tokens must survive a lower-casing router (asked by Kim)
...

$ specmaker sign share-notes --approve --by Alex
...
CR-001 of share-notes: AMEND: approved by Alex
...

$ specmaker amend share-notes --cr CR-001 --to propose --reason "token alphabet (escaped unknown, CR-001)"
share-notes: the design is open again (sprint -> propose) for CR-001. It needs new reviews and a new approval; signed sprints that it affects run again after that.
```

The agent changes the block "Share link" to `secrets.token_hex(24)` and adds the
lesson to the register as U5 (resolve: "the web router lower-cases paths").
The reviewers get a list of exactly what changed since the approved design, and mark
each item as same, stronger or weaker. Then Alex decides once more:

```text
$ specmaker check share-notes design --prepare-review
== design: PASS (0 error(s), 0 warning(s))
round 3, version cdc376301ef34968: 2 item(s) to mark
list: specmaker/changes/share-notes/reviews/design-r3-changes.md
...

$ specmaker sign share-notes --approve --by Alex
...
  reviews: 3 round(s), 1 since the last amendment, preset quick, 3 report(s) in the last one
...
the design and plan of share-notes: approved by Alex
...

$ specmaker sprint-start share-notes 1
share-notes: sprint 1 active with S1, S2 (run 2)
in this order: S1, S2
sprint file: sprints/sprint-01-run2.md, with the goal and the stories
```

Sprint 1 was interrupted, so it starts again as run 2, with evidence of its own.
The late unknown cost one amendment and one review round, and no rework,
because no code had been built on it.

The sprint then runs as normal: tests named with scenario IDs, the gates, a
fresh verifier, a signature. S1 is of size M, so Alex also reads its code.
`status` keeps the count:

```text
$ specmaker gates share-notes 1
--> unit tests: PYTHONPATH=src python3 -m pytest -q --junitxml=build/tests.xml tests
    PASS
...
    PASS
...
    PASS
PASS - recorded in reviews/sprint-01-run2-gates.json
...

$ specmaker ask share-notes sprint 1
== ask sprint: PASS (0 error(s), 0 warning(s))
...
  a person reads the code of S1 (M): git diff 65496f75e9c56f37e9358570b1f1f74719c5b4ec -- src/notes/sharing.py tests/test_sharing.py
...

$ specmaker sign share-notes --approve --by Alex --code-read
...
sprint 1 of share-notes: approved by Alex
...

$ specmaker status share-notes
# share-notes - Share notes
  track full, phase SPRINT, decisions: unsigned
...
  milestone: m1-sharing (1/2 archived, current)
  unknowns: 5 registered (2 resolve, 1 probe, 1 spike, 1 assume), 1/1 probes answered; escaped after the design: 1
  backlog: 2/2 stories, 4/4 tasks, 1 sprint(s) planned
...
  sprint 1: signed-off by Alex (run 2)
  requests: 1 applied; amendments: 1
...
  next: All sprints are signed: `phase share-notes retro`.
```

## 6. Retro: learn from the surprise

At the end, the team looks back for a few minutes. For each surprise the agent asks: which question would have found it
earlier? Here, "how is every new URL routed, on web and on mobile?" That
question goes into `project.md` under Rules by Phase, so the next change with
a URL asks it during propose. Then the new text in the design is marked as built, and the change is
archived:

```text
$ specmaker archive share-notes
added    index.md: Share links are not sessions
added    notes-api/notes/sharing.md: Purpose
added    notes-api/notes/sharing.md: Requirement: [SHARE-01] Open a shared note
added    notes-api/notes/sharing.md: Requirement: [SHARE-02] Revoke a link
...
milestone 'm1-sharing' complete
```

## What it cost, in decisions

| Human decision | Count |
|---|---|
| The spike: agreed in chat, then signed with its answer | 1 signature |
| Design and plan together | 2 (one after CR-001) |
| Change request | 1 |
| Sprint | 1 |

Five signatures in total. Without the spike, an answer that disproved U3 during the
sprint would have reopened the design, with its reviews, gates and signature again.

## What to remember

- **Say what you don't know.** A design that lists its guesses is stronger than one that hides them.
- **Cheap answers first.** Reading took minutes, the experiment twenty minutes. Later, each would have cost a day.
- **Learn first, design second.** If the design hangs on an answer, get the answer first.
- **Surprises still happen, and that is fine.** They are written down, decided once, and turned into a question for next time.

Next: [use cases](use-cases/index.md) to find one like yours, or [the guide](guide.md) for daily work.

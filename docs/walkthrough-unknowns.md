# Walkthrough: unknowns, probes and spikes

The [tracks walkthrough](walkthrough-tracks.md) ended with Dana's request,
"customers want to share notes with teammates", started on the full track.
This walkthrough follows it to the archive. It shows how specmaker keeps late
surprises from reopening finished work:

- every unknown is written down, with what depends on it
- the ones an agent can answer in an hour are answered **before** the design
  is locked, by reading code or running a probe
- the ones that need real work become a **spike**, a small change of its own that
  comes first, so nothing is designed on a guess
- the one nobody saw coming is recorded, costs one amendment, and becomes a
  lesson

Every command output below comes from a real run on a copy of
[`examples/acme-notes`](../examples/acme-notes), and the test suite replays
that run. `S` stands for the `specmaker` command. The run was `unsigned`, so that it needed nobody; in practice Alex
signs each decision with an SSH key.

## Why this matters

| An unknown settled… | Costs |
|---|---|
| in ideate or propose | an edit to a draft |
| by a probe before the design is approved | an hour of agent time and an edit |
| by a spike before the design is approved | a small change of a few hours, and an edit |
| in a later sprint, after code was built on a guess | a change request, an amendment, a new review, a new approval, and every signed sprint built on it runs again |

The last row is where agentic speed is lost. Everything below pushes unknowns
up this table.

## 1. Ideate: the register starts in section 4

While shaping the idea, the agent asks "what are we guessing?" and records
each answer as a row of section 4 of the record, with a class:

```markdown
| ID | Unknown | Affects | Class | Answer, assumption or tripwire |
|---|---|---|---|---|
| U1 | Can a share link reuse the session token machinery? | G1 | resolve | |
| U2 | Does signing out end all of a user's sessions, or one? | G2 | probe | |
| U3 | Does the token survive the mobile apps' in-app browser? | G1 | spike | |
| U4 | Do teammates share links only inside the workspace? | NG2 | assume | |
```

- **resolve**: someone or something already knows. Read the code or ask.
- **probe**: an experiment can answer it in about an hour, before the lock.
- **spike**: it needs real work. U3 needs real phones, and Priya, who owns the
  mobile apps.
- **assume**: cheap if wrong. It gets a tripwire instead of work.

Before the agent shapes any of this, Alex confirms the impact: no existing page or file
changes. After that the answers can wait for the propose phase, so the check only warns:

```text
$ S new share-notes --track full
created specmaker/changes/share-notes/ (track=full, phase=ideate)
record: docs/design/decisions/share-notes.md
...

$ S impact share-notes --confirm "Yes, that is all it touches."
L-002: the user confirmed section 2; if it changes, it is confirmed again

$ S check share-notes record
== record: PASS (0 error(s), 4 warning(s))
  WARN    record unknown U1: no answer yet: settle it before accreditation (the answer)
  WARN    record unknown U2: no answer yet: settle it before accreditation (the answer the probe found)
...
```

Ideate ends with the **challenger**, a fresh reviewer who argues against every goal.
"Why must the owner withdraw a link, if links could expire?" Dana wants it at once, so
it stays, with that reason on record.

## 2. Propose: settle what can be settled now

The propose phase completes the register **first**, before the sections that
depend on it.

**U1, resolve.** The agent reads `src/notes/session.py`: `validate` returns a
user id and refreshes the idle timer. A share link that reused it would sign
the reader in. That answer becomes decision D1 ("share links are their own
tokens") and a ledger entry.

**U2, probe.** The design for revoking links depends on what sign-out does.
The design check names what is still open:

```text
$ S check share-notes design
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

**U4, assume.** It stays open, but not vague. Its row says what shows that it is wrong:

```markdown
| U4 | Do teammates share links only inside the workspace? | NG2 | assume | Assumed yes. Tripwire: support sees a request to share with an outside address; Dana watches |
```

Rows are never removed, so the reviewers see what was asked and how it was settled.

## 3. The spike: two hours before the design

**U3, spike.** The form of the link depends on the answer, so the design waits for it.
A spike is a change of its own. Its product is an answer, not code, and it brings its
row for the roadmap along:

```text
$ S new spike-link-token --kind spike --title "Spike: does the token survive the in-app browsers?"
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
result would mean. That way nobody explains the result away afterwards:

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
$ S phase spike-link-token scrum
== gate accredit -> scrum: PASS (0 error(s), 0 warning(s))
backlog.md has the one fixed story of a spike
...

$ S phase spike-link-token sprint --agreed "Yes, two hours with Priya's phones."
== gate scrum -> sprint: PASS (0 error(s), 0 warning(s))
agreed in chat, not signed (L-002): the signature after the sprint confirms it
...
```

Priya opens a test link in both apps. The server log goes into the `experiment/` folder of the
change, and the result into the Answer section of its record. Then Alex signs once:

```text
$ S ask spike-link-token sprint 1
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

$ S sign spike-link-token --approve --by Alex
...
sprint 1 of spike-link-token, and with it the design: approved by Alex
...
```

`share-notes` can only use that answer once the spike is archived on main. Had the token been
changed on the way, the same signature would have covered the corrected row of
`share-notes`.

## 4. Review and plan: one decision for both

The record says that sharing touches login ("a link opens a note without signing
in"), so the script adds a security reviewer to the project's `quick` preset:

```text
$ S check share-notes design
== design: PASS (0 error(s), 0 warning(s))

$ S check share-notes design --prepare-review
== design: PASS (0 error(s), 0 warning(s))
round 2, version 602b495e7f90aa10: 4 item(s) to mark
list: specmaker/changes/share-notes/reviews/design-r2-changes.md
  reviewer consistency -> reviews/accredit-r2-consistency.md
  reviewer readiness -> reviews/accredit-r2-readiness.md
  reviewer security -> reviews/accredit-r2-security.md
...
```

The list names what ideate had already settled and now reads differently, such as the
answers in the register. The three reviewers find no Blocker, and the change moves on to the
plan. Nobody has approved anything yet: Alex will decide on the design and the plan together.

Every story says what it needs, and so does every task. The agent's first plan forgets
one, and the check refuses:

```text
$ S check share-notes backlog
== backlog: FAIL (1 error(s), 1 warning(s))
  ERROR   backlog.md:13 S2: has no '- **Depends**: ...' line: name the stories it needs, or write 'none'
  WARN    backlog.md: S1 and S2 both change src/notes/sharing.py, tests/test_sharing.py: say under **Depends** which one goes first
```

Revoking needs a link to revoke, so S2 depends on S1. Now the agent asks, and what Alex
gets to see includes the result of the spike and the assumption with its tripwire:

```text
$ S check share-notes backlog
== backlog: PASS (0 error(s), 0 warning(s))

$ S ask share-notes design
== ask design: PASS (0 error(s), 0 warning(s))
To decide: the design and plan of share-notes
  new or changed: design, plan, appetite, roadmap
  design file: record
  design file: probes/U2-sign-out-scope.md
...
  Touches login, secrets, personal data or payments: yes. A link opens a note without signing in.
  reviews: 2 round(s), preset quick, 3 report(s) in the last one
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
...

$ S sign share-notes --approve --by Alex
To decide: the design and plan of share-notes
...
the design and plan of share-notes: approved by Alex
2 design file(s) are locked; a later edit needs `amend`
next: `phase share-notes sprint`
...
```

In a signed project, the agent stops after `ask`. Alex runs `specmaker sign
share-notes` in a terminal, sees the same list, and approves with the SSH key.

The two locked files are the record and the probe note, so an answer the reviewers
relied on cannot change quietly later. The decision is committed on its own, and
the sprint can start:

```text
$ S phase share-notes sprint
== gate scrum -> sprint: PASS (0 error(s), 0 warning(s))
share-notes: phase scrum -> sprint
next: Start sprint 1: `sprint-start share-notes 1` (skill: specmaker-sprint).
```

## 5. The unknown nobody listed

As sprint 1 starts, Kim from the web team mentions that the web router
lower-cases URL paths. The design fixed `secrets.token_urlsafe`, whose tokens
mix upper and lower case: on the web, half the links would break. No one had
asked how links are routed, so it was never in the register.

The agent records it as an **escaped** unknown. Because the fix contradicts
the locked design, it is also a blocker change request, decided by a person:

```text
$ S sprint-start share-notes 1
share-notes: sprint 1 active with S1, S2
in this order: S1, S2
sprint file: sprints/sprint-01.md (create it from the sprint template)

$ S ledger share-notes --kind escaped "The web router lower-cases URL paths (Kim, web team), so the mixed-case tokens of token_urlsafe break on the web. Not in the register; affects SHARE-01 and the block Share link."
L-004 recorded

$ S cr add share-notes --title "Share tokens must survive a lower-casing router" --by Kim --reason "The web router lower-cases paths; the design fixes token_urlsafe." --blocker
CR-001 recorded as PARKED (blocker): requests/CR-001.md
blocker: triage it now (impact analysis, then `ask share-notes request CR-001 --outcome ...`).

$ S ask share-notes request CR-001 --outcome amend --reason "Wrong token alphabet in the design; no code yet."
== ask request: PASS (0 error(s), 0 warning(s))
To decide: CR-001 of share-notes: AMEND
  CR-001: Share tokens must survive a lower-casing router (asked by Kim)
...

$ S sign share-notes --approve --by Alex
...
CR-001 of share-notes: AMEND: approved by Alex
...

$ S amend share-notes --cr CR-001 --to propose --reason "token alphabet (escaped unknown, CR-001)"
share-notes: the design is open again (sprint -> propose) for CR-001. It needs new reviews and a new approval; signed sprints that it affects run again after that.
```

The agent changes the block "Share link" to `secrets.token_hex(24)` and adds the
lesson to the register as U5 (resolve: "the web router lower-cases paths").
The reviewers get a list of exactly what changed since the approved design, and mark
each item as same, stronger or weaker. Then Alex decides once more:

```text
$ S check share-notes design --prepare-review
== design: PASS (0 error(s), 0 warning(s))
round 3, version cdc376301ef34968: 2 item(s) to mark
list: specmaker/changes/share-notes/reviews/design-r3-changes.md
...

$ S sign share-notes --approve --by Alex
...
  reviews: 3 round(s), preset quick, 3 report(s) in the last one
...
the design and plan of share-notes: approved by Alex
...

$ S sprint-start share-notes 1
share-notes: sprint 1 active with S1, S2 (run 2)
in this order: S1, S2
sprint file: sprints/sprint-01-run2.md (create it from the sprint template)
```

Sprint 1 was interrupted, so it starts again as run 2, with evidence of its own.
The late unknown cost one amendment and one review round, and no rework,
because no code had been built on it.

The sprint then runs as normal: tests named with scenario IDs, the gates, a
fresh verifier, a signature. S1 is of size M, so Alex also reads its code.
`status` keeps the count:

```text
$ S gates share-notes 1
--> unit tests: PYTHONPATH=src python3 -m pytest -q --junitxml=build/tests.xml tests
    PASS
...
    PASS
...
    PASS
PASS - recorded in reviews/sprint-01-run2-gates.json
...

$ S ask share-notes sprint 1
== ask sprint: PASS (0 error(s), 0 warning(s))
...
  a person reads the code of S1 (M): git diff 65496f75e9c56f37e9358570b1f1f74719c5b4ec -- src/notes/sharing.py tests/test_sharing.py
...

$ S sign share-notes --approve --by Alex --code-read
...
sprint 1 of share-notes: approved by Alex
...

$ S status share-notes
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

## 6. Retro: the escaped unknown becomes a rule

The retro's metrics include the register and the escaped count. For each
escaped unknown it asks one question: what question at propose would have
found it? Here, "how is every new URL routed, on web and on mobile?" That
question goes into `project.md` under Rules by Phase, so the next change with
a URL asks it during propose. Then the master is updated and the change is
archived:

```text
$ S archive share-notes
added    README.md: Share links are not sessions
added    areas/notes/sharing.md: Purpose
added    areas/notes/sharing.md: Requirement: [SHARE-01] Open a shared note
added    areas/notes/sharing.md: Requirement: [SHARE-02] Revoke a link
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

## In short

- **Write the guesses down.** A design that lists four unknowns is more
  honest than one that hides them, and the reviewers treat it that way.
- **Answer what an agent can answer before the lock.** U1 took a read, U2 a
  twenty-minute probe. Both would have been change requests later.
- **Learn first, design second.** A spike is a change of its own, and the design that
  needs its answer can't be approved before the answer is on main.
- **Count what escaped, and ask why.** Each escaped unknown turns into a
  propose-time question for the next change.

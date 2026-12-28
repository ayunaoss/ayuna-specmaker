# Walkthrough: unknowns, probes and spikes

The [tracks walkthrough](walkthrough-tracks.md) ended with Dana's request,
"customers want to share notes with teammates", started on the full track.
This walkthrough follows it to the archive. It shows how specmaker keeps late
surprises from reopening finished work:

- every unknown is written down, with what depends on it
- the ones an agent can answer in an hour are answered **before** the design
  is locked, by reading code or running a probe
- the ones only a sprint can answer run **first**, so nothing is built on a
  guess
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
| by a spike in sprint 1, before the stories that depend on it | a short sprint; at worst an amendment with nothing built on it yet |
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
- **spike**: only a running sprint can answer it. U3 needs real phones, and
  Priya, who owns the mobile apps.
- **assume**: cheap if wrong. It gets a tripwire instead of work.

The answers can wait for the propose phase, so the check only warns:

```text
$ S new share-notes --track full
created specmaker/changes/share-notes/ (track=full, phase=ideate)
record: docs/design/decisions/share-notes.md

$ S check share-notes record
== record: PASS (0 error(s), 4 warning(s))
  WARN    record unknown U1: no answer yet: settle it before accreditation (the answer)
  WARN    record unknown U2: no answer yet: settle it before accreditation (the answer the probe found)
...
```

## 2. Propose: settle what can be settled now

The propose phase completes the register **first**, before the sections that
depend on it.

**U1, resolve.** The agent reads `src/notes/session.py`: `validate` returns a
user id and refreshes the idle timer. A share link that reused it would sign
the reader in. That answer becomes decision D1 ("share links are their own
tokens") and a ledger entry.

**U2, probe.** The design for revoking links depends on what sign-out does.
The register names the probe note before the probe has run, so the design check
holds:

```text
$ S check share-notes design
== design: FAIL (1 error(s), 0 warning(s))
  ERROR   record unknown U2: class probe needs a probe note: probes/U2-<slug>.md with a '## Answer' section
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
SHARE-02 revokes per link. Twenty minutes, before anything is locked. The
check now passes:

```text
$ S check share-notes design
== design: PASS (0 error(s), 0 warning(s))
```

The warnings have gone too: every row has its answer. Rows are never removed, so
the reviewers see what was asked and how it was settled.

**U3, spike, and U4, assume.** These stay open, but not vague. The design is
written on a stated assumption, with a way out:

```markdown
| U3 | Does the token survive the mobile apps' in-app browser? | SHARE-01 | spike | Assumed: a path segment survives on iOS and Android. Fallback: a query parameter, which the server also reads |
| U4 | Do teammates share links only inside the workspace? | NG2 | assume | Assumed yes. Tripwire: support sees a request to share with an outside address; Dana watches |
```

The reviewers see the same table. The readiness reviewer accepts a
registered unknown with its fallback. What it hunts for is a guess presented
as a decision.

## 3. Review and plan: one decision for both

The record says that sharing touches login ("a link opens a note without signing
in"), so the script adds a security reviewer to the project's `quick` preset:

```text
$ S check share-notes design --prepare-review
== design: PASS (0 error(s), 0 warning(s))
round 1, version c5e9184de74d146e: 0 item(s) to mark
list: specmaker/changes/share-notes/reviews/design-r1-changes.md
  reviewer consistency -> reviews/accredit-r1-consistency.md
  reviewer readiness -> reviews/accredit-r1-readiness.md
  reviewer security -> reviews/accredit-r1-security.md
...
```

The list has nothing to mark, because everything in the design is new. The three
reviewers find no Blocker, and the change moves on to the plan. Nobody has
approved anything yet: Alex will decide on the design and the plan together.

The agent's first plan puts everything in one sprint: the spike and the story
that depends on its answer. `check` reads the register and refuses:

```text
$ S check share-notes backlog
== backlog: FAIL (2 error(s), 0 warning(s))
  ERROR   backlog.md: S2 builds SHARE-01, which unknown U3 affects: add '**Depends**: S1' so it waits for the spike
  ERROR   backlog.md: S2 (sprint 1) builds SHARE-01, which unknown U3 affects; plan it after the spike's sprint 1
```

If the spike disproved U3 halfway through that sprint, S2's code would be
built on the wrong link format. The fixed plan learns first:

```markdown
#### S1 - As the team, we want to know whether the token survives the in-app browser, so that links work on phones
- **Type**: spike
- **Resolves**: U3
- [ ] T1.1 Open a test link in the iOS and Android apps; record what arrives - files: docs/share-links.md - owner: human

| Sprint | Goal | Stories | Points |
|---|---|---|---|
| 1 | We know links work on phones | S1 | 2 |
| 2 | Links open and revoke | S2, S3 | 5 |
```

S3 (revoke) is not affected by U3, so `check` lets it plan freely. Now the agent
asks, and what Alex gets to see includes the assumption with its tripwire:

```text
$ S check share-notes backlog
== backlog: PASS (0 error(s), 0 warning(s))

$ S ask share-notes design
== ask design: PASS (0 error(s), 0 warning(s))
To decide: the design and plan of share-notes
  new or changed: design, plan, appetite
  design file: record
  design file: probes/U2-sign-out-scope.md
...
  Touches login, secrets, personal data or payments: yes. A link opens a note without signing in.
  reviews: 1 round(s), preset quick, 3 report(s) in the last one
  assumption U4: Do teammates share links only inside the workspace? - Assumed yes. Tripwire: support sees a request to share with an outside address; Dana watches
  sprint 1: S1 (S, 1 file(s)) As the team, we want to know whether the token survives the in-app browser, so that links work on phones
...
  appetite: at most 3 sprint(s)
...

$ S sign share-notes --approve --by Alex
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

## 4. Sprint 1: the spike

The spike is a task for a person: Priya opens a test link in both apps and
writes down what arrives (`docs/share-links.md`). Both apps keep the path;
Android drops a `#fragment`, which the design never relied on. The assumption
holds, and the answer goes in the ledger:

```text
$ S sprint-start share-notes 1
share-notes: sprint 1 active with S1
sprint file: sprints/sprint-01.md (create it from the sprint template)

$ S ledger share-notes --kind answer "U3 (spike S1): a path segment survives both in-app browsers; the assumption holds and the plan stands."
L-003 recorded

$ S ask share-notes sprint 1
== ask sprint: PASS (0 error(s), 0 warning(s))
To decide: sprint 1 of share-notes
  stories: S1
  changed files: 1
...

$ S sign share-notes --approve --by Alex
...
sprint 1 of share-notes: approved by Alex
...
```

Had the spike disproved U3, the fallback would have gone in through a blocker
request before sprint 2 started, with no code built on the wrong format.

## 5. Sprint 2: the unknown nobody listed

As sprint 2 starts, Kim from the web team mentions that the web router
lower-cases URL paths. The design fixed `secrets.token_urlsafe`, whose tokens
mix upper and lower case: on the web, half the links would break. No one had
asked how links are routed, so it was never in the register.

The agent records it as an **escaped** unknown. Because the fix contradicts
the locked design, it is also a blocker change request, decided by a person:

```text
$ S sprint-start share-notes 2
share-notes: sprint 2 active with S2, S3
sprint file: sprints/sprint-02.md (create it from the sprint template)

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
round 2, version 64ba27357f02f388: 2 item(s) to mark
list: specmaker/changes/share-notes/reviews/design-r2-changes.md
...

$ S sign share-notes --approve --by Alex
...
  reviews: 2 round(s), preset quick, 3 report(s) in the last one
...
the design and plan of share-notes: approved by Alex
...

$ S sprint-start share-notes 2
share-notes: sprint 2 active with S2, S3 (run 2)
sprint file: sprints/sprint-02-run2.md (create it from the sprint template)
```

Sprint 1 stays signed, because no requirement it covers changed. Sprint 2 was
interrupted, so it starts again as run 2, with evidence of its own.
The late unknown cost one amendment and one review round, and no rework,
because no code had been built on it. With the stories that depend on it
planned behind the spike, that is the usual case.

Sprint 2 then runs as normal: tests named with scenario IDs, the gates, a
fresh verifier, a signature. S2 is of size M, so Alex also reads its code.
`status` keeps the count:

```text
$ S gates share-notes 2
--> unit tests: PYTHONPATH=src python3 -m pytest -q --junitxml=build/tests.xml tests
    PASS
...
PASS - recorded in reviews/sprint-02-run2-gates.json
...

$ S ask share-notes sprint 2
...
  a person reads the code of S2 (M): git diff e95f346d76a55b93a08765273d2258efd4ec50f3 -- src/notes/sharing.py tests/test_sharing.py
...

$ S sign share-notes --approve --by Alex --code-read
...
sprint 2 of share-notes: approved by Alex
...

$ S status share-notes
# share-notes - Share notes
  track full, phase SPRINT, decisions: unsigned
...
  unknowns: 5 registered (2 resolve, 1 probe, 1 spike, 1 assume), 1/1 probes answered; escaped after the design: 1
  backlog: 3/3 stories, 5/5 tasks, 2 sprint(s) planned
  sprint 1: signed-off by Alex
  sprint 2: signed-off by Alex (run 2)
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
```

## What it cost, in decisions

| Human decision | Count |
|---|---|
| Design and plan together | 2 (one after CR-001) |
| Change request | 1 |
| Sprint | 2 |

Five decisions in total. Without the spike planned first, a disproved U3 would
also have reopened a signed sprint, with its gates, verifier and signature again.

## In short

- **Write the guesses down.** A design that lists four unknowns is more
  honest than one that hides them, and the reviewers treat it that way.
- **Answer what an agent can answer before the lock.** U1 took a read, U2 a
  twenty-minute probe. Both would have been change requests later.
- **Learn first, build second.** Spikes go in sprint 1, and `check` keeps the
  stories that depend on them behind them.
- **Count what escaped, and ask why.** Each escaped unknown turns into a
  propose-time question for the next change.

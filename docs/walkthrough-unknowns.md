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
that run. `S` stands for
`python3 .agents/skills/specmaker/scripts/specmaker.py`. Human gates were in
chat mode so the run could be unattended; in practice Alex signs each one.

## Why this matters

| An unknown settled… | Costs |
|---|---|
| in ideate or propose | an edit to a draft |
| by a probe before accreditation | an hour of agent time and an edit |
| by a spike in sprint 1, before the stories that depend on it | a short sprint; at worst an amendment with nothing built on it yet |
| in a later sprint, after code was built on a guess | a change request, an amendment, a new review, a new verdict, a new plan approval, and every signed-off sprint built on it reopened |

The last row is where agentic speed is lost. Everything below pushes unknowns
up this table.

## 1. Ideate: the register starts in the HLD

While shaping the idea, the agent asks "what are we guessing?" and records
each answer as a row of the HLD's Risks and Unknowns section, with a class:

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

The answers can wait for the LLD, so the HLD check only warns:

```text
$ S new share-notes --track full
created specmaker/changes/share-notes/ (track=full, phase=ideate)

$ S check share-notes hld
== hld: PASS (0 error(s), 4 warning(s))
  WARN    hld.md unknown U1: no answer yet: settle it before accreditation (the answer)
  WARN    hld.md unknown U2: no answer yet: settle it before accreditation (the answer the probe found)
...
```

## 2. Propose: settle what can be settled now

The propose phase fills the LLD's Unknowns section **first**, before the
sections that depend on it.

**U1, resolve.** The agent reads `src/notes/session.py`: `validate` returns a
user id and refreshes the idle timer. A share link that reused it would sign
the reader in. That answer becomes ADR 0001 ("share links are their own
tokens") and a ledger entry.

**U2, probe.** The design for revoking links depends on what sign-out does.
The LLD names the probe note before the probe has run, so the design check
holds:

```text
$ S check share-notes design
== design: FAIL (1 error(s), 0 warning(s))
  ERROR   lld.md unknown U2: class probe needs a probe note: probes/U2-<slug>.md with a '## Answer' section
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

The HLD's warnings have gone too. The LLD carries every HLD row forward with
the same ID, which `check` enforces, so the answers live there.

**U3, spike, and U4, assume.** These stay open, but not vague. The design is
written on a stated assumption, with a way out:

```markdown
| U3 | Does the token survive the mobile apps' in-app browser? | SHARE-01 | spike | Assumed: a path segment survives on iOS and Android. Fallback: a query parameter, which the server also reads |
| U4 | Do teammates share links only inside the workspace? | NG2 | assume | Assumed yes. Tripwire: support sees a request to share with an outside address; Dana watches |
```

The reviewers see the same table. The readiness reviewer accepts a
registered unknown with its fallback. What it hunts for is a guess presented
as a decision.

## 3. Accredit: one decision for the design and the plan

This project's `project.md` was written before plan approval could be
combined with the verdict. Alex adds one line under Change Control:

```markdown
- Plan approval timing: with-verdict
```

From then on, `status` asks for the backlog during accreditation:

```text
$ S status share-notes
# share-notes - Share notes
  track full, phase ACCREDIT, human gates: chat
...
  unknowns: 4 registered (1 resolve, 1 probe, 1 spike, 1 assume), 1/1 probes answered; escaped after the design: 0
  next: Run fresh-context reviews, draft backlog.md (skill: specmaker-scrum), then get one human verdict on the design and the plan: `accredit share-notes --verdict ... --with-plan` (skill: specmaker-accredit).
```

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

S3 (revoke) is not affected by U3, so `check` lets it plan freely. Alex
reviews the accreditation record, which lists U3 and U4 with their fallback
and tripwire, and the backlog. Then one decision covers both:

```text
$ S check share-notes backlog
== backlog: PASS (0 error(s), 0 warning(s))

$ S accredit share-notes --verdict approved --by Alex
== accreditation preconditions: PASS (0 error(s), 0 warning(s))
share-notes: verdict APPROVED recorded for Alex (via chat)
locked 5 design file(s). Any later edit breaks the lock and requires `amend`.
plan approved in the same decision: 3 stories in 2 sprint(s). A later change to backlog.md needs `approve-plan`.
```

The five locked files include the probe note, so an answer the reviewers
relied on cannot change quietly later. In signed mode this is one signed
statement binding both the design lock and the backlog's digest. Alex reviewed the same two things as before; only the
second signature is gone. Scrum has nothing left to approve:

```text
$ S status share-notes
# share-notes - Share notes
  track full, phase SCRUM, human gates: chat
...
  next: The plan was approved with the design verdict and is unchanged: `phase share-notes sprint` (skill: specmaker-sprint).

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
L-004 recorded

$ S signoff share-notes 1 --by Alex
== sign-off sprint 1: PASS (0 error(s), 0 warning(s))
share-notes: sprint 1 signed off by Alex (via chat)
```

Had the spike disproved U3, the fallback would have gone in through a blocker
request before sprint 2 started, with no code built on the wrong format.

## 5. Sprint 2: the unknown nobody listed

As sprint 2 starts, Kim from the web team mentions that the web router
lower-cases URL paths. The LLD fixed `secrets.token_urlsafe`, whose tokens
mix upper and lower case: on the web, half the links would break. No one had
asked how links are routed, so it was never in the register.

The agent records it as an **escaped** unknown. Because the fix contradicts
the locked LLD, it is also a blocker change request, decided by a person:

```text
$ S sprint-start share-notes 2
share-notes: sprint 2 active with S2, S3
sprint file: sprints/sprint-02.md (create it from the sprint template)

$ S ledger share-notes --kind escaped "The web router lower-cases URL paths (Kim, web team), so the mixed-case tokens of token_urlsafe break on the web. Not in the register; affects SHARE-01 and LLD section 3."
L-005 recorded

$ S cr add share-notes --title "Share tokens must survive a lower-casing router" --by Kim --reason "The web router lower-cases paths; LLD section 3 fixes token_urlsafe." --blocker
CR-001 recorded as PARKED (blocker): requests/CR-001.md
blocker: triage it now (impact analysis, then `cr decide`).

$ S cr decide share-notes CR-001 --outcome amend --reason "Wrong token alphabet in the LLD; no code yet." --by Alex
CR-001: amend (decided by Alex, via chat)
next: run `impact`, optionally `rewind`, then `amend share-notes --cr CR-001 --to ideate|propose`

$ S amend share-notes --cr CR-001 --to propose --reason "token alphabet (escaped unknown, CR-001)"
share-notes: reopened design (sprint -> propose) for CR-001. Re-accreditation is required; signed-off sprints affected by the change reopen when it is re-approved.
```

The agent changes LLD section 3 to `secrets.token_hex(24)` and adds the
lesson to the register as U5 (resolve: "the web router lower-cases paths").
The two required lenses review the change again, and Alex gives one decision:

```text
$ S check share-notes design
== design: PASS (0 error(s), 0 warning(s))

$ S accredit share-notes --verdict approved --by Alex
== accreditation preconditions: PASS (0 error(s), 0 warning(s))
share-notes: verdict APPROVED recorded for Alex (via chat)
locked 5 design file(s). Any later edit breaks the lock and requires `amend`.
plan approved in the same decision: 3 stories in 2 sprint(s). A later change to backlog.md needs `approve-plan`.
changed requirements since last approval: none
```

`changed requirements since last approval: none`: sprint 1 stays signed off.
The late unknown cost one amendment and one review round, and no rework,
because no code had been built on it. With the stories that depend on it
planned behind the spike, that is the usual case.

Sprint 2 then runs as normal: tests named with scenario IDs, the gates, a
fresh verifier, a sign-off. `status` keeps the count:

```text
$ S gates share-notes 2
--> unit tests: PYTHONPATH=src python3 -m unittest discover -s tests
    PASS
...
PASS - recorded in reviews/sprint-02-gates.json

$ S signoff share-notes 2 --by Alex
== sign-off sprint 2: PASS (0 error(s), 0 warning(s))
share-notes: sprint 2 signed off by Alex (via chat)

$ S status share-notes
# share-notes - Share notes
  track full, phase SPRINT, human gates: chat
...
  unknowns: 5 registered (2 resolve, 1 probe, 1 spike, 1 assume), 1/1 probes answered; escaped after the design: 1
  backlog: 3/3 stories, 5/5 tasks, 2 sprint(s) planned
  sprint 1: signed-off by Alex
  sprint 2: signed-off by Alex
  requests: 1 applied; amendments: 1
  next: All sprints signed off: `phase share-notes retro`.
```

## 6. Retro: the escaped unknown becomes a rule

The retro's metrics include the register and the escaped count. For each
escaped unknown it asks one question: what question at propose would have
found it? Here, "how is every new URL routed, on web and on mobile?" That
question goes into `project.md` under Rules by Phase, so the next change with
a URL asks it during propose. Then the specs merge and the change is
archived:

```text
$ S archive share-notes
create  specs/notes/sharing/spec.md
add     [SHARE-01] -> notes/sharing
add     [SHARE-02] -> notes/sharing
verified: 2 added, 0 modified, 0 removed, 3 untouched
adr     adrs/0001-share-links-are-not-sessions.md -> adrs/0003-share-links-are-not-sessions.md
```

## What it cost, in decisions

| Human decision | Count |
|---|---|
| Design verdict, with the plan | 2 (one after CR-001) |
| Change-request decision | 1 |
| Sprint sign-off | 2 |
| Plan approval on its own | 0 (it came with each verdict) |

Five decisions in total. With `Plan approval timing: separate` there would be
seven, with the same review behind each. Without the spike planned first, a
disproved U3 would also have reopened a signed-off sprint, with its gates,
verifier and sign-off run again.

## In short

- **Write the guesses down.** A design that lists four unknowns is more
  honest than one that hides them, and the reviewers treat it that way.
- **Answer what an agent can answer before the lock.** U1 took a read, U2 a
  twenty-minute probe. Both would have been change requests later.
- **Learn first, build second.** Spikes go in sprint 1, and `check` keeps the
  stories that depend on them behind them.
- **Count what escaped, and ask why.** Each escaped unknown turns into a
  propose-time question for the next change.
- **Older changes are unaffected.** The register is required only on
  full-track changes started after this feature. The idle-timeout change in
  this example predates it, and this run begins by archiving it unchanged; the
  example's `project.md` needed only the one optional line.

# Walkthrough: skip, lite or full

Before any work starts, specmaker asks how much process the request deserves.
There are three answers:

| Track | For | Signals |
|---|---|---|
| **Skip** | Just do it, with no change folder | A typo, an obvious small fix, a dependency bump, no behaviour change |
| **Lite** | A short change: `new <id> --track lite` | One capability, a few days, no new infrastructure, a clear design |
| **Full** | All six phases: `new <id> --track full` | A new capability or system, data or infrastructure decisions, real uncertainty |

The agent recommends one in a sentence or two, and you can overrule it.
Process that doesn't fit the change is the main reason teams give up on a
spec-driven workflow.

There is one hard rule. **If a request changes behaviour the master design
describes, it is not a skip**, however small the edit. The master changes only
through a change, so it stays the source of truth.

This walkthrough follows one Monday at Acme Notes, the project from
[the first walkthrough](walkthrough.md), after its idle-timeout change was
archived. Three requests arrive, and each takes a different track. Every
command output comes from a real run on a copy of
[`examples/acme-notes`](../examples/acme-notes), trimmed where marked `...`,
and the test suite replays that run. `S` stands for the
`specmaker` command. To run unattended, the recording used `Human gates: chat`; in practice Alex signs each human gate.

## What each track runs

| | Skip | Lite | Full |
|---|---|---|---|
| Change folder | none | yes | yes |
| First phase | - | propose | ideate |
| Decision record | - | the same eight sections, short: problem, goals, non-goals, approach in a sentence or two, tests, file boundary | eight sections with all their fields; 1 to 5 are settled first |
| Unknowns register (resolve, probe, spike, assume) | - | `none` with the reason, or the table | the table, or why there are none; probes answered before the verdict |
| Changes to the master, requirements with IDs | - (it may not change described behaviour) | yes; structure and interfaces are answered, other topics when they change | yes; all six topics are answered |
| Decisions | - | what, why and who decided; `none` with the reason | also consequences and what they supersede |
| A decision that is costly to reverse | - | compares options, and reaches the master | the same |
| Reviews before the verdict | - | readiness required; the `quick` preset adds consistency | consistency and readiness required; the `standard` preset has 5 reviewers |
| Human verdict, then the design is locked | - | yes | yes |
| Backlog | - | a flat list of stories | stories, grouped only when there are many |
| Appetite (the most sprints it is worth) | - | 1 by default | 3 by default |
| Plan approval before the sprint | - | not by default | yes, a human gate; with `Plan approval timing: with-verdict`, part of the design verdict |
| Every task names its files | - | yes | yes |
| Sprints: gates, verifier, trace, human sign-off | - | yes | yes |
| Accreditation record and retro | - | short forms (`accreditation-lite.md`, `retro-lite.md`) | full forms |
| Archive updates the master | - | yes | yes |

Plan approval follows `Plan approval:` in `project.md`: `full` (the default)
asks for it on the full track only, `all` on every change, `off` never. The
review presets come from its Review Policy.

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
$ S status
no active changes. Start one with `specmaker new <id>`.
```

The agent adds the test command to `README.md` and commits it. No change
folder, no review, no sign-off. A README describes no behaviour, so no page
of the master can be wrong afterwards.

## 2. Looks like a skip, is lite: the reason code

Before calling the rename a skip, the agent reads the requirement:

```text
$ S spec SESS-02
# capability: identity/session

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
$ S new idle-reason-code --track lite
created specmaker/changes/idle-reason-code/ (track=lite, phase=propose)
record: docs/design/decisions/idle-reason-code.md
```

A lite change has no ideate phase. It starts at propose, with a short record. The
agent fills it in: the impact says that the mobile app ships the new value in the
same release, and section 8 has SESS-02 marked `Change: modified`, with the new
reason in SESS-02.3. The design check names what is missing:

```text
$ S check idle-reason-code design
== design: FAIL (1 error(s), 0 warning(s))
  ERROR   record: section 8 doesn't answer 'interfaces': add a block, or the line '- Interfaces: N/A: <reason>' before the first page
```

The page's `SessionStore` block lists the reasons, and its flow "Validating a
token" names them too. The agent adds both blocks with the new value.

```text
$ S check idle-reason-code design
== design: PASS (0 error(s), 0 warning(s))
```

The lite track needs only the readiness reviewer before the verdict; the
project's `quick` preset adds consistency. A person still decides, and the
design is then locked:

```text
$ S accredit idle-reason-code --verdict approved --by Alex
== accreditation preconditions: PASS (0 error(s), 0 warning(s))
idle-reason-code: verdict APPROVED recorded for Alex (via chat)
locked 1 design file(s). Any later edit breaks the lock and requires `amend`.
```

The backlog is a flat list of stories. Its first
draft covered only SESS-02.3, the scenario that changed:

```text
$ S check idle-reason-code backlog
== backlog: FAIL (2 error(s), 0 warning(s))
  ERROR   backlog.md: scenario SESS-02.1 (Active session continues) of [SESS-02] is not covered by any story
  ERROR   backlog.md: scenario SESS-02.2 (Sign-out invalidates the token) of [SESS-02] is not covered by any story
```

A modified requirement replaces the whole requirement, so every one of its
scenarios must still be proven, on the lite track too. The story now covers
SESS-02.1, SESS-02.2 and SESS-02.3; their tests already exist. With
`Plan approval: full` (the default), a lite plan needs no separate approval:

```text
$ S phase idle-reason-code sprint
== gate scrum -> sprint: PASS (0 error(s), 0 warning(s))
idle-reason-code: phase scrum -> sprint
next: Start sprint 1: `sprint-start idle-reason-code 1` (skill: specmaker-sprint).
```

## 3. A skip while a change is in flight

Before the sprint starts, someone fixes a misleading comment in
`src/notes/clock.py` and commits it. That's a skip, but the next
`sprint-start` refuses:

```text
$ S sprint-start idle-reason-code 1
specmaker: code outside specmaker/ changed since the last checkpoint (design approval, 880c25ed9e), before implementation was allowed to start:
  src/notes/clock.py
Revert it (or commit/stash unrelated work elsewhere), or a person accepts it: `sprint-start idle-reason-code 1 --accept-prior "<reason>"` (a human gate).
```

specmaker can't tell a harmless comment from code written ahead of an approved
plan, so it asks a person. Alex looks at the diff and accepts it, with the
reason on record:

```text
$ S sprint-start idle-reason-code 1 --accept-prior "comment-only fix in clock.py, no behaviour change" --by Alex
idle-reason-code: sprint 1 active with S1
```

The same check runs at every `sprint-start`. Between a design's approval (or a
sprint's sign-off) and the next `sprint-start`, code may not change unless a
person accepts it. A skip fix lands most smoothly while no change is waiting
for its next sprint. Otherwise, expect this question.

## 4. The lite change finishes like any other

The sprint is one line of code and one test assertion. Then the evidence
counts as much as on the full track:

```text
$ S gates idle-reason-code 1
--> unit tests: PYTHONPATH=src python3 -m unittest discover -s tests
    PASS
--> byte-compile: python3 -m compileall -q src
    PASS
PASS - recorded in reviews/sprint-01-gates.json

$ S signoff idle-reason-code 1 --by Alex
== sign-off sprint 1: PASS (0 error(s), 0 warning(s))
idle-reason-code: sprint 1 signed off by Alex (via chat)

$ S archive idle-reason-code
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
$ S new share-notes --track full
created specmaker/changes/share-notes/ (track=full, phase=ideate)
record: docs/design/decisions/share-notes.md

$ S status share-notes
# share-notes - Share notes
...
  next: Settle sections 1 to 5 of the record with the user (skill: specmaker-ideate), then `phase share-notes propose`.
```

It starts with the ideate conversation, which settles sections 1 to 5 of the
record. The gate holds until each has an answer:

```text
$ S check share-notes record
== record: FAIL (11 error(s), 0 warning(s))
  ERROR   record: '### Problem' in section 1 (Why) is empty; if it doesn't apply, write 'none' with the reason
...
  ERROR   record: section 2 (Impact) is empty; if nothing applies, write 'none' with the reason
...
```

On either track, a story too large for one person to review safely is refused.
The agent's first draft puts all of sharing into one story:

```text
$ S check share-notes backlog
== backlog: FAIL (2 error(s), 0 warning(s))
  ERROR   backlog.md:5 S1: XL (8 points) is too large to review safely: split the story
...
```

Before its first sprint, a person also approves the plan (`approve-plan`).
[The unknowns walkthrough](walkthrough-unknowns.md) follows this change to the
archive: a probe answered before the lock, a spike planned first, and one
unknown nobody listed. [The first walkthrough](walkthrough.md) tells an earlier
full-track change from start to end.

## 6. Started on the wrong track

A track can change until the design is accredited. Here, a change started as
lite turns out to need the full track:

```text
$ S new note-templates --track lite
created specmaker/changes/note-templates/ (track=lite, phase=propose)

$ S set note-templates track full
note-templates: phase propose -> ideate, because the full track opens with sections 1 to 5 (skill: specmaker-ideate)
note-templates: track = full

$ S status note-templates
# note-templates - Note templates
  track full, phase IDEATE, human gates: chat
...
  next: Settle sections 1 to 5 of the record with the user (skill: specmaker-ideate), then `phase note-templates propose`.
```

The phase follows the track. The full track opens with the ideate
conversation, so the change goes back to ideate. What its record says already
stays, and is reviewed again. A change that finished ideate before stays in
propose. Going the other way, a full
change still in ideate moves to propose, because the lite track has no ideate
phase. After accreditation the track is fixed; `amend` reopens the design
first.

## Choosing, in short

- **Check the master before calling anything a skip.** `S spec <ID>`
  shows the requirement in one command. If the request contradicts it, it's
  lite at least.
- **Lite is lighter in design, not in evidence.** It drops the ideate phase
  and the plan approval. It keeps IDs, a human verdict, gates, a verifier and a
  sign-off.
- **A modified requirement brings all its scenarios.** The backlog proves the
  whole requirement again, not only the scenario that changed.
- **Full is for uncertainty.** New capabilities, data, permissions and
  infrastructure get the conversation, the full record and the wider review.
- **Skip fixes and running changes meet at `sprint-start`.** Code that changed
  since the last checkpoint needs a person's `--accept-prior`, or a revert.

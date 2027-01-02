# Deviations and change requests

**During a sprint, a file outside the plan must change** (for example, a shared
fixture). The agent asks you, then adds it under `## Deviations` in the sprint
file before editing it. `sign` shows you each one, and it becomes part of what you sign:

```markdown
## Deviations
- [x] `tests/conftest.py` - shared FakeClock fixture also used by test_notes.py (L-007)
```

If an undeclared file changed, `ask` refuses:

```text
ERROR   boundary: src/unplanned.py changed but is outside the sprint's task files; revert it
        or record it under '## Deviations' in sprints/sprint-01.md
```

**The build needs a design decision the record did not make.**

- If it is invisible from outside (a private helper's name, the order of internal
  steps), the agent decides and records it as `- [x]`. In deployment,
  configuration and pipeline files no setting counts as invisible.
- If anything is observable, or it contradicts the record or the master, the
  agent stops, records `- [ ] <question>`, and asks you. An open `- [ ]`
  deviation blocks the signature.

## Change requests: when someone asks for something different

Requests that arrive mid-implementation and edit the design straight away are
the main reason spec-driven projects drift. Specmaker handles them in four
steps: **record**, **freeze**, **batch**, and **apply deliberately**. The full
strategy: `specmaker guide requests`.

```mermaid
flowchart LR
  R[1 · record<br/>parked] --> F[2 · freeze<br/>the sprint goes on] --> T[3 · triage together<br/>at the end of the sprint]
  T --> K0[class 0<br/>detail: just do it]
  T --> K1[class 1<br/>plan: backlog]
  T --> K2[class 2<br/>design: amend]
  T --> K3[class 3<br/>new scope: another change]
```

**1. Record it.** It is parked, and nothing else changes.

```text
You:   Support says night-shift teams get signed out mid-shift. The 12-hour lifetime should be
       configurable per team.
Agent: Recorded as CR-001 (parked). Sprint 2 is active and frozen, so it will be triaged with
       the other requests at the sprint boundary. Continuing with T2.2.
```

```bash
specmaker cr add idle-session-timeout --title "Lifetime configurable per team" --by "Support (Priya)" \
  --reason "Night-shift teams get signed out mid-shift"
# CR-001 recorded as PARKED: requests/CR-001.md
# sprint 2 is active and frozen: this request waits for the sprint boundary. Keep building.
```

Mark a request `--blocker` only when continuing would build something known to
be wrong (a legal or security finding, or a requirement that contradicts reality).
Blockers are triaged at once. Everything else waits. During a sprint, the
script refuses to accept a non-blocker into the backlog or design:

```text
ERROR   request: sprint 2 is active: CR-001 can only be rejected or deferred now. ...
```

**2. Triage together at the sprint boundary.** After the signature, the agent goes
through all parked requests (`specmaker cr list`). For each one it fills
`requests/CR-NNN.md`:

- goal fit
- the two questions: does it change observable behaviour, and is it needed
  for the current goals?
- the **class**:
  - 0: implementation detail
  - 1: plan change → backlog
  - 2: design change → amend
  - 3: new scope → defer to a new change
- impact, options, and a recommendation

```bash
specmaker impact idle-session-timeout --reqs SESS-03
```

```text
| Requirement | Scenarios | Stories (sprint: status) | Files (from tasks) | Tests |
|---|---|---|---|---|
| SESS-03 | SESS-03.1 | S2 (S2: signed-off) | src/notes/session.py<br>tests/test_session.py | tests/test_session.py |
...
```

You decide each request: reject, defer, backlog or amend. Several requests
with the same outcome go in one question, which you sign:

```bash
specmaker ask idle-session-timeout request CR-001 --outcome amend --class 2 --reason "Serves G2; night shift exceeds 12h"
```

**3. Take back work the change makes wrong (optional).** You sign that too.

| `ask <id> rewind --to` | Takes back |
|---|---|
| `head` | uncommitted changes only |
| `sprint:N` | sprint N and every later one |
| `change` | all sprints |

`ask` lists each file it restores or deletes. Only files of these sprints are touched:
`specmaker/`, `docs/design/` and teammates' work stay. `sign` first saves everything as it is,
uncommitted work included, in a branch `specmaker-backup/<change>/<timestamp>`. Then it restores
the files and commits. History is not rewritten, and the tasks of these sprints are open again.
A file that another change signed on the same branch goes back to what that change signed.

```bash
specmaker ask idle-session-timeout rewind --to sprint:2 --cr CR-001 --reason "The lifetime is per team now"
specmaker sign idle-session-timeout
# backup branch: specmaker-backup/idle-session-timeout/20261125-083000 (`git checkout <branch> -- <file>` brings a file back)
# sprint 2 is taken back; the tasks are open again
```

It refuses when the sprint is merged already, when another change has signed one of the files
since this work began, or when a teammate changed one of the files on
main. Skip the rewind when existing code can be adapted: the new approval reopens the
affected sprints anyway.

**4. Apply through the design, then approve again.**

```bash
specmaker amend idle-session-timeout --cr CR-001 --to propose --reason "CR-001: per-team lifetime"
```

- Use `--to ideate` when the request changes goals, scope or the solution's
  shape (sections 1 to 5).
- Use `--to propose` for behaviour, interfaces or data inside the same shape
  (sections 6 to 8).

The agent then works through the usual phases:

1. Update only the affected design sections.
2. All reviewers of the preset read the design again, with a list of what changed since
    the approved version.
3. Re-plan the affected stories (`specmaker impact idle-session-timeout` shows what changed).
4. `ask design`, and you sign. On lite, you say yes in chat again.

The approval compares the design with the one that was approved before, and reopens
each signed sprint with a story that covers a changed requirement, names a changed decision, page block or contract in its
line `Design`, or depends on a story that opens again. `ask` lists these sprints before you sign. If a story is
right as it is, the agent can say so with a reason in the table of section 2, and you see that row too; a changed
requirement always opens it. A reopened sprint runs again **before**
any later one, with fresh gates, a new verifier round and a new signature. Its files are
named after the run, such as `sprint-02-run2-gates.json`; the signed ones never change.

A mistake in the design that shows up while you review a sprint needs no request: reject the
sprint, say that the design is wrong, and that decision allows one `amend`.

**Guard rails that keep noise down**

- During a sprint, only blockers can be accepted.
- A change has three amendments. Beyond them, you sign each one (`ask <id> amend --over-budget --reason "..."`). Repeated
  amendments usually mean that the approach was wrong; consider a new change from ideate.

The script also blocks a few things outright:

- a new sprint while a request decided as `amend` is not yet applied
- retro while any request is still parked or unapplied
- an amendment that neither names its accepted requests (`--cr`) nor follows a rejected
  sprint or design

Retro reports request counts by outcome and source, so you can see where the
churn comes from.

## Two changes that touch the same requirement

`specmaker check <id> design` warns you:

```text
WARN    record: [SESS-02] is also touched by open change(s) other-change;
        agree an order (`Needs` in the roadmap) before both are archived
```

Choose an order:

```markdown
| other-change | ... | Must | idle-session-timeout | Changes the same requirement | Low | 1 |
```

The design of `other-change` is then approved only when that of `idle-session-timeout` is signed. If it
was approved before, `sprint-start` and `archive` refuse it because of **base drift**: the block it
modifies changed underneath it. The agent then records that as a change
request (`cr add`), you decide it as `amend`, and the agent runs `amend --cr`, updates section 8
against the current text, and has it reviewed and approved again. Nothing is lost silently.

**Working in parallel** needs branches, one for each change. Directly on main, a second design
isn't approved while another change is approved and not archived, and no sprint starts while
another change has an active one.

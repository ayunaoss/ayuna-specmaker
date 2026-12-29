# Change Requests

Specs only help if they stay stable long enough to build against. Requests that
arrive mid-implementation and edit the design straight away turn the specs into
a record of whoever spoke last. Specmaker controls change requests in three
ways:

- **When** a request may change anything: intake, the sprint freeze, and
  batched triage.
- **How far** it reaches: a class decides where it re-enters the workflow.
- **What happens to work already built:** impact analysis, an optional rewind,
  and sprints that run again after the new approval.

## 1. Intake: record, never edit

Whatever the source (stakeholder, user, reviewer, or something you noticed
yourself), a request that would change scope, behaviour, the design or the
plan of a running change is first **recorded**:

```bash
specmaker cr add <id> --title "<short title>" --by "<who asked>" --reason "<their words>" [--blocker]
```

`--by` is **who asked**, in the user's words ("Product", "Security (Dana)").
If it's unclear, ask; never record a placeholder like "user". This creates
`requests/CR-NNN.md` from a template, with status **parked**.
Recording does not edit the design record, contracts or backlog. Tell
the user it is parked and keep working on the current task.

Mark `--blocker` only when continuing would build something known to be wrong:

- a legal or security finding
- a requirement that contradicts reality
- a dependency that disappeared

"Important" and "the boss wants it" are not blockers.

Small things are not change requests. Fixing a typo in a comment, or a local
implementation choice inside the file boundary, is a deviation or simply the
work (class 0, below).

## 2. Sprint freeze and batched triage

While a sprint is active (`project.md` → `Sprint freeze: on`, the default):

- Non-blocker requests can only be **rejected** or **deferred**. The script
  refuses to accept them into the backlog or design until the sprint boundary.
- **Blockers** are triaged at once (section 3), with the user, and may stop the
  sprint.

At the **sprint boundary** (after the signature, before the next `sprint-start`),
triage every parked request **together**, in one sitting. Batching lets
related requests merge, lets conflicting ones be weighed against each other,
and costs one amendment and one re-review instead of one each. `status` lists
what is parked, and `next` points here.

## 3. Triage one request

For each request, fill its `requests/CR-NNN.md`:

1. **Goal fit:** which goal in section 1 does it serve?
2. **Two questions:**
   - Q1: does it change anything observable from outside (a scenario, a
     contract, a decision)?
   - Q2: is it needed to meet the current goals?
3. **Class:** answer Q2 first. A request not needed for the current goals is
   class 3, whatever Q1 says.

| Class | Test | Outcome | Path |
|---|---|---|---|
| 0: Implementation | Q2 yes, Q1 no; stays within the file boundary | not a CR: do it in the sprint, or note a deviation | sprint |
| 1: Plan | scenarios unchanged; order, size or split of work changes | `backlog` | edit `backlog.md`, `check <id> backlog` |
| 2: Design | Q1 yes and Q2 yes | `amend` | rewind if needed → `amend --to ideate\|propose` → review → re-plan → approve → re-build |
| 3: New scope | Q2 no | `defer` | a new change (`new <id>`); a row in the roadmap if one needs the other |

**Reject** is a valid outcome for any class: say why, in a sentence the
requester would accept.

4. **Impact:** run `impact <id> --reqs <REQ-IDs>` and paste or link the result.
   It follows each changed requirement to its scenarios, the stories that cover
   them (and their sprint's status), the files those stories touch, and the
   tests that name the scenarios. It also lists the signed sprints that
   will reopen and suggests a rewind point.
5. **Options and recommendation:**
   - **reject**
   - **defer**
   - **the cheapest acceptable way in:** where it re-enters (backlog, propose or
     ideate), and what code, if any, must be discarded

Then put the decision to the user (`guide deciding`):

```bash
specmaker ask <id> request CR-003 [CR-004 ...] --outcome reject|defer|backlog|amend --reason "<why>"
```

A person signs it. Several requests with the same outcome go in one question.

A **rejected sprint or design** needs no request: when the person says that the design
is wrong, that decision allows one `amend`.

## 4. What the script enforces

| Rule | Enforced by |
|---|---|
| Non-blockers cannot be accepted while a sprint is active | `ask request`, `amend` |
| No sprint starts while a request is parked or an accepted one isn't applied | `sprint-start` |
| An amendment names the accepted requests it applies, or follows a rejection that calls the design wrong | `amend` |
| Every edit of the design is reviewed, and nothing gets weaker unless the user accepts it by name | `phase scrum`, `ask design`, `phase sprint --agreed` |
| A pure wording fix needs one review and one signature, reopens nothing, and changes no ID | `ask design --wording-only` |
| Reopened sprints need fresh gates, a new verifier and a new signature | `ask sprint` |
| No parked or unapplied request may remain at retro or archive | `phase <id> retro`, `archive` |

## 5. Talking to requesters

- Acknowledge the request and say what happens next: "Recorded as CR-004.
  Sprint 2 is frozen, so it will be triaged with the others on Friday."
- Never promise an outcome before the human decision.
- Report decisions with their reason, and point deferred requests to the change
  that will carry them.

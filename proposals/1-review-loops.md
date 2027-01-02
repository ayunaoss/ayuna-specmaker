# Proposal 1: reviews that end

> **TL;DR** The first review stays as deep as it is. After it, the script, not the agent, decides when a review
> ends. A finding can block only if it names what it breaks. Clear defects are fixed together instead of one by
> one, and three failed verifications always stop the sprint.

- Status: approved and built, 2027-01-02. What holds now is in `docs/design.md`, sections 5.1 and 5.2
- Changed `docs/design.md` sections 4.3, 5, 5.1, 5.2 and 6.1
- Independent of proposal 2, and can be built first

## 1. The problem

Experienced architects reported three things. Each was checked in throwaway projects, with reviewer reports written
by a script. That shows what the tool allows, not how often it happens.

| Feedback | What the check found |
|---|---|
| It loops in design and in implementation | Nine re-review rounds were accepted, each with a new, unrelated Blocker. The limit of two is only a printed note. Seven verifier FAILs in a row were not counted |
| It is creative instead of resolving issues | "Consider adding a Redis cache and an admin dashboard", marked Blocker and without evidence, stopped a change. So did a Blocker that was only a question |
| It should move faster | A one-word edit needed two fresh reviewers. Each fix needs its own approval, and each round its own go-ahead, in autopilot too |

## 2. Goals and non-goals

- G1: Every review, of design or code, ends within a fixed number of rounds or stops for a person's decision.
- G2: Nothing blocks unless it names what it breaks.
- G3: A person is asked only what a person must decide, and as one list.

**Not goals:** fewer reviewers, a shallower first review, or skipping the review of an edit. D11 (depth is never
cut) and D18 (every design change is reviewed) stay. So does N19: an amendment runs all reviewers again.

## 3. Design reviews

### 3.1 Rounds

| Round | Who | What can block |
|---|---|---|
| 1 | The whole preset, as today | Any valid finding (section 4) |
| 2 and 3 | As today: consistency, whoever raised what was fixed, and zoom-out if the preset has it | An earlier finding that isn't fixed, and a defect caused by the last edit |
| 4 and later | Only after a decision by the user | The same |

Reviewers still read the whole design in every round. What changes is what becomes of something they find late.

Each Blocker or Major of round 2 or later has a line `Origin`:

| Origin | Means | The script checks |
|---|---|---|
| `earlier <report>#G<n>` | That finding isn't fixed | The finding exists |
| `edit <item>` | The last edit caused it | The item changed since the previous round |
| `late` | It was there before, and nobody saw it | Nothing |

**A late finding starts no round of its own.** It goes on one list for the user, who decides each: fix it now, carry
it into the plan as a story, or leave it with a reason. A late Blocker can't be left. Until the list is decided,
the design can't be approved, so nothing is hidden.

The list of changes gets a column that says which items changed since the previous round. Today it compares only
with the first reviewed version, the master or the last signature.

### 3.2 The stop

`check <id> --prepare-review` refuses a fourth round. It prints what is still open and the choices:

1. One more round: `--one-more "<the user's words>"`. It is valid for one round.
2. Settle what is open without an edit, as today: contest, escalate or carry it into the plan.
3. Return to propose or ideate, because the approach doesn't hold. The count starts again after new work there.
4. Drop the change.

The choice is a ledger entry, so the signature covers it, and `sign` shows the number of rounds.

### 3.3 Small edits

- **Nits never start a round.** They are collected and go in with the next edit that is needed anyway. If there is none, the
  user may take them all in one last wording edit, or leave them.
- **A wording edit needs consistency alone,** before the approval too. If it marks any item other than **same**, the edit is an
  ordinary one and gets an ordinary round. One wording edit per count doesn't use up a round.

## 4. Findings

### 4.1 What a blocking finding must say

```markdown
### G1 [Blocker] The expiry and the cookie disagree
- Evidence: doc:decisions/session-expiry.md#8
- Breaks: AUTH-01
- Origin: edit AUTH-01
- Problem: ...
- Suggested fix: ...
```

`Breaks` names one of these, and the script checks that it exists:

- a goal, requirement, scenario, decision, constraint or contract of the design
- a block of the master, or a rule in `project.md`
- a numbered rule of the reviewer's own guide, such as `rule:readiness-3`

For a Blocker or Major, `Evidence` is `doc:`, `code:` or `absent:`, never `question`. `absent:` needs a rule or a
requirement that asks for what is missing.

**A report with an invalid finding isn't complete.** The script says what is wrong, and the same reviewer
corrects it once. If it is still invalid, it blocks nothing, and it is shown to the user and by `sign`. So neither the
agent nor the script drops a finding in silence.

The script can't tell whether `Breaks` is true. It can only make an unrequested idea hard to present as a defect. The
agent can contest a wrong one, as today.

### 4.2 Reviewer guides that invite additions

| Guide | Today | Proposed |
|---|---|---|
| critic | "the first bottleneck at 10x load" | Checks load only against a budget that a goal, requirement or constraint states. If none does, one question to the owner |
| security | Suggests a scenario for each Blocker or Major | Only for an entry point, data or permission that this change adds or changes |
| readiness | Every open choice is a Blocker | A Blocker when the choice can be observed from outside the file, or the design fixes names or values of its kind. A private detail is left to the builder |
| all | Measured against "your persona's standard" | Measured against numbered rules of that guide |

The readiness change makes it agree with the verifier, which already says that "a private helper, or a detail nobody
outside the file can observe, is not extra".

## 5. Fixing what was found

| Kind of fix | Who decides |
|---|---|
| **Clear:** removes the defect, and changes no goal, non-goal, requirement, scenario, decision, contract, dependency, limit, unknown or file boundary | The agent applies it |
| **Any other** | The user, in one list with a recommendation for each. They can open any entry and discuss it |

The script compares the texts to see which kind it was. If the agent edited something on the protected list, the next
`--prepare-review` refuses until the user's decision is in the ledger.

- The user sees all clear fixes together, before the approval, with their text before and after.
- Every fix is still reviewed, and the marks same, stronger and weaker stay.
- A fix adds no scope, as today.

## 6. Code verification

1. **`gates` counts by itself.** When the code changed after a report with a Blocker or an unaccepted Major, that report
   is a failed attempt, once. The agent no longer has to record it.
2. **Three failed attempts stop the sprint,** as for gates and stories today. `gates` then writes no new instructions until
   the user decides and `attempt <id> verifier --resume "<words>"` records it.
3. **A later verifier gets the earlier report.** It first verifies the whole sprint on its own, as today, and then
   marks each earlier finding as fixed or open. It gets the findings, not the author's reasons, so C3 holds.
4. New findings of a later verifier still count, because each compares the code with the signed design.

## 7. Fewer stops in between

| Moment | Guided | Autopilot |
|---|---|---|
| Start of a review | Asked once, for up to three rounds | Not asked |
| Clear fixes | Shown together | Shown together |
| Next sprint after a signature | Asked | Starts |
| Impact, other fixes, weaker items, design, each sprint | A person, always | A person, always |

Guided stays the default. The signatures don't change.

## 8. Earlier decisions that this changes

| Today | Proposed | Why |
|---|---|---|
| "FIX: you propose the exact edit; the user approves it" | Clear fixes are applied and shown together | One question per defect is most of the waiting |
| Blockers and Majors "one at a time" | One list | The same decisions, in one answer |
| A new Blocker blocks in any round | In round 2 or later, an unrelated one goes to the user's list | Otherwise a review can't end |
| "every open decision is a Blocker" (readiness) | Only if it can be observed, or the design fixes its kind | It contradicts the verifier's rule |

## 9. Limits

- A reviewer can write `Origin: edit` for something old. The script then checks only that the item changed.
- A careless reviewer misses things in round 1, and no rule about rounds repairs that. Late findings show how often it happens,
  so the retro reports their number.
- The user's words for one more round are recorded by the agent, like the confirmation of the impact.

## 10. Proof

| ID | Test |
|---|---|
| R1 | A new, unrelated Blocker in each round: the fourth round is refused, and the late ones are on the user's list |
| R2 | A late Blocker that nobody decided: the design can't be approved |
| R3 | A Blocker without evidence, with `question`, or with a `Breaks` that doesn't exist: the report is incomplete. After one correction it blocks nothing and `sign` shows it |
| R4 | `Origin: edit` with an item that didn't change is refused |
| R5 | A fix that touches a requirement without a decision of the user: the next round is refused |
| R6 | Only Nits are open: no round is due |
| R7 | Three FAILs, each followed by a code change and without `attempt`: the next `gates` stops |
| R8 | One report is never counted twice, and a changed line after a clean PASS isn't a failure |
| R9 | Round 1 has the same reviewers and reads the same files as in 1.0 |
| R10 | The sample change of the walkthrough has no more signatures than before |

## 11. What has to change with it

`docs/design.md`; `docs/reference/reviews.md`, `phases.md`, `commands.md` and `troubleshooting.md`; `docs/guide.md` and both
walkthroughs; the guides `converging`, `reviewing`, `deciding`, `accredit`, `verify` and all reviewer guides; the example
project, if its reports are to show the new lines.

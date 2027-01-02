# Sizing and Delivery Limits

Agents write code quickly; people review it slowly. So specmaker sizes work by
the **human effort to review and verify it**, whatever the agent's speed, and
sets four limits. The appetite and the sprint capacity are starting points: adjust
them from retros. The other two are fixed. The script enforces them all.

## Where the levels live

| Agile level | In specmaker | Sized by |
|---|---|---|
| Epic | a milestone in `docs/design/roadmap.md` (`guide roadmap`) | nothing: it is a goal, not an estimate |
| Feature | a change: its own record and approval | its **appetite**, in sprints |
| Story | `#### S1` in `backlog.md` | XS to L |
| Task | `T1.1` under a story | nothing: done or not done |

A change without a roadmap is a Feature without an Epic, which is fine. A feature's row
in the roadmap says how many sprints it may take; more than three means split it. A large
backlog may still group its stories under `## E1` and `### F1` headings.

## Story sizes

| Size | Points | Review effort (a guide) | Typical story |
|---|---|---|---|
| XS | 1 | up to 2 hours | A config value, one isolated part |
| S | 2 | half a day | One module or endpoint with plain tests |
| M | 3 | a day | Several files in one or two layers, some edge cases |
| L | 5 | two days | Crosses boundaries; the most one review can carry |
| XL | 8 or more | three days or more | Refused: split it |

- Write `- **Size**: M`. A team that keeps points writes `- **Points**: 3`
  instead: 1, 2, 3 and 5 are read as XS, S, M and L. 8 and 13 are XL.
- The effort column helps people choose. Nobody tracks hours against it.
- Points leave out the effort of writing code. A team whose people write much of
  it sets its own `Sprint capacity` to allow for that.
- `check <id> backlog` refuses a size that is too small for the files and contracts
  the story's tasks touch.

## What the review is

| Size | Before signing, a person |
|---|---|
| XS, S | checks the evidence: gates, trace, verifier report, deviations and demo |
| M, L | does the same, and **reads the story's diff** |

The reader is the person who signs. `ask <id> sprint N` prints a `git diff` command
for each M and L story, and `sign` asks for each one whether its code was read; it can't
be approved otherwise. The diff starts before the change's first
code, so it may repeat code read in an earlier sprint. A story counts with the
larger of its size now and when the sprint started. An agent's
review does not count as this reading.

## The four limits

| Limit | Value | Set in | When it is reached |
|---|---|---|---|
| Appetite: sprints per change | 3 on the full track, 1 on lite | `new --appetite N`, `set <id> appetite N` | The plan is refused. Cut it, or the user raises the appetite. After the approval, a new one is signed: `ask <id> design` |
| Capacity: points per sprint | 8 (for example one L and one M) | `project.md` → `Sprint capacity`; `backlog.md` may state less. On lite: 5 | The plan is refused: move or split stories |
| Failed attempts at one problem | 3 | Fixed | The agent stops and asks |
| Hours of work on one story | 6, or a spike's own limit if that is lower | Fixed | The agent stops and asks |

A missing or unreadable setting means the value above, never "no limit".

## The stop rule

```bash
specmaker attempt <id> S3                       # when you go on with story S3 after a break
specmaker attempt <id> S3 --failed "<what you tried, and what still fails>"
specmaker attempt <id> S3 --wait "<what you need, and from whom>"
```

- A failed attempt is a fix that was meant to work and did not. The failing
  tests you write first are not failed attempts.
- `gates` counts by itself: the same gate failing three times in a row stops it.
  A verifier report with a Blocker or Major counts once the code changed after it, and three stop the sprint.
- Only stories have an hours limit; `gates` and `verifier` count failures.
- Three failures is the main guard; the hours are a backstop. They are clock time
  from the start of the story less any time spent waiting for a person. `sprint-start`
  starts the first story's clock; `next --done` stops it with the last task and starts the next.
- Before you end your turn with a story unfinished, or while a person does an
  `owner: human` task, run `--wait`: the clock stops until your next `attempt`
  on the story. Never use it while you are working.
- On STOP, don't try again, start another story to get around it, or weaken a
  test. Tell the user what was tried, what still fails and the options (a hint,
  a smaller story, a change to the design), and end your turn.
- Only after the user answers:
  `attempt <id> S3 --resume "<what they decided>"`. The counts start again, and
  the ledger keeps the decision. `ask sprint` refuses while anything is stopped.

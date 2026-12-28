# Sizing and Delivery Limits

Agents write code quickly; people review it slowly. So specmaker sizes work by
the **human effort to review and verify it**, whatever the agent's speed, and
sets four limits. The numbers are starting points: adjust them from retros. The
script enforces them for changes created by version 0.5.0 or later. Older
changes keep their points, epics and checks.

## Where the levels live

| Agile level | In specmaker | Sized by |
|---|---|---|
| Epic | a milestone in `specmaker/roadmap.md` (`roadmap.md`) | nothing: it is a goal, not an estimate |
| Feature | a change: its own HLD, LLD and approval | its **appetite**, in sprints |
| Story | `#### S1` in `backlog.md` | XS to L |
| Task | `T1.1` under a story | nothing: done or not done |

A change without a roadmap is a Feature without an Epic, which is fine. A large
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
- `check backlog` warns when a size looks too small for the files and contracts
  the story's tasks touch.

## What the review is

| Size | Before sign-off, a person |
|---|---|
| XS, S | checks the evidence: gates, trace, verifier report, deviations and demo |
| M, L | does the same, and **reads the story's diff** |

The reader is the person signing off, or someone they name. `check <id>
sprint:N` prints a `git diff` command for each M and L story, and signing
confirms that their code was read. The diff starts before the change's first
code, so it may repeat code read in an earlier sprint. A story counts with the
larger of its size now and when the sprint started. An agent's
review does not count as this reading.

## The four limits

| Limit | Default | Set in | When it is reached |
|---|---|---|---|
| Appetite: sprints per change | 3 on the full track, 1 on lite | `new --appetite N`, `set <id> appetite N` | The plan is refused. Cut it, or a person raises the appetite. Once the design is approved, changing it is a human gate |
| Capacity: points per sprint | 8 (for example one L and one M) | `project.md` → `Sprint capacity`; `backlog.md` may state less | The plan is refused: move or split stories |
| Failed attempts at one problem | 3 | `project.md` → `Max failed attempts` | The agent stops and asks |
| Hours of work on one story | 6 | `project.md` → `Max hours per story` | The agent stops and asks |

A missing or unreadable setting means the default, never "no limit".

## The stop rule

```bash
python3 $SM/scripts/specmaker.py attempt <id> S3                       # when you begin story S3, or go on with it
python3 $SM/scripts/specmaker.py attempt <id> S3 --failed "<what you tried, and what still fails>"
python3 $SM/scripts/specmaker.py attempt <id> S3 --wait "<what you need, and from whom>"
```

- A failed attempt is a fix that was meant to work and did not. The failing
  tests you write first are not failed attempts.
- `gates` counts by itself: the same gate failing three times in a row stops it.
  A verifier FAIL is recorded with `attempt <id> verifier --failed "<findings>"`.
- Only stories have an hours limit; `gates` and `verifier` count failures.
- Three failures is the main guard; the hours are a backstop. They are clock time
  from the first `attempt` on the story less any time spent waiting for a person.
  The clock of a finished story stops at the next `gates` or `attempt`.
- Before you end your turn with a story unfinished, or while a person does an
  `owner: human` task, run `--wait`: the clock stops until your next `attempt`
  on the story. Never use it while you are working.
- On STOP, don't try again, start another story to get around it, or weaken a
  test. Tell the user what was tried, what still fails and the options (a hint,
  a smaller story, a change to the design), and end your turn.
- Only after the user answers:
  `attempt <id> S3 --resume "<what they decided>"`. The counts start again, and
  the ledger keeps the decision. Sign-off is refused while anything is stopped.

## Issue trackers

`export` gives every story both a `size` and its `points`, so either can be
mapped. When the backlog has no epic or feature headings, it adds the roadmap
milestone as the Epic and the change as the Feature (changes created by 0.5.0
or later).

| Tracker | Points go to | Size goes to |
|---|---|---|
| Azure DevOps | Story Points (Agile process), Effort (Scrum) or Size (CMMI) | a tag or custom field |
| GitHub Projects | a number field, such as Estimate | a single-select field, such as Size |
| Jira | Story Points | a label or custom field |

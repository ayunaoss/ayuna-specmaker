# Scrum: the plan, and the approval

**Goal:** a backlog and sprint plan that cover the whole design and nothing else, approved by a person.

## 1. Ingest

- Read the record (especially sections 6 to 8) and the ledger. Every `CONDITION` entry in the ledger must become a story
  or a task that names its `L-NNN`.
- Run `trace <id>` to list all scenario IDs that need coverage.
- Ask the user two things, one at a time:
  - Sprint capacity in points: how much they can review and sign in one sprint. The default is `project.md` →
    `Sprint capacity` (8); a lite change has one sprint of at most 5.
  - Who does the work (agent, humans, or both). If people write much of the code, capacity must allow for that too:
    points count only review. Tasks that need a human, such as credentials, vendor accounts or manual QA, get
    `owner: human`.

## 2. Structure

Write `changes/<id>/backlog.md` in the form that `guide backlog-template` prints. How to slice stories:
`guide stories`.

- The **epic** is the roadmap milestone, and the **feature** is this change (`guide sizing`). A backlog needs neither
  heading. Only a large one groups its stories under `## E1 - ...` and `### F1 - ...`.
- **Stories** (`#### S1 - As a <role>, I want <capability>, so that <benefit>`) are vertical slices that a user or client
  can observe. Each story has:
  - `**Covers**`: the scenario IDs it makes pass. These are its acceptance criteria. Do not restate the scenarios; the
    IDs point to them.
  - `**Design**`: the parts of the record it builds, which `next` prints when its turn comes: decisions (`D2`),
    requirements (`EXP-01`), a group of a page (`billing/export Data`), a contract (`billing/api`), or `Build` for section 7. Every decision and every block
    that is new or changed needs a story that names it: `check` refuses a plan that leaves one out.
  - `**Size**` (XS, S, M or L; `guide sizing`), `**Priority**` (MoSCoW) and `**Depends**`: the stories whose results it
    uses, or `none`. A team that keeps `**Points**` may use them.
  - `**Type**`: `story` (the default), `enabler` (infrastructure or a refactor the stories need) or `chore`. Only
    non-story types may cover no scenario.
  - `**Repairs**`: the scenario under Must keep working that is broken now and passes from this story on.
  - `**Removes**`: requirement IDs this story deletes (`removed` in section 8). Its tasks delete the code and the tests
    that name the old scenarios. Every removed requirement needs such a story.
- **Tasks** (`- [ ] T<story>.<n> <imperative> - files: <paths> - needs: T1.1`, or `needs: none`) are concrete steps: one
  clear action whose result can be checked. The paths must come from the file boundary (`check` refuses any other), and
  lie in a component or a shared path. A task asks for nothing the design lacks. Every user of a breaking
  contract gets a task that updates it in this change. Start each behaviour story with a task that writes the failing
  tests for its scenarios, named with their IDs. If something that must keep working has no test, writing it is the first
  task.

Number IDs in order through the file, and never renumber after the sprint phase has started.

## 3. Estimate and plan

- Size each story by the effort to review and verify it, not to write it. XL is refused: split it.
- **Stay within the appetite**, the sprints agreed for this change (`status`). If the design needs more, say so and let the
  user cut scope or raise it. Never add a sprint for work nobody approved.
- **Risky stories early.** The script orders a sprint's stories: needs, then priority, then the plan. A wrong need is
  corrected, never worked around.
- Fill in the `## Sprint Plan` table. Map the record's phases to sprints in order. Keep dependencies in the same or an
  earlier sprint. What a component needs is built before it, here too. Stay within capacity (`check` refuses more); it is a ceiling, not a target. Each sprint has a goal that
  a person can demo.
- Stories marked `Won't` stay in the file, out of the plan, as a record of what was dropped.

Run `check <id> backlog` and fix every error (coverage, sizes, limits, files, dependencies, plan). Then review the plan with
the user: the sprint goals, the load against capacity and appetite, and the riskiest story. For an issue tracker:
`guide trackers`.

## 4. The approval

Implementation never starts from an incomplete or unapproved plan. Then one decision covers **the design, the plan and the
appetite**. Show the user the record's path, the review result, each item marked weaker, the stories with their sizes, and
the sprints. What the feature `Needs` must be signed by now, and a spike answered; building waits until it is archived on main.

- **Full:** run `ask <id> design`, with `--accept weaker:<item> "<their reason>"` for each weaker item they accept. Code from before the approval
  is reverted, or the user accepts it: `--accept early-code:all`. It
  repeats every check and says what is missing. Then the person signs (`guide deciding`) and you commit the decision on
  its own. Then `phase <id> sprint` (in guided mode, ask first).
- **Lite:** ask in chat: "Shall I build this?" End your turn. On a clear yes, run
  `phase <id> sprint --agreed "<their exact words>"`. No signature is needed yet: the one after the sprint covers the design
  too. If the script says that lite isn't enough, tell the user why and run `set <id> track full`.

The design is locked from now on. On a rejection, a wrong plan stays here and a wrong design goes back to propose; correct it
and ask again. Tell the user that each sprint ends with their signature, then run `next <id>`.

## Changing the backlog later

Re-planning by the team between sprints is fine: `guide stories`. After an amendment: `guide amending`.

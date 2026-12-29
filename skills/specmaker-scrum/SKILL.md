---
name: specmaker-scrum
description: >-
  Specmaker scrum phase. Breaks an accredited design into an agile backlog
  (user stories with acceptance criteria tied to spec scenario IDs, and tasks
  with exact file boundaries), sizes it by review effort, and plans sprints that
  follow the design's implementation phases. Exports to issue trackers. Use when
  a specmaker change is in the scrum phase, or the user asks to plan, break down
  or estimate the work for one.
license: MIT
compatibility: Requires the specmaker skill installed alongside (shared references).
metadata:
  author: ayuna
  version: "0.5.0"
---

# Scrum: from design to backlog and sprint plan

**Goal:** `backlog.md`, which turns the reviewed design into work items that
satisfy three conditions:

- Every scenario is covered by a story.
- Every task names the files it touches and leaves no design decision open.
- The sprint plan follows the record's Phases (section 7), so each sprint ends
  with a buildable, tested system.

**Locate specmaker** (your harness may not say where this skill lives):

```bash
R=$(git rev-parse --show-toplevel 2>/dev/null || pwd); for d in "$SPECMAKER_HOME" "${CLAUDE_SKILL_DIR}/../specmaker" "$R/.opencode/skills/specmaker" "$R/.agents/skills/specmaker" "$R/.claude/skills/specmaker" "$R/.agent/skills/specmaker" "${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills/specmaker" "$HOME/.agents/skills/specmaker" "$HOME/.claude/skills/specmaker" "$HOME/.gemini/config/skills/specmaker" "$HOME/.gemini/antigravity/skills/specmaker" "$HOME/.gemini/antigravity-cli/skills/specmaker" "$HOME/.gemini/skills/specmaker" "$HOME/.codex/skills/specmaker" $(ls -d "${CLAUDE_CODE_PLUGIN_CACHE_DIR:-$HOME/.claude/plugins}"/cache/*/specmaker/*/skills/specmaker "$HOME"/.codex/plugins/cache/*/specmaker/*/skills/specmaker "$R"/.agents/plugins/*/skills/specmaker "$HOME"/.gemini/config/plugins/*/skills/specmaker 2>/dev/null | sort -rV); do [ -f "$d/references/conventions.md" -a ! -e "$d/scripts" ] && { d=$(cd "$d" && pwd); case "$d" in "$R"/*) echo "${d#"$R"/}";; *) echo "$d";; esac; break; }; done
```

Call the printed folder `SM`; run `specmaker` from the project root (missing? `uv tool install git+https://github.com/ayunaoss/ayuna-specmaker`). If nothing prints, ask the user to install all seven specmaker skills side by side, or to set `SPECMAKER_HOME`. This skill's files: `$SM/../specmaker-scrum/`.

- Read `$SM/references/conventions.md` first.

## Steps

### 1. Ingest

- Run `status <id>`. The phase must be `scrum`.
- Read the record (especially sections 6 to 8) and the ledger. Every
  `CONDITION` entry in the ledger must become a story or a task that names its
  `L-NNN`.
- Run `trace <id>` to list all scenario IDs that need coverage.
- Ask the user two things, one at a time:
  - Sprint capacity in points: how much they can review and sign in one
    sprint. The default is `project.md` → `Sprint capacity` (8); a lite change has
    one sprint of at most 5.
  - Who does the work (agent, humans, or both). If people write much of the
    code, capacity must allow for that too: points count only review. Tasks that need a human, such
    as credentials, vendor accounts or manual QA, get `owner: human`.

### 2. Structure

Copy `assets/templates/backlog.md` to `changes/<id>/backlog.md`.

- The **epic** is the roadmap milestone, and the **feature** is this change
  (`$SM/references/sizing.md`). A backlog needs neither heading. Only a large
  one groups its stories under `## E1 - ...` and `### F1 - ...`.
- **Stories** (`#### S1 - As a <role>, I want <capability>, so that <benefit>`)
  are vertical slices that a user or client can observe. Each story has:
  - `**Covers**`: the scenario IDs it makes pass. These are its acceptance
    criteria. Do not restate the scenarios; the IDs point to them.
  - `**Size**` (XS, S, M or L; `sizing.md`), `**Priority**` (MoSCoW) and
    `**Depends**`: the stories whose results it uses, or `none`. A team that keeps
    `**Points**` may use them.
  - `**Type**`: `story` (the default), `enabler` (infrastructure or a
    refactor the stories need) or `chore`. Only non-story types may cover no scenario.
  - `**Repairs**`: the scenario under Must keep working that is broken now and
    passes from this story on.
  - `**Removes**`: requirement IDs this story deletes (`removed` in
    section 8). Its tasks delete the code and the tests that name the old
    scenarios. Every removed requirement needs such a story.
- **Tasks** (`- [ ] T<story>.<n> <imperative> - files: <paths> - needs: T1.1`, or `needs: none`) are concrete
  steps: one clear action whose result can be checked. The paths must come from the file boundary
  (`check` refuses any other), and lie in a component, if there is a system
  map. A task asks for nothing the design lacks. Every user of a
  breaking contract gets a task that updates it in this change.
  Start each behaviour story with a task that writes the failing tests for its
  scenarios, named with their IDs. If something that must keep working has no test,
  writing it is the first task.

Number IDs in order through the file, and never renumber after the sprint phase
has started.

### 3. Estimate and plan

- Size each story by the effort to review and verify it, not to write it. XL
  is refused: split it.
- **Stay within the appetite**, the sprints agreed for this change (`status`).
  If the design needs more, say so and let the user cut scope or raise it.
  Never add a sprint for work nobody approved.
- **Risky stories early.** The script orders a sprint's stories: needs, then priority,
  then the plan. A wrong need is corrected, never worked around.
- Fill in the `## Sprint Plan` table. Map the record's phases to sprints in order. Keep
  dependencies in the same or an earlier sprint. Stay within capacity (`check`
  refuses more); it is a ceiling, not a target. Each sprint has a goal that a person
  can demo.
- Stories marked `Won't` stay in the file, out of the plan, as a record of
  what was dropped.

### 4. Validate

Run `check <id> backlog` and fix every error (coverage, sizes, limits, files,
dependencies, plan). Then review the plan with the user: the sprint goals,
the load against capacity and appetite, and the riskiest story.

### 5. Export (optional)

For an issue tracker, use `export <id> --format csv` (Jira, Linear and GitHub
import it) or `--format json`. `backlog.md` stays the source of truth: sync
status back into it, never the other way round.

### 6. The approval

Implementation never starts from an incomplete or unapproved plan. The tree must be
whole (`check` rejects stories without tasks, tasks without files, and empty
groups). Then one decision covers **the design, the plan and the appetite**. Show the
user the record's path, the review result, each item marked weaker, the stories with
their sizes, and the sprints. Everything the feature `Needs` in the roadmap must be archived on
main by now.

- **Full:** run `ask <id> design`, with
  `--accept weaker:<item> "<their reason>"` for each weaker item they accept. It
  repeats every check and says what is missing. Then the person signs
  (conventions §4) and you commit the decision on its own.
- **Lite:** ask in chat: "Shall I build this?" End your turn. On a clear yes, run
  `phase <id> sprint --agreed "<their exact words>"`. No signature is needed yet: the
  one after the sprint covers the design too. If the script says that lite isn't enough,
  tell the user why and run `set <id> track full`.

The design is locked from now on. On a rejection, a wrong plan stays here and a wrong
design goes back to propose; correct it and ask again.

Then run `phase <id> sprint` (full; in guided mode, ask first) and hand over to
`specmaker-sprint`. Tell the user that each sprint ends with their signature.

## Re-planning after an amendment

When scrum is re-entered after a re-approved amendment:

1. Run `impact <id>`: the changed requirements, their stories, and the
   reopened sprints.
2. For each affected story, add tasks for the new or changed scenarios. Adjust
   `**Covers**` when scenario IDs were added or removed, and size it again.
   Stories that the change does not touch keep their ticks.
3. Requests decided as `backlog` (class 1) are folded in now as new or changed
   stories. Name the request in the story text, for example "(CR-004)".
4. Reopened and rewound sprints keep their numbers and run first. Re-check the
   capacity of the remaining sprints.
5. Run `check <id> backlog`, then get the approval as in step 6.

## Changing the backlog later

The backlog is not locked, because plans change. During the sprint phase:

- Changes asked for by people outside the team go through change requests
  (`$SM/references/change-requests.md`): they are parked during a sprint and
  folded in at the boundary.
- Re-planning by the team itself (splitting, reordering, re-sizing) is
  fine between sprints. Run `check <id> backlog`, then `ask <id> design`:
  a changed plan is signed again. The design isn't reviewed again.
- Never delete a story that has finished tasks. Mark it `Won't` with a reason.
- Removing scenario coverage is not a backlog change. It is a design change,
  so `amend` the design.

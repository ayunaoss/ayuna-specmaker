---
name: specmaker-ideate
description: >-
  Specmaker ideate phase. Free-flowing, challenging conversation that turns a raw
  idea into sections 1 to 5 of a decision record: problem, users, goals and
  non-goals, success measures, impact, challenge, unknowns, solution shape,
  alternatives. Use when the user wants
  to brainstorm, explore or shape an idea inside a specmaker workspace, or a
  change is in the ideate phase.
license: MIT
compatibility: Requires the specmaker skill installed alongside (shared references).
metadata:
  author: ayuna
  version: "0.5.0"
---

# Ideate: from idea to a settled approach

**Goal:** sections 1 to 5 of the record `docs/design/decisions/<id>.md`, short
enough that a newcomer can read them in ten minutes and understand *what*
problem we are solving, *for whom*, *why this shape of solution*, and *what we
decided not to do*. Data models, APIs and libraries come later, in sections 6
to 8, which stay empty until then.

**Locate specmaker** (your harness may not say where this skill lives):

```bash
R=$(git rev-parse --show-toplevel 2>/dev/null || pwd); for d in "$SPECMAKER_HOME" "${CLAUDE_SKILL_DIR}/../specmaker" "$R/.opencode/skills/specmaker" "$R/.agents/skills/specmaker" "$R/.claude/skills/specmaker" "$R/.agent/skills/specmaker" "${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills/specmaker" "$HOME/.agents/skills/specmaker" "$HOME/.claude/skills/specmaker" "$HOME/.gemini/config/skills/specmaker" "$HOME/.gemini/antigravity/skills/specmaker" "$HOME/.gemini/antigravity-cli/skills/specmaker" "$HOME/.gemini/skills/specmaker" "$HOME/.codex/skills/specmaker" $(ls -d "${CLAUDE_CODE_PLUGIN_CACHE_DIR:-$HOME/.claude/plugins}"/cache/*/specmaker/*/skills/specmaker "$HOME"/.codex/plugins/cache/*/specmaker/*/skills/specmaker "$R"/.agents/plugins/*/skills/specmaker "$HOME"/.gemini/config/plugins/*/skills/specmaker 2>/dev/null | sort -rV); do [ -f "$d/references/conventions.md" -a ! -e "$d/scripts" ] && { d=$(cd "$d" && pwd); case "$d" in "$R"/*) echo "${d#"$R"/}";; *) echo "$d";; esac; break; }; done
```

Call the printed folder `SM`; run `specmaker` from the project root (missing? `uv tool install git+https://github.com/ayunaoss/ayuna-specmaker`). If nothing prints, ask the user to install all seven specmaker skills side by side, or to set `SPECMAKER_HOME`. This skill's files: `$SM/../specmaker-ideate/`.

- Read `$SM/references/conventions.md` and the first part of
  `$SM/references/record-format.md` ("The record") before starting.
- Read `$SM/references/review-protocol.md` before step 4 (the challenger).

## Steps

### 1. Orient

- Run `status`. If no change exists, follow the triage step in the `specmaker`
  skill first: a full-track change starts here; a lite change skips this phase.
- Read `project.md`, `ledger.md` if present, the master design
  (`docs/design/README.md` and the pages the idea touches) and the inventories
  of requirements (`spec`) and components (`system`). In an existing codebase, look at the code areas the idea touches
  before asking questions, so your questions are informed.
- If `specmaker/roadmap.md` exists, run `roadmap`. A change without a row adds
  its own (`$SM/references/roadmap.md`).

### 1a. Impact first

When the change touches something that exists, settle that before you shape anything:

1. Fill only Problem and section 2. `impact <id>` lists what the script knows; read the
   code for the rest, and mark which is which. Name each requirement, contract and
   file the change will touch, and under `### Must keep working` the scenario IDs or
   the exact names of tests. Nothing existing? `none`, with the reason.
2. Show it to the user. On their yes: `impact <id> --confirm "<their words>"`.

`check` refuses the other sections until then. If later work touches more, extend
section 2 and have it confirmed again.

### 2. Converse (most of the phase)

Explore the idea with the user, **one question per message**. Lead with what you
understood and what worries you, then ask the single most useful next question.
Cover these, in whatever order the conversation goes:

- **Problem:** what hurts today, for whom, and how often? How is it handled now,
  and why is that not good enough?
- **Users and stakeholders:** who uses it, who operates it, who pays, and who
  can say no?
- **Outcome:** what does success look like, and how will it be measured
  (numbers, not adjectives)?
- **Boundaries:** what is explicitly out of scope? Ask about the tempting
  neighbour features.
- **Appetite:** the most sprints this is worth, before anyone designs it. Record
  it with `set <id> appetite <sprints>` (default 3), and shape the design to fit.
- **Constraints:** deadlines, budget, compliance, platforms, existing systems
  that must not change, team skills.
- **Shape:** two or three candidate approaches, including "buy or reuse
  instead of build" and "do nothing". Push on the weakest point of each.
- **Risks and unknowns:** what would make this fail? What are we guessing?
  Register each unknown (section 4: `U1`, `U2`...) with what it affects and
  a class: resolve, probe, spike or assume (`unknowns.md`). The propose
  phase answers or probes them before the design is approved.

Behaviour during the conversation:

- While exploring the problem, users and outcome, ask open questions without
  canned answers or a recommended option: the user's own words are the
  material. Offer options only for the shape of the solution.
- Challenge before you agree. When the user states a conclusion, test it: name
  the strongest counter-argument and what they may not be seeing.
- Bring in knowledge the user may lack (prior art, known failure modes,
  standards), and say where it came from.
- Keep a running hypothesis. Every few turns, restate it in two or three
  sentences so the user can correct drift early.
- Record firm decisions as they happen:
  `ledger <id> --kind decision "<decision and reason>"`.
- **Several features?** When the idea needs more than one change, or more than three
  sprints, say so, and with the user's yes run `set <id> kind roadmap`. Then follow
  `$SM/references/roadmap.md` instead of steps 4 and 5.
- If the user wants to stop and continue later, write what you have to the
  record, with open questions as rows of the Unknowns table, so the next
  session can pick up from the file.

### 3. Write sections 1 to 5

When the problem, scope and shape are clear, ask once: "Ready for me to write
it down?" Then fill the rest of sections 1 to 5.

- Use the user's words for the problem. Use your own words for the solution
  overview.
- **Challenge** (section 3): one row for each goal, feature and capability. What
  happens without it? Which simpler or existing option was checked, and where?
  What is dropped goes to the non-goals. Then the line `Contradictions:`, with the
  master, a decision or the ledger, and how each was settled, or `none`.
- **Alternatives** (section 5) lists each option discussed, with the concrete
  reason it lost. Propose compares them again where a decision is costly.
- Include a Mermaid context diagram: the system as one box, with the actors and
  external systems around it.
- Keep each section within the limit the template names. Write the
  `> **TL;DR**` last.

Run `check <id> record` and fix every error.

### 4. The challenger

Run `check <id> design --prepare-review` and dispatch the one reviewer it names
(review-protocol.md) with the persona
`$SM/../specmaker-accredit/references/personas/challenger.md`. Go through its Majors
with the user, **who decides**: drop, shrink, reuse, or keep. What they keep goes into
section 3 and `ledger <id> --kind kept --ref accredit-r<N>-challenger#G<n> "<their reason>"`.
`phase <id> propose` refuses while one is open, or sections 1 to 5 changed since.

**Optional lenses.** For a risky or novel idea, offer more fresh reviewers, one per lens.

- Pick three to five lenses from [lenses.md](references/lenses.md) that fit the
  idea (for example, "cost and scale" for a data pipeline, or "migration" for a
  rewrite).
- Dispatch per review-protocol.md with `Mode: BRAINSTORM`. Each reviewer gets the
  absolute path of `$SM/../specmaker-ideate/references/lenses.md` with the
  instruction "read only the section `## <lens>`" as its persona, plus the record and `project.md`. Reports go to `reviews/ideate-r1-<lens>.md`.
- Summarise the two or three objections that matter most. Discuss each with
  the user, update the record, and record each outcome in the ledger.

### Re-entry after `amend --to ideate`

A change request altered goals, scope or the solution's shape. Read the
requests being applied (`cr list` and `requests/CR-NNN.md`). Revise only the
affected sections (1 to 5), with the user, one question at a time. Record each
revised decision in the ledger with `--ref CR-NNN`. Then continue to propose
as usual.

### 5. Close

Show the user the record's path, the TL;DR, and the unknowns that remain, with
their classes. An unknown that blocks the shape of the solution is answered
now; the rest go forward to propose with their IDs. Never turn a question into
a silent assumption: an assumption is a registered unknown of class assume.

When the user agrees that it is right, run `phase <id> propose`. Then tell them
the next step is the propose phase (`specmaker-propose`).

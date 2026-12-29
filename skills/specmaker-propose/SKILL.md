---
name: specmaker-propose
description: >-
  Specmaker propose phase. Turns the settled approach (or a clear request, on the
  lite track) into a complete design in the change's decision record: decisions
  with their options, build plan with the file boundary, and the exact new text
  for the master design, with requirement and scenario IDs, confirming each
  section with the user. Use when a specmaker change is in the propose phase, or
  the user asks to design or specify one.
license: MIT
compatibility: Requires the specmaker skill installed alongside (shared references).
metadata:
  author: ayuna
  version: "0.5.0"
---

# Propose: decisions, build, changes to the design

**Goal:** a design complete enough that an engineer who was not in the room can
build it without making a single design decision. That is the bar the accredit
phase will test against.

**Locate specmaker** (your harness may not say where this skill lives):

```bash
R=$(git rev-parse --show-toplevel 2>/dev/null || pwd); for d in "$SPECMAKER_HOME" "${CLAUDE_SKILL_DIR}/../specmaker" "$R/.opencode/skills/specmaker" "$R/.agents/skills/specmaker" "$R/.claude/skills/specmaker" "$R/.agent/skills/specmaker" "${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills/specmaker" "$HOME/.agents/skills/specmaker" "$HOME/.claude/skills/specmaker" "$HOME/.gemini/config/skills/specmaker" "$HOME/.gemini/antigravity/skills/specmaker" "$HOME/.gemini/antigravity-cli/skills/specmaker" "$HOME/.gemini/skills/specmaker" "$HOME/.codex/skills/specmaker" $(ls -d "${CLAUDE_CODE_PLUGIN_CACHE_DIR:-$HOME/.claude/plugins}"/cache/*/specmaker/*/skills/specmaker "$HOME"/.codex/plugins/cache/*/specmaker/*/skills/specmaker "$R"/.agents/plugins/*/skills/specmaker "$HOME"/.gemini/config/plugins/*/skills/specmaker 2>/dev/null | sort -rV); do [ -f "$d/references/conventions.md" -a ! -e "$d/scripts" ] && { d=$(cd "$d" && pwd); case "$d" in "$R"/*) echo "${d#"$R"/}";; *) echo "$d";; esac; break; }; done
```

Call the printed folder `SM`; run `specmaker` from the project root (missing? `uv tool install git+https://github.com/ayunaoss/ayuna-specmaker`). If nothing prints, ask the user to install all seven specmaker skills side by side, or to set `SPECMAKER_HOME`. This skill's files: `$SM/../specmaker-propose/`.

- Read `$SM/references/conventions.md` and `$SM/references/record-format.md` first.

**Outputs:**

| File | Purpose |
|---|---|
| `docs/design/decisions/<id>.md` | The record: sections 6 to 8 on the full track, all eight on lite. `new` created it from the template |
| `changes/<id>/probes/U<n>-<slug>.md` | What a probe learned, for each unknown of class probe (`assets/templates/probe.md`) |
| `changes/<id>/contracts/*` | Drafts of machine-readable interfaces (OpenAPI, JSON Schema, proto, SQL DDL), where they apply |

## Steps

### 1. Ingest

Run `status`. Read the record, `ledger.md`, `project.md`, and the master pages
this change touches (`spec`, then `spec <REQ-ID>` for one requirement; `system`
for the components, `$SM/references/system-map.md`). Read the code areas named
in section 2.

On the **lite track** sections 1 to 5 are still empty. Fill Problem and section 2
first and have the user confirm them (step 1a of the ideate skill). Then a short
version of the ideate conversation: goal, non-goals, the chosen approach and the
appetite (`set <id> appetite <sprints>`, default 1), in a few questions. A change of
kind `spike` follows "Spikes" in `$SM/references/unknowns.md` instead of steps 2 to 5.

Then propose a **section plan** to the user: which requirements and other blocks
are added or changed (with ID prefixes for new capabilities), which decisions
are open, which contracts are needed, and the unknowns you already see. Agree on
it before writing anything.

### 1a. Unknowns first, and probes

Read `$SM/references/unknowns.md`. Complete section 4 before the sections that
depend on it: add what the code and the section plan raise, and recommend a
class for each. Settle the resolve and probe rows now: an unknown settled before
the approval costs an edit; one found after it costs an amendment and reopened
sprints. Prefer a probe to a spike whenever an agent can answer it in an hour. A
spike is a change of its own that comes first; this design waits as a draft.

### 2. Decisions (section 6)

Read [decision-guide.md](references/decision-guide.md) for the topics
(framework, data, deployment and so on) and what each decision needs.

- Record only what is **new or changed** relative to `project.md`, the master
  and earlier decisions. What they settle needs none.
- **One approach, chosen once.** Take the first that meets every requirement and
  constraint: what the project uses; the standard library or platform; the
  official SDK or a widely used, maintained tool; own code. Name the exact version,
  and stop looking. Own code needs the reason why each earlier step failed.
- Each new dependency or service gets its security check in section 6 (the table in the
  template), with evidence and date. What you can't confirm is an unknown.
- A costly decision compares at least two real options. Recommend one, explain
  the reason, and ask the user to choose. Never write it down as decided before
  they agree.
- Settle decisions before the sections that depend on them, so the design is
  reasoned, not rationalised.
- The user answers the lines about new dependencies or services, and about login,
  secrets, personal data or payments. They decide on the `security` reviewer and,
  with a costly decision, a contract change, a removed requirement or a spike,
  whether lite is enough. If not: `set <id> track full`.

### 3. Changes to the design (section 8)

Follow record-format.md exactly. Work through it in this order, pausing after
each group for the user's go-ahead (one question per message):

1. Structure → Data
2. Requirements, one capability at a time
3. Interfaces → Flows and errors
4. Cross-cutting → Technology and deployment → Key decisions

- Write and save one page at a time, so an interrupted session keeps its
  progress. In guided mode, ask "Approve the <page> changes?" after each:
  archive copies this text word for word.
- Requirements say *what*, never *how*, in present tense, describing the system
  **after** the change ("The system SHALL lock the account after 5 failed
  attempts"), never the change itself ("now locks"). Cover error, limit and
  permission behaviour, not just the happy path.
- A non-goal that users might expect gets a requirement or nothing, never a
  vague mention.
- Every decision the implementer would otherwise have to make is written down.
  Examples: names of new modules, schema fields and types, error codes, retry
  and timeout values, config keys, library versions.
- Choose those names by `$SM/references/naming.md`. Record any repository
  rule that overrides it in `project.md` → Conventions.
- For deployment, configuration and pipeline work, the values **are** the
  design: write each one down, and what is left out on purpose ("no
  autoscaler"). The sprint may add nothing that is not written.
- A change with no behaviour change at all (pure refactor, tooling) runs
  `set <id> skip_specs true` and says why in section 5. Never invent a
  requirement to satisfy the checker.

### 4. Build (section 7)

- **Phases** must leave the system buildable and testable after each one. They
  become the backbone of the sprint plan.
- **File boundary** lists the exact repository files to create, modify or
  delete, never a folder. Use a glob only for generated output. The backlog
  and the sprint are held to this list.
- **Contracts** declares each contract the change alters
  (`- lib-a/api: compatible`, or `breaking (D3)`).
- A field that truly does not apply says `N/A: <reason>`. Do not delete it.

### 5. Self-consistency pass

Before leaving the phase, check the whole record yourself:

- Every goal maps to at least one requirement, or section 3 explains why not,
  and every requirement has its row in the challenge table, answered as in ideate.
- Section 2 names everything section 8 and the file boundary touch. If you had to
  add something, the user confirms it again.
- Nothing normative (SHALL or MUST behaviour) appears outside the requirements.
- Sections 6, 7 and 8 and the contracts agree on names, fields, error codes and
  limits.
- Nothing duplicates or contradicts a master page that this change does not
  modify.
- With components: every path of the file boundary lies in one (or section 8
  adds one), and new capabilities name their owner.
- Every unverified choice is a row in Unknowns, and every probe is answered.
- List every place where section 6 or 8 decides differently from section 5, the
  master, an earlier decision or the ledger, and every new external interface or
  dependency. The user decides each one, and `Contradictions:` says how it was
  settled; never silently change either side to make them agree.

Fix what you find. Then run `check <id> design` and fix every error. Review the
warnings with the user.

### 6. Close

Give the user the record's path and TL;DR, and ask whether the design is
ready for review. On a yes, run `phase <id> accredit` and hand over to
`specmaker-accredit`. Tell the user that fresh-context reviewers read it next, and
that they decide on the design and the plan together after that.

## When re-entered after `amend`

Read the change requests being applied (`cr list` and `requests/CR-NNN.md`),
the ledger since the last approval, and any rejection or review report that
caused the amendment. Change only what they require. The script lists what
changed for the reviewers.

---
name: specmaker-accredit
description: >-
  Specmaker accredit phase. Reviews a proposed design with fresh-context
  reviewers (zoom-out, comprehension, critic, cross-artifact
  consistency, implementation readiness, security, codebase), has them mark every
  change to the design as same, stronger or weaker, and triages findings to
  convergence with the user. Use when a specmaker change is in the accredit phase,
  or the user asks to review or accredit a design.
license: MIT
compatibility: Requires the specmaker skill alongside, and a harness that can spawn fresh-context subagents (otherwise uses cold-read mode).
metadata:
  author: ayuna
  version: "0.5.0"
---

# Accredit: review and converge

**Goal:** a design that fresh eyes could understand and that an engineer could
build without guessing, in which nothing got weaker unnoticed. A person approves
it afterwards, together with the plan.

**Locate specmaker** (your harness may not say where this skill lives):

```bash
R=$(git rev-parse --show-toplevel 2>/dev/null || pwd); for d in "$SPECMAKER_HOME" "${CLAUDE_SKILL_DIR}/../specmaker" "$R/.opencode/skills/specmaker" "$R/.agents/skills/specmaker" "$R/.claude/skills/specmaker" "$R/.agent/skills/specmaker" "${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills/specmaker" "$HOME/.agents/skills/specmaker" "$HOME/.claude/skills/specmaker" "$HOME/.gemini/config/skills/specmaker" "$HOME/.gemini/antigravity/skills/specmaker" "$HOME/.gemini/antigravity-cli/skills/specmaker" "$HOME/.gemini/skills/specmaker" "$HOME/.codex/skills/specmaker" $(ls -d "${CLAUDE_CODE_PLUGIN_CACHE_DIR:-$HOME/.claude/plugins}"/cache/*/specmaker/*/skills/specmaker "$HOME"/.codex/plugins/cache/*/specmaker/*/skills/specmaker "$R"/.agents/plugins/*/skills/specmaker "$HOME"/.gemini/config/plugins/*/skills/specmaker 2>/dev/null | sort -rV); do [ -f "$d/references/conventions.md" -a ! -e "$d/scripts" ] && { d=$(cd "$d" && pwd); case "$d" in "$R"/*) echo "${d#"$R"/}";; *) echo "$d";; esac; break; }; done
```

Call the printed folder `SM`; run `specmaker` from the project root (missing? `uv tool install git+https://github.com/ayunaoss/ayuna-specmaker`). If nothing prints, ask the user to install all seven specmaker skills side by side, or to set `SPECMAKER_HOME`. This skill's files: `$SM/../specmaker-accredit/`.

- Read `$SM/references/conventions.md` and `$SM/references/review-protocol.md` before dispatching.

You are the author here. Never review the design yourself in place of a
reviewer, and never soften findings on the design's behalf.

## Steps

### 1. Prepare

- Run `status <id>` (the phase must be `accredit`). Read `ledger.md` and any earlier
  review rounds.
- **The preset** is `quick` on lite, else the Review Policy of `project.md`. If the
  risk calls for more, suggest a stronger one (`set <id> preset deep`); a weaker
  one is refused.

| Preset | Reviewers | When |
|---|---|---|
| quick | consistency, readiness | lite, low risk, docs-only baselines |
| standard | zoom-out, comprehension, critic, consistency, readiness | most full-track changes |
| deep | standard + security + codebase | security-sensitive work, data migrations, public APIs, large brownfield changes |

A spike has one reviewer, readiness, and it does the challenge too. The script adds
`security` for a new dependency or service and, on full, when the record says that login, secrets, personal data or payments are touched.

- Run `check <id> design --prepare-review`. Errors go back to propose. It keeps this
  version, prints its fingerprint, names the reviewers this round needs with their
  report files, and writes `reviews/design-r<N>-changes.md`: every item that changed
  against the master, the first reviewed version or the last approved one.
- Tell the user the round, the preset and the number of reviewers, and get a go-ahead.

### 2. Review round

Dispatch per review-protocol.md (run the isolation probe first in a new session).
Persona files are in [references/personas/](references/personas/). Each
reviewer gets:

- its persona `references/personas/<lens>.md` and the reviewer rules
- the design files: `docs/design/decisions/<id>.md`, `probes/*.md`,
  `contracts/**`
- the master pages that section 8 changes, and pages or records the design
  links to
- `reviews/design-r<N>-changes.md` and the fingerprint: the reviewer reads the whole
  design **and** marks each listed item as same, stronger or weaker
- `ledger.md` and `project.md`; for the **codebase** and **consistency**
  lenses, also the whole master and permission to read the repository
- `Mode: REVIEW`, the track and the round

The **comprehension** reviewer gets only the design files and marks nothing: it
tests whether the documents stand on their own.

Reports go to `reviews/accredit-r<N>-<lens>.md`. Follow review-protocol.md §1 for
parallel runs, read-only checks and failed reviewers.

### 3. Converge

Follow the convergence rules in review-protocol.md:

1. Triage zoom-out first, then merge the rest without losing their sources.
   Show the user the count by severity, then go through the Blockers and
   Majors **one at a time**, with your recommended outcome (review-protocol.md §4:
   FIX, CONTEST with evidence the reviewer was given, ESCALATE, or DECLINE
   for Majors only).
2. Apply approved FIX edits. Log every other outcome by its kind
   (`contested`, `escalated`, `declined`, `condition`) and answers as
   `answer`, with `--ref accredit-r<N>-<lens>#G<n>`.
3. **Weaker:** show the user each item with this mark. Restore it, or note that they
   accept it, with their reason; the script asks for it by name at the approval.
   A requirement the user keeps against a challenge: `ledger --kind kept`, with the reason.
4. Any edit, however small, needs another round: `--prepare-review` again names who
   reviews it (consistency, whoever raised what was fixed, zoom-out). Stop per
   review-protocol.md §4.

The **comprehension** reviewer's paraphrase is a finding in itself. Ask the
user "Is this what you meant?" and record the answer
(`ledger --kind answer`). Treat a wrong paraphrase like a Blocker: FIX the
text.

### 4. Close

Nobody approves anything in this phase, except for a docs-only change. The script
writes the accreditation record (`reviews/design-r<N>-accreditation.md`) from the
reviews and the ledger when the design is approved.

1. Give the user a summary: rounds, findings and how each was settled, declined
   Majors, weaker items, and open unknowns with their fallback or tripwire.
2. Run `phase <id> scrum` (in guided mode, ask first). It refuses while a report is
   missing or incomplete, an item is unmarked or a Blocker is unsettled. Hand over to
   the scrum phase (`specmaker-scrum`), which drafts the plan and gets the approval.
   A `condition` must appear there as a story or task that names its `L-NNN`.
3. **Docs-only:** there is no plan, so ask here: `ask <id> design`, then the person
   signs (conventions §4). After that, `phase <id> retro`.

If the user finds the design wrong, edit it (a new round reviews the edit), or drop
the change if they decide to (`$SM/references/recipes.md`).

## A wording fix in an approved design

An approved design is locked. For a pure wording fix, edit the text, run
`check <id> design --prepare-review --wording-only` and dispatch the one reviewer it
names. Then `ask <id> design --wording-only` and a signature. No sprint runs
again. The script refuses it when an ID changes or an item isn't `same`: then
`amend`.

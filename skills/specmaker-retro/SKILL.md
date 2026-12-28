---
name: specmaker-retro
description: >-
  Specmaker retro phase and drift check. Closes a change: runs a retrospective
  with metrics, checks the master design against code for drift, updates the
  master with the approved text in a deterministic, self-verifying step, feeds
  lessons back into project.md, and archives. Also use to drop a change that will
  not be built, or any time the user asks to check design/code drift or scenario
  coverage in a specmaker workspace.
license: MIT
compatibility: Requires the specmaker skill installed alongside (shared references).
metadata:
  author: ayuna
  version: "0.5.0"
---

# Retro: learn, update the master, archive (and drift checks)

**Goal:** the master design describes the system as it now is, the record of the
change says Built (Settled for docs-only), the team has learned something specific, and the change
folder is archived.

**Locate specmaker** (your harness may not say where this skill lives):

```bash
R=$(git rev-parse --show-toplevel 2>/dev/null || pwd); for d in "$SPECMAKER_HOME" "${CLAUDE_SKILL_DIR}/../specmaker" "$R/.opencode/skills/specmaker" "$R/.agents/skills/specmaker" "$R/.claude/skills/specmaker" "$R/.agent/skills/specmaker" "${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills/specmaker" "$HOME/.agents/skills/specmaker" "$HOME/.claude/skills/specmaker" "$HOME/.gemini/config/skills/specmaker" "$HOME/.gemini/antigravity/skills/specmaker" "$HOME/.gemini/antigravity-cli/skills/specmaker" "$HOME/.gemini/skills/specmaker" "$HOME/.codex/skills/specmaker" $(ls -d "${CLAUDE_CODE_PLUGIN_CACHE_DIR:-$HOME/.claude/plugins}"/cache/*/specmaker/*/skills/specmaker "$HOME"/.codex/plugins/cache/*/specmaker/*/skills/specmaker "$R"/.agents/plugins/*/skills/specmaker "$HOME"/.gemini/config/plugins/*/skills/specmaker 2>/dev/null | sort -rV); do [ -f "$d/references/conventions.md" -a ! -e "$d/scripts" ] && { d=$(cd "$d" && pwd); case "$d" in "$R"/*) echo "${d#"$R"/}";; *) echo "$d";; esac; break; }; done
```

Call the printed folder `SM`; run `specmaker` from the project root (missing? `uv tool install git+https://github.com/ayunaoss/ayuna-specmaker`). If nothing prints, ask the user to install all seven specmaker skills side by side, or to set `SPECMAKER_HOME`. This skill's files: `$SM/../specmaker-retro/`.

- Read `$SM/references/conventions.md` and `$SM/references/record-format.md` first.

## A. Closing a change (phase `retro`)

### 1. Retrospective

**On the lite track**, copy `assets/templates/retro-lite.md` instead and fill
its three lines: what shipped (from the sign-off), the drift result for the
touched capabilities (references/drift.md steps 1 and 2, scoped to them), and one
lesson, or `none: <why>`. Skip the metrics and the interview, apply a lesson to
`project.md` only if the user agrees (step 2), then continue at step 3. The
rest of this step is the full track.

Copy `assets/templates/retro.md` to `changes/<id>/retro.md`. Gather the facts
first, from `status <id> --json`, the backlog, the sprint files, the review
reports and the ledger:

- the points planned and finished per sprint, against the appetite, and the
  stories that were sized wrong and why
- every STOP (`attempt`, in the ledger) and what got past it
- the number of review rounds and findings by severity
- the deviations and amendments, and what caused each
- the gate failures, verifier FAILs, and accepted gaps
- the change requests (`cr list`): how many were received, rejected,
  deferred, folded into the backlog, and amended, plus how many were blockers,
  with the requesters. Note any rewinds (`ledger`). A high count of amend
  outcomes or rewinds is a lesson about ideate or the intake, not about the
  build.
- the unknowns (`status` shows the count): how many were registered by class,
  and each escaped one (`ledger --kind escaped`). For every escaped unknown,
  ask what question at propose would have found it. That question is a
  lesson: a line under Rules by Phase in `project.md` such as "probe the
  vendor's rate limits before accreditation". Escaped unknowns that keep
  coming from one area are worth a standing rule.

Then discuss them with the user, **one question at a time**: what helped, what
hurt, and what to change. Keep only lessons that are specific and actionable.
"Communicate better" is not one. "Name the external rate limit under
constraints" is.

### 2. Promote lessons

For each lesson that should change future work, propose an exact edit to
`project.md`: a line under Rules by Phase, the Definition of Ready or Done, the
Review Policy, or the Quality Gates. Apply it only after the user agrees.

### 3. Check the wording

The master must read as plain facts about the system. The propose phase writes
section 8 in present tense, so this is normally a quick read. Scan its blocks
for change wording: "now", "no longer", "new", "instead of", "will be changed
to".

If you find any, fixing it means editing a locked record. Show the user the
exact rewording. If they want it fixed before archiving:

1. `amend <id> --wording-only --reason "retro: wording fix in section 8"`.
   This is a human gate: the user confirms that the fix does not change
   meaning (conventions §4).
2. Make the edit. Do not add, remove or renumber any requirement or scenario;
   the script refuses a "wording-only" amendment that changes IDs.
3. Run `phase <id> accredit`, then get the verdict (a human gate, conventions
   §4). No new review round is needed, and no sprints reopen.
4. Walk forward again with `phase` (scrum → sprint → retro). These steps pass,
   because the backlog and sign-offs are unchanged.

### 4. Update the master and archive

1. `archive <id> --dry-run` shows every block that is added, modified or
   removed. Show the user that output, with a one-line explanation of each,
   and **end your turn** with the question "Archive now?"
2. Only after the user has seen the dry-run and says yes, run `archive <id>`.
   An earlier "update the design" or "finish the retro" is not that yes, because
   the user had not yet seen what will change. The script:
   - refuses if a `depends_on` change is not archived
   - refuses if a block this change modifies or removes was changed in the
     master since accreditation (base drift)
   - copies the blocks of section 8, then verifies the result: every approved
     block is there word for word, and nothing else changed
   - sets the record to Built (Settled for docs-only), and names superseded decisions in older records
   - moves the change to `specmaker/archive/YYYY-MM-DD-<id>/`
   - says when the change completes a milestone in `roadmap.md`; tell the user
3. Suggest committing the archive move and `docs/design/` together, so
   reviewers see exactly how the source of truth changed.

If main's master changed meanwhile, or Git reports a conflict in
`docs/design/`, never merge the pages by hand: revert the archive commit, merge
main, and archive again.

To end a change that will not be built, see "Dropping a change" in
`$SM/references/recipes.md`.

## B. Drift check (any time)

Use this when code may have changed outside specmaker (hotfixes, other
changes), before starting a change in an area, or on a schedule. Follow
[references/drift.md](references/drift.md): it compares the master design with
the code and writes `specmaker/drift-YYYY-MM-DD.md`.

## C. Page hygiene (optional, occasional)

When an area page grows too large (dozens of requirements), or has
requirements that overlap, propose a docs-only change that reorganises it:
split it into child capabilities (`billing/invoices`, `billing/refunds`) or
merge duplicates. An ID is never reused or renumbered in place. Moving a
requirement between capabilities is `removed` on one page and `added` with a
**new** ID on the other. Note the old ID in the Migration line. If tests or
code name the old scenario IDs, use a lite change (its sprint updates them),
not docs-only: `check` refuses a docs-only change that retires named IDs.

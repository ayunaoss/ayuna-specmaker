---
name: specmaker-sprint
description: >-
  Specmaker sprint phase. Runs one planned sprint: implements its stories test
  first inside the approved design's file boundary, handles deviations, runs the
  project's quality gates, verifies spec against code with a fresh-context
  reviewer and a scenario-to-test trace, and asks a person to sign it. Use
  when a specmaker change is in the sprint phase, or the user asks to build,
  implement, continue or sign off a sprint.
license: MIT
compatibility: Requires the specmaker skill alongside; Git is required (file-boundary and evidence checks use it).
metadata:
  author: ayuna
  version: "0.5.0"
---

# Sprint: build, verify, sign

**Goal:** the sprint's stories work. Every scenario they cover has a passing
test with its ID in the name. Nothing outside the agreed files changed without being
recorded, and nothing was built that the approved design does not name. A person
signs based on evidence: test results, trace and verifier report, not ticked boxes.

**Locate specmaker** (your harness may not say where this skill lives):

```bash
R=$(git rev-parse --show-toplevel 2>/dev/null || pwd); for d in "$SPECMAKER_HOME" "${CLAUDE_SKILL_DIR}/../specmaker" "$R/.opencode/skills/specmaker" "$R/.agents/skills/specmaker" "$R/.claude/skills/specmaker" "$R/.agent/skills/specmaker" "${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills/specmaker" "$HOME/.agents/skills/specmaker" "$HOME/.claude/skills/specmaker" "$HOME/.gemini/config/skills/specmaker" "$HOME/.gemini/antigravity/skills/specmaker" "$HOME/.gemini/antigravity-cli/skills/specmaker" "$HOME/.gemini/skills/specmaker" "$HOME/.codex/skills/specmaker" $(ls -d "${CLAUDE_CODE_PLUGIN_CACHE_DIR:-$HOME/.claude/plugins}"/cache/*/specmaker/*/skills/specmaker "$HOME"/.codex/plugins/cache/*/specmaker/*/skills/specmaker "$R"/.agents/plugins/*/skills/specmaker "$HOME"/.gemini/config/plugins/*/skills/specmaker 2>/dev/null | sort -rV); do [ -f "$d/references/conventions.md" -a ! -e "$d/scripts" ] && { d=$(cd "$d" && pwd); case "$d" in "$R"/*) echo "${d#"$R"/}";; *) echo "$d";; esac; break; }; done
```

Call the printed folder `SM`; run `specmaker` from the project root (missing? `uv tool install git+https://github.com/ayunaoss/ayuna-specmaker`). If nothing prints, ask the user to install all seven specmaker skills side by side, or to set `SPECMAKER_HOME`. This skill's files: `$SM/../specmaker-sprint/`.

- Read `$SM/references/conventions.md` and `$SM/references/review-protocol.md` first.

## 0. Requests during the sprint

If anyone asks for something new or different, don't change course. Record it
with `cr add` (`$SM/references/change-requests.md`), say it is parked until the
sprint boundary, and continue. Only a **blocker** (continuing would build
something known to be wrong) is triaged at once, with the user.

## 1. Start or resume

- Run `status <id>`. If a sprint is `active`, read its sprint file and the
  ledger, and continue from the first unticked task.
- `reopened` or `rewound` sprints run before any later sprint. `impact <id>`
  shows what changed; only affected stories need work, but evidence and
  signature start over, in files of the new run (`sprint-NN-run2...`).
- To start sprint N: commit, run `sprint-start <id> N`, then copy
  `assets/templates/sprint.md` to the sprint file it names, with the goal and
  stories from the Sprint Plan. Tell the user the goal, the stories, and any
  `owner: human` tasks.
- `sprint-start` refuses when the design or plan changed since the approval, when a
  decision isn't committed, or when code changed that no approved design lists. Never
  write code before a sprint starts. Show the user those files: they revert them, or
  accept them with a reason: `sprint-start <id> N --accept early-code:all "<their words>"`.

## 2. Build, one story at a time

In the order that `sprint-start` printed:

1. **Read** the story's scenarios and the decisions and blocks it touches
   (sections 6 to 8 of the record), and its tasks.
2. **Tests first:** one test per covered scenario, with the ID in its **name**
   (`test_idle_session_expires__AUTH_01_1`, or `AUTH-01.1` in a title). The results
   file proves it; a comment proves nothing. Watch them fail for the right reason.
3. **Implement** exactly as the record says, with the names and values
   it fixed, and only the tasks listed. Name anything new by
   `$SM/references/naming.md`, after the repository's own rules.
4. **Run** the story's tests and the relevant existing suite.
5. **Tick** tasks in `backlog.md` only when done and passing. Never tick
   `owner: human` tasks; the user does.
6. **Log** one line in the sprint file's Progress section. Commit at story
   boundaries if the user's workflow allows.

**Stop rule** (`$SM/references/sizing.md`): run `attempt <id> S3` when you begin
story S3 or go on with it after a break, and `attempt <id> S3 --failed "<what still fails>"` after each fix
that did not work. After 3 failed attempts or 6 hours it says STOP: report to
the user and end your turn. Never use `--resume` before they answer. Whenever
you end your turn with a story unfinished, first run
`attempt <id> S3 --wait "<what you need>"`, so waiting does not count.

You may delegate a story to a subagent: give it the story, its sections of the record
and the rules below, and review its diff before ticking.

**Stay inside the design:**

- **One approach:** no second way, fallback or parallel version that the record
  doesn't name. If the chosen one doesn't work, the stop rule ends the attempts, and the
  user decides on a change request.
- **Build nothing extra** (conventions §5). Before ticking a task, read its
  diff: each added block traces to a line of the record or the
  task. Remove what does not. If the design seems wrong or incomplete, say
  so; do not fix it in the code.
- Change only files in the sprint's task `files:` lists. If another file must
  change, ask the user first, then record it under `## Deviations` with the
  reason. The person who signs sees every deviation.
- If a design decision is missing:
  - **Small and invisible** (a private helper's name): decide, and note it as
    `- [x] <decision> - reason`. In deployment, configuration and pipeline
    files no setting is invisible: ask.
  - **Anything observable, or contradicting the record or a
    contract:** stop. Add `- [ ] <question>`, record
    `ledger <id> --kind deviation`, and ask the user. Design changes go
    through a change request. Never edit a locked design file to fit the code,
    and never weaken a test to pass a wrong scenario.
- **Spikes and escaped unknowns** follow `$SM/references/unknowns.md`: a spike changes
  no project file; an unknown the design never listed is also recorded with `ledger <id> --kind escaped "<what, and what it affects>"`.

## 3. Verify

When every committed story is done:

1. **Gates:** commit, then `gates <id> N` (with a system map it runs the
   touched components' gates). It reads the results files for the covered scenarios
   and for what must keep working, and prints `Code: <fingerprint>`. Fix and re-run until
   they pass. A finding of the gate `security` is fixed, never accepted; a new line in the
   scanner's ignore file needs the user's reason (`--accept security:"<file>: <line>"`). A code change
   after it needs a new run and a new verifier round; `specmaker/` files don't.
   Changing a contract file the record does not declare needs `amend`.
2. **Trace:** `trace <id>`. A scenario without a passing test, for example one that
   can only be checked by hand, goes into the sprint file's Verification section with
   how it was checked, and the user accepts it by name (step 4).
3. **Verifier:** dispatch one fresh-context reviewer (`review-protocol.md`) with
   persona [references/personas/verifier.md](references/personas/verifier.md)
   and `Mode: VERIFY`. Give it the record, `probes/*.md`,
   `contracts/**`, the sprint file, `backlog.md`, the gates JSON, the `Code:` line,
   the base commit from `status <id> --json`, and earlier sprints' reports with open
   departures. It writes `reviews/sprint-NN-verification.md`, ending
   with `Verdict: PASS | PASS-WITH-NOTES | FAIL`. On FAIL, run
   `attempt <id> verifier --failed "<findings>"`, and unless it says STOP fix the
   reported defects and nothing else, in the code (not the design), re-run the
   gates, and use a **new** verifier writing `-r2`, then `-r3`. Fix Majors the same
   way; the user accepts one that stays, by name.
4. `check <id> sprint:N` passes.

## 4. The signature

Fill in the sprint file's Verification section: the gates, trace and verifier
results, deviations, and known issues. Commit. Then:

1. `ask <id> sprint N`. It repeats every check and
   names what is open. What the user accepts is added by name with their reason:
   `--accept gap:AUTH-01.2 "..."`, `--accept finding:G1 "..."`.
2. Show the user the demo (commands or steps that show the sprint goal working), every
   deviation, accepted item and open Major, and the `git diff` commands that `ask`
   printed for M and L stories: a person reads that code before signing
   (`sizing.md`). End your turn with the request to sign (conventions §4).
3. When it is signed, commit the decision on its own, before any other work. On lite
   this signature covers the design too.

**Rejected?** The sprint stays active. If the code is wrong: fix it, run the gates and a
new verifier, and ask again. If the design is wrong: the rejection allows one
`amend <id> --reason "..."`.

Never edit a signed sprint's files or evidence. Remind the user of parked requests:
they are triaged before the next sprint starts.

## 5. Next

Offer the next sprint. After the last one, run `phase <id> retro` (in guided
mode, ask first) and hand over to `specmaker-retro`.

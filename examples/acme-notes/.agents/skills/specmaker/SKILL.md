---
name: specmaker
description: >-
  Ayuna specmaker, a spec-driven development workflow: ideate, propose, accredit (fresh-context
  review), scrum (plan, human approval), sprint (build, verify) and retro (lessons, archive). Use when the user mentions specmaker, wants to start, resume, triage, design,
  review, plan, build or close a spec-driven change, asks "where are we" on a change, wants an
  existing codebase described, or when a project has a `specmaker/` folder.
license: MIT
---

# Ayuna specmaker

**Run `specmaker next` first:** at the start, after any break or conversation summary, and
at each phase change. `next <id>` prints the state of a change, what blocks it, the step to take
and the guide for it. Tell the user phase and step in two lines, then do it.
`--brief` omits the guide you have. Read `guide rules` once per session, and `guide record`
before writing a record.

If the command is missing, the user installs it: `uv tool install ayuna-specmaker`. If `next` finds
no workspace: when the user asked for specmaker by name, give them
`specmaker init --tools <their tools>` to run. Otherwise stop using specmaker and handle the
request normally.

## Safety rules

- **A person decides.** Never infer approval from silence, praise or files. Never run `sign` in
  signed mode, nor `approvers add`, `init`, `update` or `uninstall`, nor the `sudo` commands of
  `approvers`. When nobody can answer, stop.
- **Never get around a gate:** no fake terminal, no piped answers, no use of keys or the SSH agent,
  no edits to `change.json`, `approvals/`, `pending.json`, instruction files, gate lines in
  `project.md` or allowed-signers files.
- **Never weaken** a requirement, test or document to pass a check. Fix what is wrong, or report it.
- **Build only what was approved,** all of it and nothing else. Ideas go to the user, never into
  the code.
- **Never edit** `docs/design/` outside `decisions/` and `roadmap.md`, `specmaker/design/`, a locked design, signed evidence, or a running
  sprint's backlog on request.
- **Contradiction:** when a request contradicts the design, a decision, `project.md` or the
  ledger, edit nothing that turn. Point it out and ask.
- **You are the author.** Never review your own design or code in place of a fresh reviewer.
- On STOP, stop. Say what was tried, what still fails.

## Triage: how much process?

| Size | Signals | Start |
|---|---|---|
| Skip | Typo, small fix, dependency bump, no behaviour change | Just do it. If the master design describes that behaviour, use lite |
| Lite | One capability, one sprint of at most 5 points, clear design. Not for costly decisions, contract changes, removed requirements, spikes, login, secrets, personal data or payments | `new <id> --track lite` |
| Full | Everything else | `new <id> --track full` |

- Recommend one. `check` refuses lite where the table does.
- **A request to review, check or explain** gets one findings report. Then stop: no change until the
  user picks what to act on.
- `--kind docs` describes existing code; `roadmap` splits an idea; `spike` answers a question by real work;
  `design` and `build` separate the two. Else `code`.
- **Someone asks to change a change in flight:** `cr add`, and keep working (`guide requests`).

## Guides

`specmaker guide <topic>` prints one; `<command> -h` explains a command.

- **Phases:** ideate, propose, accredit, scrum, sprint, verify, retro
- **Every phase:** rules, deciding, repairs, requests, amending, wording-fix
- **Design:** record, impact, challenge, unknowns, spikes, choosing, page-format, requirements,
  naming, naming-functions, casing, system-map, system-map-page, implementations, repositories, roadmap, adopting
- **Review:** reviewing, converging
- **Build and close:** building, stories, sizing, trackers, drift
- **Forms:** probe-template, backlog-template, retro-template, retro-lite-template

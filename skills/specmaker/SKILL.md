---
name: specmaker
description: >-
  Entry point of Ayuna specmaker, a spec-driven development workflow with phases
  ideate (problem and approach), propose (decisions, build plan, changes to the
  master design), accredit (fresh-context review), scrum (stories, tasks, sprint
  plan, human approval), sprint (build, verify design against code,
  signature) and retro (update the master, archive). Use when the user
  mentions specmaker, wants to start, resume or triage a spec-driven change, asks
  "where are we" on a change, or wants to describe an existing codebase.
license: MIT
compatibility: Agent Skills (OpenCode, Claude Code, Codex, Antigravity). Linux, macOS or WSL2 with the specmaker command (installed with uv) and OpenSSH >= 8.1; Git required.
metadata:
  author: ayuna
  version: "0.5.0"
---

# Ayuna specmaker

Six phases take an idea to an approved design, a backlog and verified code. Each
phase is its own skill. This skill sets up the workspace, decides how much
process a change needs, and hands over to the right phase.

**Locate specmaker** (your harness may not say where this skill lives):

```bash
R=$(git rev-parse --show-toplevel 2>/dev/null || pwd); for d in "$SPECMAKER_HOME" "${CLAUDE_SKILL_DIR}/../specmaker" "$R/.opencode/skills/specmaker" "$R/.agents/skills/specmaker" "$R/.claude/skills/specmaker" "$R/.agent/skills/specmaker" "${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills/specmaker" "$HOME/.agents/skills/specmaker" "$HOME/.claude/skills/specmaker" "$HOME/.gemini/config/skills/specmaker" "$HOME/.gemini/antigravity/skills/specmaker" "$HOME/.gemini/antigravity-cli/skills/specmaker" "$HOME/.gemini/skills/specmaker" "$HOME/.codex/skills/specmaker" $(ls -d "${CLAUDE_CODE_PLUGIN_CACHE_DIR:-$HOME/.claude/plugins}"/cache/*/specmaker/*/skills/specmaker "$HOME"/.codex/plugins/cache/*/specmaker/*/skills/specmaker "$R"/.agents/plugins/*/skills/specmaker "$HOME"/.gemini/config/plugins/*/skills/specmaker 2>/dev/null | sort -rV); do [ -f "$d/references/conventions.md" -a ! -e "$d/scripts" ] && { d=$(cd "$d" && pwd); case "$d" in "$R"/*) echo "${d#"$R"/}";; *) echo "$d";; esac; break; }; done
```

Call the printed folder `SM`, and run specmaker commands from the project root.
If nothing prints, ask the user to install all seven specmaker skills side by
side, or to set `SPECMAKER_HOME`. If the `specmaker` command is missing, ask them
to run `uv tool install git+https://github.com/ayunaoss/ayuna-specmaker`.

**Read once per session:** `$SM/references/conventions.md` (rules for every
phase). Read the others when they apply:

- `record-format.md`: the master design and the record of a change
- `naming.md`: naming code
- `review-protocol.md`: reviewers
- `change-requests.md`: someone asks to change a change in flight
- `recipes.md`: repair paths, dropping a change, adopting an existing codebase,
  starting again without `specmaker/`
- `system-map.md`: a repository of many libraries, tools and applications
- `roadmap.md`: an idea with several features, and the order they are built in
- `sizing.md`: story sizes, sprint limits and the stop rule

## The command

All state changes go through `specmaker <command>`
(`-h` lists all commands). It never calls a model or the network. When it
reports an error, fix the artifact; never work around the check.

| Command | Purpose |
|---|---|
| `init` | Create the workspace and an empty master design (idempotent) |
| `new <id> --track full\|lite [--kind ...]` | Start a change and its record; `--again` for a dropped feature |
| `status [<id>]` | Phase, artifacts, lock, requests and the **next step** |
| `check <id>` | Lint the change's artifacts; `check <id> design --prepare-review` starts a review round |
| `phase <id> <next>` | Advance if the entry gate passes |
| `ledger <id> --kind ... "text"` | Append a decision, answer or deviation |
| `cr add\|list`, `impact`, `amend` | Change requests (see `change-requests.md`) |
| `ask <id> design\|sprint N\|request\|rewind\|drop\|...` | Check everything, then put a decision to a person |
| `sign <id>` | **The person decides** (conventions §4) |

Phase skills are installed next to this one, in `$SM/../specmaker-<phase>/`.

## Workspace

```text
docs/design/                  the solution, complete on its own (`record-format.md`)
  README.md                   master: purpose, structure, technology, key decisions
  components.md               optional system map (`system-map.md`)
  areas/<capability>.md       master: requirements, data, interfaces, flows
  decisions/<id>.md           the record of each change, written with the user
specmaker/                    the work and the proof
  project.md                  charter: stack, conventions, quality gates, who decides how
  roadmap.md                  optional: milestones and their features, changed by signature
  changes/<id>/               change.json (script-owned), ledger.md, probes/, contracts/,
                              reviews/, approvals/, requests/, backlog.md, sprints/, retro.md
  archive/YYYY-MM-DD-<id>/
```

Only `archive` changes the master.

## Phases

| Phase | Skill | Produces | Leaves when |
|---|---|---|---|
| ideate | `specmaker-ideate` | record, sections 1 to 5 | they pass `check` and the user agrees |
| propose | `specmaker-propose` | unknowns and probes, record, sections 6 to 8, contracts | design passes `check` |
| accredit | `specmaker-accredit` | reviews, every finding settled | the reviews pass; a docs-only change is signed here |
| scrum | `specmaker-scrum` | `backlog.md` with sprint plan | design and plan approved: signed on full, agreed in chat on lite. The design is locked |
| sprint | `specmaker-sprint` | code, tests, evidence | a person signed every sprint |
| retro | `specmaker-retro` | `retro.md`, updated master | archived |

## Start or resume

1. Run `status`. If there is no workspace, follow the workspace guard
   (conventions §7).
2. **Resume:** read the change's `status` and `ledger.md`. Tell the user the
   phase and next step in two lines, then load that phase's skill.
3. **Start:** triage (below), run `new <id> --track <track>`, then load the
   first phase skill.

## Triage: how much process?

| Size | Signals | Track |
|---|---|---|
| Skip | Typo, obvious small fix, dependency bump, no behaviour change | Just do it. If it changes behaviour the master describes, it is not a skip: use lite |
| Lite | One capability, one sprint of at most 5 points, clear design. Not for costly decisions, contract changes, removed requirements, spikes, login, secrets, personal data or payments | `--track lite`: starts at propose, 2 reviewers, one signature at the end |
| Full | Everything else | `--track full`: all six phases, a signature for the design with its plan and one per sprint |

**A request to review, check or explain** gets one findings report. Then stop: no change
until the user picks what to act on.

**The kind** (`new --kind`) is `code`, unless the result is something else: `docs` describes
code that exists; `roadmap` splits an idea with several features (`roadmap.md`); `spike`
answers one question by real work (`unknowns.md`).

Recommend one in a sentence or two, and let the user overrule it. Process that
doesn't fit the change is the main reason teams drop spec-driven workflows.

**Change requests:** when anyone asks to change scope, behaviour, the design
or the plan of a change in flight, record it with `cr add` (`--by`: who asked)
and keep working.
Never edit a locked design, or a running sprint's backlog, because someone
asked in chat. Follow `change-requests.md`.

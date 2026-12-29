# Design: how specmaker is put together, and why

This document explains the principles behind specmaker, the problem behind
each design decision, the phase model, and how it stays portable across agent
harnesses. Specmaker is MIT-licensed; the projects whose ideas it adapts are
thanked in the [README](https://github.com/ayunaoss/ayuna-specmaker#acknowledgements).

```mermaid
flowchart TB
  H([People]) == "decide: sign" ==> rules
  subgraph judge [Judgement: the model]
    direction LR
    A[Agent:<br/>talks, designs, builds] ~~~ R[Fresh reviewers<br/>and verifier]
  end
  subgraph rules [Rules: the command]
    direction LR
    N[next, guide] ~~~ C[check, gates, archive] ~~~ S[ask, sign, audit]
  end
  subgraph files [Memory: files in Git]
    direction LR
    D[(docs/design/)] ~~~ W[(specmaker/)]
  end
  judge -- "what next?" --> rules
  rules -- "step, guide, or no" --> judge
  judge --> files
  rules --> files
```

## 1. Principles

1. **One small skill.** No slash commands and no agent files are required. The project
    holds one [Agent Skill](https://opencode.ai/docs/skills/), a `SKILL.md` that OpenCode,
    Claude Code and other harnesses read. The guides of the phases come from the command,
    when their turn comes: `specmaker next`.
2. **Judgement in guides, rules in a script.** The model does conversation,
    drafting and review. A Python command does everything that
    must not depend on a model:
    - phase gates
    - artifact lint
    - the lock on an approved design
    - running quality gates
    - traceability
    - the update of the master design
3. **Files are the memory.** Every decision, finding and verdict is on disk.
    Any session can resume from `status` and the ledger.
4. **Fresh eyes review, humans decide.** Context-free reviewers find the gaps.
    Only a named person can approve a design or a sprint.
5. **Evidence over claims.** Before a person signs a sprint, the script checks:
    - gate results, bound to the content of the code
    - that a test with the scenario's ID in its name passed, from the results file
    - changed files compared with the plan

## 2. Problems that shaped the design

Each row pairs a recurring problem (seen in design-first workflows generally, in
our own audits and tests, or while running specmaker on real projects) with the
decision it led to.

| Problem | Specmaker decision |
|---|---|
| Reviews never converge; reviewers re-open settled decisions; findings with no basis | Every finding cites evidence (`doc:`/`code:`/`absent:`) or is a non-blocking `question`. An append-only ledger is given to reviewers so declined items are not re-raised. After an edit, only the reviewers concerned read it again. Two re-review rounds at most. Reviewers report defects only, never improvement ideas, and a fix removes its defect and adds no scope; exploring ideas belongs to the optional lens review in ideate |
| Token cost of reviewer swarms | Presets (2 / 5 / 7 reviewers) chosen by risk; reviewer count stated before dispatch; reports written per reviewer so an interrupted run resumes without repeating work |
| State lost on context compaction; files overwritten across features | Per-change folders; round-numbered reports; script-owned `change.json`; `status` prints the next step |
| No implementation or verification phase after the design | Sprint phase with recorded git base, script-run quality gates, proof of each scenario from the test results, a fresh verifier and a person's signature |
| Reviewer isolation leaks (AGENTS.md injected, parent context visible) | Isolation probe before the first dispatch; partial isolation is recorded in each report; cold-read fallback in a new session instead of a fake review |
| Same model drafts and reviews, sharing blind spots | Optional reviewer model or agent in `project.md`; the model is recorded in each report |
| Long, rule-heavy prompts; resource paths failing on some harnesses | One small `SKILL.md` with the safety rules; everything else is a short guide that `next` prints when its turn comes. Guides come from the installed command, so no harness has to find a folder; few "CRITICAL" markers |
| Too heavy for small changes | Triage: skip / lite / full; lite track skips ideate and writes a shorter record, uses the quick preset, has one signature at the end and a short retro. The script checks the limits of lite and refuses a change that is over them |
| Gates block automation, yet some users want hands-on control | `Mode: guided \| autopilot`; only a person's decisions are absolute: the design with its plan and appetite, each sprint, change requests, rewinds, dropping a change, an amendment over the limit, a looser mode, a new starting point |
| Updating the source of truth is fragile: renames, dropped scenarios, conflicting changes | Section 8 of a record holds whole blocks of the final text, each marked added, modified or removed. `archive` copies them in; a second read checks that each is there word for word and that nothing else changed. Requirements have stable IDs that are never used again; a fingerprint of each changed block catches concurrent changes; a feature's `Needs` in the roadmap orders them |
| Parser and archive gaps: fences, hidden headings, text that is never copied, stray files, removals nobody traces, half-written archives | Markdown is read by a standard parser (an unclosed code block is an error); text in no block is an error; pages have fixed groups; `design --lint` checks the master, and `check` checks it as it will be after the change; removed requirements need a `**Removes**` story and retired scenario IDs may not stay in tests or code; archive writes all files or none |
| Ticked checkboxes are not evidence; archive with zero tasks done | Gates run by the script and bound to the code; `ask` and `sign` both check everything again; archive requires all sprints signed |
| Several documents describe one design and contradict each other | One record per change and one master design; nothing is defined twice. A `consistency` reviewer reads every change |
| Decisions and design documents disappear into the archive | Records stay in `docs/design/decisions/`; decisions that are costly to reverse also get a block under Key decisions in the master; a changed block names its record |
| The design is lost when the tool goes, or an old one blocks a fresh start | `docs/design/` is complete without `specmaker/`; `init` starts a new workspace for an existing design and keeps its records as history |
| Ideas that are given up leave folders, plan rows and half-built code behind | A draft is deleted; `ask <id> drop` needs the reason, checks that no code of the change is left, and keeps the record; `new --again` starts the feature again under a new ID |
| No traceability between requirements, tests and code; a skipped test, or an ID in a comment, counted as proof | A test carries the scenario's ID in its name, and `gates` reads in the results files (JUnit XML) which scenarios passed. A missing or skipped one is accepted by name or fixed; a failed one can't be accepted |
| Requirements get weaker over several rounds of review and fixes, and nobody decides it | `check --prepare-review` keeps each reviewed version and lists every difference from the first one, the approved one and the master. Each reviewer marks each item as same, stronger or weaker; one "weaker" stays open until it is restored or a person accepts it by name |
| Code changed after the approval, by a rebase or on another branch, confuses a check that is tied to commit IDs | Every check compares the content of files, never commit IDs. Work of teammates on main isn't counted as the change's own |
| Skills fire in projects that never set them up; users want explicit-only | The skill stops when `next` finds no workspace and the user didn't ask for specmaker by name |
| A gate that relies on "no terminal" can be faked with a pty wrapper, and a sandbox doesn't help (found in our own audit) | `Human gates: signed` (default): `ask` checks everything and leaves one question, and a person answers it with `sign`. Every decision is a statement of what was approved (fingerprints of the design, the plan, the reports, the evidence and the code), SSH-signed (`ssh-keygen -Y`, namespace `specmaker`) and verified against an allowed-signers file outside the repository. Statements form a hash-linked, gap-free chain bound to the change's unique ID and the repository's root commit. `change.json` is only a convenience copy: each step compares it with the statements, and signed evidence that changed later is an error. Hardware (sk) keys need a touch; `audit --base` in CI, with a signer list from CI configuration, is the enforcement point an agent cannot fake. OpenSSH 8.1+ is a hard requirement |
| An agent that cannot ask approves on its own (in a non-interactive run, the question tool was cancelled with "make reasonable assumptions", and the agent recorded an accreditation under the approver named in `project.md`) | In signed mode `sign` refuses to run outside an interactive terminal, and needs the person's key. The skill also says that not being able to ask is never a reason to go on. `unsigned` mode is for trials, and every statement and `status` say so |
| Agents ignore installed skills and improvise from the files ("where are we?" was answered without loading the skill) | `init` writes a managed block into `AGENTS.md` telling agents to run `specmaker next` and to load the skill first |
| Need to fix plans after implementation starts | `amend` reopens the design deliberately; the lock makes accidental edits visible |
| Random change requests mid-implementation create noise and erode the design | Change requests are recorded and parked (`cr add`); a sprint freeze admits only blockers; parked requests are triaged in batches at sprint boundaries by a person (`ask ... request`); class 0–3 decides where a request re-enters; `impact` traces changed requirements to stories, tests and sprints; a rewind takes back only the sprints' own files, with a backup and a new commit; the new approval reopens affected sprints, which must produce fresh evidence; an amendment limit flags a design that no longer fits |
| Spikes found after the design reopen signed-off sprints; the cycle feels endless, and late unknowns undo the speed of agentic coding | Spikes used to exist only as backlog stories, after the lock, and the readiness rule ("every open decision is a Blocker") rewarded guesses over honest questions. Now each design keeps an unknowns register (`U1`…) with a class: resolve, probe, spike or assume. Probes run before the review, where a change is still an edit. What needs real work gets a spike, a change of its own whose only product is an answer; the feature names it under `Needs`, and its design is approved only once that answer is on main. The readiness reviewer accepts registered unknowns and hunts unregistered guesses. Escaped unknowns are recorded (`ledger --kind escaped`), counted by `status`, and fed back by the retro. The full track needs the register, or the reason why there is none |
| The build is more creative than the approved design, most visibly in deployment and configuration work (extra resources, changed values), and it still gets signed | The approved design and plan are the whole scope: anything they do not name is not built, and a missing decision is a question. The File Boundary names files, not folders, and `check` holds backlog tasks to it (before, only a prompt did). Tracked files in folders named like build output count as changes. The verifier compares design and diff in both directions in a Design conformance table; an undeclared difference is a Blocker, a declared deviation a Major. An open Major stops the sprint until a person accepts it by name, and every deviation is shown and signed. An accepted difference from a block of the design is shown in the master as known |
| Agents write code faster than people can review it: one design review became a dozen sprints, a plan could exceed its stated capacity unnoticed, and an agent could retry the same failure for hours | Work is sized by the human effort to review it (XS to L; larger is refused), and the script holds four limits: an appetite in sprints, approved with the design; a sprint capacity; 3 failed attempts; 6 hours on a story, not counting time spent waiting for a person. None of this depends on how fast an agent writes. Before signing, a person has read the code of every M and L story; for smaller ones the evidence is enough. Reaching the last two is a question to the user, never another try. Sizes map to story points for trackers and for teams that keep points. The epic is a roadmap milestone and the feature is the change, so the backlog holds only stories and tasks. |
| Too many separate approvals | Only changes that keep the scrutiny the same: one signature covers the design, the plan and the appetite; on lite, one after the sprint covers everything. Fewer late spikes means fewer amendment rounds, each of which costs a request decision, a new approval and re-signed sprints. A signature per sprint and section-by-section design review are kept on purpose on the full track |
| Existing systems: describe them from their code | Adopt flow: docs-only baseline changes, one capability at a time, with code citations |
| Large designs, configurable root | One page per capability, with nested paths (`billing/invoices`); `--root` and `SPECMAKER_ROOT`; design hygiene guidance in retro |
| Change wording leaks into the design | Section 8 is written in end-state, present tense from the start; retro checks the wording |
| Tickets for teams | `export --format csv\|json` |
| Docs become unreadable to humans | A TL;DR block expected at the top of each record and report (lint warns when it is missing; review enforces it); word budgets; plain-English rules |

Principles specmaker holds to:

- the fresh-context reviewer idea and its rigour
- one master design that builds up over time
- a lightweight footprint that works with any tool
- humans staying in the design loop
- a deterministic update of the master that CI can check

## 3. Phase model

```mermaid
flowchart LR
  T{triage} -->|tiny| X[just do it]
  T -->|lite| P
  T -->|full| I[ideate<br/>record 1 to 5]
  I --> P[propose<br/>record 6 to 8]
  P --> A[accredit<br/>fresh review]
  A --> S[scrum<br/>backlog, sprint plan,<br/>approval, LOCK]
  S --> SP[sprint xN<br/>tests, gates, verifier,<br/>signature]
  SP --> R[retro<br/>lessons, archive]
  A -. docs-only .-> R
  SP -. amend .-> P
  S -. design rejected .-> P
```

| Gate | Enforced by | Human needed |
|---|---|---|
| ideate → propose | Sections 1 to 5 of the record are answered, the impact is confirmed, and the challenger's findings are settled | Agreement (guided mode) |
| propose → accredit | Design checks (the whole record, and the master and system map as they will be) | Agreement (guided mode) |
| accredit → scrum | Every reviewer the script named has a complete report about this version; every item marked; every Blocker reviewed again or settled in the ledger (never declined) | Agreement (guided mode); docs-only changes are **signed** here |
| design and plan (`ask design`) | The above, plus: weaker items accepted by name; backlog lint (complete story → task tree, sizes, sprint capacity and appetite, coverage, files in the File Boundary and in known components, dependencies, plan); carried Blockers in a story | **Yes, signed.** On lite: agreed in chat (`phase sprint --agreed`), if the change is within the limits of lite |
| sprint-start | Design, plan and appetite unchanged since the approval; the last decision committed; no code that no approved design lists | Only to accept such code (`--accept early-code:all`) |
| sprint (`ask sprint`) | Tasks, deviations, gates and verifier about exactly this code, passing scenarios, no unanswered STOP, design conformance, Majors and gaps accepted by name, lock, boundary (task files and component ownership) | **Yes, signed**, after reading the code of M and L stories. On lite it covers the design too |
| sprint → retro | All planned sprints signed, and their code unchanged; no test or code names a retired scenario; component paths match the system map | No |
| archive | Dependencies archived, no base drift (any changed block), no references to retired scenarios, the updated master verified and checked, written all-or-nothing | Agreement |

**System map (optional).** A repository is either a monorepo of libraries,
tools and applications or a single repo; specmaker does not span several
repositories. `docs/design/components.md` lists components of four kinds
(library, application, tool, script) with their paths, owned capabilities,
code dependencies (only on libraries) and, for tools and scripts, what they
support. A contract library (shared definitions such as `.proto` files) owns
no capability; every component that depends on it uses its contracts. It is a page of
the master, so a change edits it through section 8 like any other page, and the
map, the area pages and the code move together. `gates` runs the gates of the components a
sprint touches, their dependents, the users of any contract it changed, and
the tools and scripts supporting them, each in its own folder. It adds the
`project.md` gates when a shared or unowned file changed, a component in
scope has no gates, or no component changed, runs those marked `(always)` in
every sprint, and runs every gate when the scope is unknown. Components list their contracts
(the files they expose, in any format) and who uses them; a change declares
each contract it alters in its record, a breaking one with a decision and an update
of every user in the same change. Without the file the project is one
component and no rule applies.

**Roadmap (optional).** `specmaker/roadmap.md` lists milestones in order, each with a goal and a
table of features: priority, needs, risk and sprints. The script works out the order. The
file changes only by signature: a change of kind `roadmap` for features that haven't started, a
feature's own approval for its own row, a spike's for the rows its answer changes. A design is approved
only when everything it needs is archived on main. Progress is read from the changes themselves, so the
file holds only the plan, and it is linted strictly so that a typo can't drop a feature.

## 4. Harness portability

| Concern | Approach |
|---|---|
| Discovery | Standard `<name>/SKILL.md` folders; names match `^[a-z0-9]+(-[a-z0-9]+)*$`; frontmatter limited to `name`, `description`, `license`, `compatibility`, `metadata` |
| One skill | `init` writes one `SKILL.md` to `.agents/skills/specmaker/`, with a link for Claude Code, and a block in `AGENTS.md` (and `CLAUDE.md`, when there is one). Guides, reviewer instructions and templates come from the installed package, so text and program always have the same version, and an agent can't change the checks by editing the project |
| Subagents | `guide reviewing` maps the dispatch tool per harness (OpenCode `task`/`subagent`, Claude Code `Agent`, Codex `spawn_agent`, Antigravity `invoke_subagent`) |
| No subagents | Cold-read mode via a new session |
| Script | A Python 3.12 package, `src/ayuna_specmaker/`, installed as a command with uv; no network; Git required, to tell which code belongs to a change; OpenSSH 8.1+ required for signed decisions. Supported: Linux, macOS, WSL2. Markdown blocks are read with `markdown-it-py`, and JSON files are validated with `pydantic`; `uv.lock` pins every library. Modules import one way only (a layer order checked by the tests), and a size limit per module is a review trigger |
| Setup | `init`, `update` and `uninstall`, which only a person runs. They set up Claude Code, OpenCode, Codex and Antigravity, show every change to a settings file and ask first. The command rules forbid the agent to run `sign`, `approvers add` and the three setup commands. The rules match command text, so they prevent accidents; the signing key is the control |
| Version line | `project.md` records the version line. A command that writes stops on a project of another line and names the command that installs the right one; `update` moves a project, never in the middle of a sprint, a request or a review |
| Install check | `doctor`: requirements, the skill, blocks and command rules compared with the installed version, old copies an agent may load instead, workspace setup (approvers, Quality Gates placeholder), and a check of `docs/design/`, and of `roadmap.md` when it exists |
| Reviewer isolation | `doctor --isolation start` prints a canary into the parent agent's context and a probe prompt without it; `check` reads the probe's answer: canary present means the subagent sees the parent conversation (`none`, use cold-read mode); instruction files named means `partial`; otherwise `full`. Only the canary's hash is kept, outside the repository |
| Project instructions | `init` writes the managed block to `AGENTS.md`, and also to `CLAUDE.md` when one exists, because Claude Code reads `AGENTS.md` only when there is no `CLAUDE.md` |

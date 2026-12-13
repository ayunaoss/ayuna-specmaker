# Design: how specmaker was put together, and why

Specmaker adapts the strongest ideas of two open-source spec-driven workflows:

- [Elephant-Goldfish Model (EGM)](https://github.com/google/elephant-goldfish-model),
  Apache-2.0
- [OpenSpec](https://github.com/Fission-AI/OpenSpec), MIT

Specmaker itself is MIT-licensed. It also adds an agile delivery layer that neither has. No text or code was
copied: specmaker re-implements the concepts with its own wording, formats and
script. This document explains what was taken, what was changed, and the user
feedback behind each choice.

## 1. Principles

1. **Skills only.** No slash commands and no agent files are required. Each
   phase is an [Agent Skill](https://opencode.ai/docs/skills/) folder with
   `SKILL.md`, `references/`, `assets/` and (in the core skill) `scripts/`. The
   same folders work in OpenCode, Claude Code and other harnesses that read
   `SKILL.md`.
2. **Judgement in skills, rules in a script.** The model does conversation,
   drafting and review. A standard-library Python script does everything that
   must not depend on a model:
   - phase gates
   - artifact lint
   - the accreditation lock
   - running quality gates
   - traceability
   - the spec merge
3. **Files are the memory.** Every decision, finding and verdict is on disk.
   Any session can resume from `status` and the ledger.
4. **Fresh eyes review, humans decide.** Context-free reviewers find the gaps.
   Only a named human can approve a design or sign off a sprint.
5. **Evidence over claims.** Sign-off checks:
   - gate results recorded against a commit
   - tests found by scenario ID
   - changed files compared with the plan

## 2. What came from where

| Idea | Source | Specmaker form |
|---|---|---|
| Elephant drafts with full context; goldfish review with none | EGM | `references/goldfish.md`; reviewers get file paths only |
| Conversational brainstorming that challenges the user, one question at a time | EGM brainstorm | `specmaker-ideate` → `hld.md` |
| Section-by-section drafting with consensus gates and contradiction stops | EGM draft | `specmaker-propose` |
| Staged persona reviews (zoom-out, comprehension, critic, readiness) | EGM review | `specmaker-accredit` presets and personas |
| Paraphrase-first comprehension test | EGM comprehension persona | `personas/comprehension.md` |
| Zero-decision implementation readiness standard | EGM standards | `personas/readiness.md` |
| Finding triage: fix / contest / decline / escalate | EGM resolve | Convergence rules in `goldfish.md` |
| Drift report between design and code | EGM drift-report | `specmaker-retro` part B + `coverage` |
| Living specs vs change folders | OpenSpec | `specmaker/specs/` vs `specmaker/changes/<id>/` |
| Delta specs (ADDED / MODIFIED / REMOVED), SHALL + WHEN/THEN scenarios | OpenSpec | `references/spec-format.md` |
| Archive merges deltas into living specs | OpenSpec | `specmaker.py archive` |
| Project context and per-artifact rules (`config.yaml`) | OpenSpec | `specmaker/project.md` (Rules by Phase) |
| Explore before proposing | OpenSpec explore | ideate phase |
| Epics → features → stories → tasks, sprints, DoR/DoD | Agile/Scrum | `specmaker-scrum`, `specmaker-sprint` |
| ADRs as first-class, project-wide records | (requested by OpenSpec users) | `adrs/` per change, promoted to `specmaker/adrs/` |

## 3. User feedback that changed the design

Before building, we read the issue trackers and discussions of both projects:

- EGM: about 170 issues and 19 discussions, plus Hacker News and blog posts
- OpenSpec: about 816 issues, ranked by activity, with the top 45 issues and
  12 discussions read in full, plus outside reviews

The table maps each recurring complaint to a decision. Issue numbers refer to
each project's GitHub repository.

| Pain reported | Evidence | Specmaker decision |
|---|---|---|
| Reviews never converge; reviewers re-open settled decisions; findings with no basis | EGM HN thread, #408, #433 | Every finding cites evidence (`doc:`/`code:`/`absent:`) or is a non-blocking `question`. An append-only ledger is given to reviewers so declined items are not re-raised. Re-review covers changed sections only. Hard round cap |
| Token cost of reviewer swarms | EGM #385, #528 | Presets (2 / 5 / 7 reviewers) chosen by risk; reviewer count stated before dispatch; reports written per reviewer so an interrupted run resumes without repeating work |
| State lost on context compaction; files overwritten across features | EGM #437, #278, #448 | Per-change folders; round-numbered reports; script-owned `change.json`; `status` prints the next step |
| No implementation or verification phase after the spec | EGM #367, #436 | Sprint phase with recorded git base, script-run quality gates, a scenario→test trace, a fresh verifier and a human sign-off |
| Reviewer isolation leaks (AGENTS.md injected, parent context visible) | EGM #237, #146 | Isolation probe before the first dispatch; partial isolation is recorded in each report; cold-read fallback in a new session instead of a fake review |
| Same model drafts and reviews, sharing blind spots | EGM #358 | Optional reviewer model or agent in `project.md`; the model is recorded in each report |
| Long, rule-heavy prompts; resource paths failing on some harnesses | EGM #371, #455, #477 | Shared rules in one `conventions.md`; each SKILL.md is small; a one-line locate command that finds the core skill (`$SM`) on every harness; few "CRITICAL" markers |
| Too heavy for small changes | EGM #460, #258; OpenSpec bake-off (D#1159) | Triage: skip / lite / full; lite track skips HLD and epics, uses the quick preset, and keeps accreditation and retro with short records |
| Gates block automation, yet some users want hands-on control | EGM #288, Herd spike | `Autonomy: guided \| autopilot`; only the human gates in conventions §4 are absolute (verdict, plan approval, accepting prior code, sprint sign-off, change-request decision, rewind, amending over budget or wording only, loosening the gate mode) |
| Merge by header text is fragile: renames, dropped scenarios, conflicting changes | OpenSpec #1112, #1246, #1697, #2033 | Stable requirement and scenario IDs; merge by ID; no RENAMED (renames are MODIFIED); independent post-merge verification; base-hash check against concurrent changes; `depends_on` |
| Parser and archive gaps: fences, hidden headings, text that never merges, stray files, removals nobody traces, half-written archives | Our logic review against OpenSpec (2026-11-26) | CommonMark fences (``` and ~~~, unclosed is an error); non-scenario headings inside a requirement are errors; unmerged delta text warns; only `specs/<capability>/spec.md` is read; Purpose rules; `spec --lint` and a lint of the merge result; REMOVED requirements need a `**Removes**` story and retired scenario IDs may not stay in tests or code; archive writes all files or none |
| Ticked checkboxes are not evidence; archive with zero tasks done | OpenSpec #1652, #1142 | Gates run by the script and recorded with a commit SHA; sign-off re-checks everything; archive requires all sprints signed off |
| No cross-artifact review; contradictions between design and specs | OpenSpec #783 | A dedicated `consistency` reviewer is required on every full-track change |
| ADRs and design docs disappear into the archive | OpenSpec #557, #1980 | ADRs promoted to the project-wide `specmaker/adrs/` at archive |
| No traceability between requirements, tests and code | OpenSpec D#743, #2167 | `trace` and `coverage` find scenario IDs in test files |
| Skills fire in projects that never set them up; users want explicit-only | OpenSpec #1645, #2156 | Workspace guard in every skill; installer `--explicit-only` |
| A gate that relies on "no terminal" can be faked with a pty wrapper, and a sandbox doesn't help | Our own audit (2026-11-25) | `Human gates: signed` (default): every human decision is a statement bound to what was approved (design lock digest, sprint run and evidence digests, request decision), SSH-signed (`ssh-keygen -Y`, namespace `specmaker`) and verified against an allowed-signers file outside the repository. Statements form a hash-linked, gap-free chain bound to the change's unique ID and the repository's root commit; every record must match its statement field for field and every statement must belong to a record; sign-offs are re-checked against current evidence, approved requirement text and later rewinds; request statuses must follow from signed decisions (all found necessary by a second independent review, which forged approvals against a field-subset design); hardware (sk) keys need a touch; `verify --require-signed` in CI, with a signer list from CI configuration, is the enforcement point an agent cannot fake. OpenSSH 8.1+ is a hard requirement. For the weaker `terminal` mode: Each decision records its terminal and parent processes; `status` flags decisions recorded inside an agent's process tree; the gate mode fails closed and is fixed per change; conventions forbid terminal wrappers. `change.json` is not tamper-proof either; it is committed, so git history is the audit trail |
| An agent that cannot ask approves on its own | Our OpenCode 2.4.1 test: in a non-interactive run, the question tool was cancelled with "make reasonable assumptions", and the agent recorded an accreditation under the approver named in `project.md` | `Human gates: terminal` (opt-in, weaker than the `signed` default): `accredit` and `signoff` record only when a person types a name at an interactive terminal (agent shells have none). Skills also say that not being able to ask is never a reason to pass a gate |
| Agents ignore installed skills and improvise from the files | Our own OpenCode 2.4.1 test: "where are we?" was answered without loading the skill | `init` writes a managed block into `AGENTS.md` telling agents to load `specmaker` first |
| Need to fix plans after apply | OpenSpec #821, #618 | `amend` reopens the design deliberately; the lock makes accidental edits visible |
| Random change requests mid-implementation create noise and erode the specs | The user's experience with OpenSpec; the same issues lack any intake control | Change requests are recorded and parked (`cr add`); a sprint freeze admits only blockers; parked requests are triaged in batches at sprint boundaries by a human (`cr decide`); class 0–3 decides where a request re-enters; `impact` traces changed requirements to stories, tests and sprints; `rewind` discards code with a backup and a new commit; re-approval reopens affected signed-off sprints, which must produce fresh evidence; an amendment budget flags a design that no longer fits |
| Spikes found after HLD and LLD reopen signed-off sprints; the cycle feels endless, and late unknowns undo the speed of agentic coding | The user's experience running specmaker 0.2.0 on two projects (2026-12) | Spikes used to exist only as backlog stories, after the lock, and the readiness rule ("every open decision is a Blocker") rewarded guesses over honest questions. Now each design keeps an unknowns register (`U1`…) with a class: resolve, probe, spike or assume. Probes run before accreditation, where a change is still an edit. What only a sprint can answer is planned as spike stories in sprint 1, with dependent stories after them (`check` enforces it), so a disproved assumption changes nothing signed off. The readiness persona accepts registered unknowns and hunts unregistered guesses. Escaped unknowns are recorded (`ledger --kind escaped`), counted by `status`, and fed back by the retro. Required only on the full track for changes created after the feature, so changes already in flight are not affected |
| Too many separate approvals | The same user | Only changes that keep the scrutiny the same: `Plan approval timing: with-verdict` lets one signed decision cover the design and the plan (the person reviews both, the statement binds both digests); fewer late spikes means fewer amendment rounds, each of which costs a request decision, a verdict, a plan approval and re-signed sprints. Per-sprint sign-off and section-by-section design review are kept on purpose |
| Brownfield: generate specs from existing code | OpenSpec #724, D#739 | Adopt flow: docs-only baseline changes, one capability at a time, with code citations |
| Large or hierarchical specs, configurable root | OpenSpec #662, #697 | Nested capability paths (`billing/invoices`); `--root` and `SPECMAKER_ROOT`; spec hygiene guidance in retro |
| Change wording leaks into living specs | OpenSpec #678 | Deltas are written in end-state, present tense from the start; retro checks the wording |
| Tickets for teams | EGM #415 | `export --format csv\|json` |
| Docs become unreadable to humans | EGM D#563, #214 | A TL;DR block expected at the top of each document (lint warns when it is missing; review enforces it); word budgets; plain-English rules |

What both communities praised, and specmaker keeps:

- the fresh-context reviewer idea and its rigour
- living specs that build up over time
- a lightweight footprint that works with any tool
- humans staying in the design loop
- a deterministic merge that CI can check

## 4. Phase model

```mermaid
flowchart LR
  T{triage} -->|tiny| X[just do it]
  T -->|lite| P
  T -->|full| I[ideate<br/>hld.md]
  I --> P[propose<br/>lld, specs, ADRs]
  P --> A[accredit<br/>goldfish + human verdict<br/>LOCK]
  A --> S[scrum<br/>backlog, sprint plan]
  S --> SP[sprint xN<br/>tests, gates, verifier,<br/>human sign-off]
  SP --> R[retro<br/>lessons, merge, archive]
  A -. docs-only .-> R
  SP -. amend .-> P
  A -. rejected / amend .-> P
```

| Gate | Enforced by | Human needed |
|---|---|---|
| ideate → propose | HLD lint | Agreement (guided mode) |
| propose → accredit | Design lint (HLD, LLD, specs, ADRs, system delta) | Agreement (guided mode) |
| verdict | Lint + minimum lenses with complete reports + every Blocker re-reviewed or settled in the ledger (never declined) + accreditation record | **Yes, SSH-signed** (or typed at a terminal, or named in chat, if configured) |
| accredit → scrum | Verdict approved or conditional, lock intact | No |
| scrum → sprint | Backlog lint (complete epic → feature → story → task tree, coverage, files in known components, dependencies, plan) and a current plan approval | **Yes, plan approval** (`approve-plan`; signed in signed mode; `Plan approval: full \| all \| off`) |
| sprint-start | Plan unchanged since approval; no code changed since the last checkpoint (design approval, sign-off, rewind) | Only to accept prior code (`--accept-prior`) |
| sprint sign-off | Tasks, deviations, gates at HEAD, verifier verdict, lock, boundary (task files and component ownership), trace | **Yes, SSH-signed** (or typed at a terminal, or named in chat, if configured) |
| sprint → retro | All planned sprints signed off; no test or code names a retired scenario; component paths match the system map | No |
| archive | Dependencies archived, no base drift (requirements and components), no references to retired scenarios, spec and system merges verified and linted, written all-or-nothing | Agreement |

**System map (optional).** A repository is either a monorepo of libraries,
tools and applications or a single repo; specmaker does not span several
repositories. `specmaker/system.md` lists components of four kinds
(library, application, tool, script) with their paths, owned capabilities,
code dependencies (only on libraries) and, for tools and scripts, what they
support. A contract library (shared definitions such as `.proto` files) owns
no capability; every component that depends on it uses its contracts. A change edits it through a system delta with the same ADDED,
MODIFIED and REMOVED model as specs, so the map, the specs and the code move
together. Front matter holds only map-wide settings in a strict YAML subset
(the script stays standard-library only); components stay Markdown so their
deltas merge like requirements. `gates` runs the gates of the components a
sprint touches, their dependents, the users of any contract it changed, and
the tools and scripts supporting them, each in its own folder. It adds the
`project.md` gates when a shared or unowned file changed, a component in
scope has no gates, or no component changed, runs those marked `(always)` in
every sprint, and runs every gate when the scope is unknown. Components list their contracts
(the files they expose, in any format) and who uses them; a change declares
each contract it alters in the LLD, a breaking one with an ADR and an update
of every user in the same change. Without the file the project is one
component and no rule applies.

**Roadmap (optional).** `specmaker/roadmap.md` lists milestones in order, each
with a goal and the changes it groups. Progress is read from the changes
themselves (planned, active, archived, matched by the id in `change.json`), so
the file holds only the plan. It is advisory: hard ordering stays with
`depends_on`, and nothing is gated on milestones. It is edited directly and
reviewed, and linted strictly so a typo cannot drop a change from the plan.

## 5. Harness portability

| Concern | Approach |
|---|---|
| Discovery | Standard `<name>/SKILL.md` folders; names match `^[a-z0-9]+(-[a-z0-9]+)*$`; frontmatter limited to `name`, `description`, `license`, `compatibility`, `metadata` |
| Shared files | The installer keeps all seven skills side by side. Each SKILL.md starts with a one-line locate command (`$SPECMAKER_HOME`, then project and global skill folders), because OpenCode 2.4 hands the agent the skill text without its folder path (verified while building: the agent had to search for the script) |
| Subagents | `goldfish.md` maps the dispatch tool per harness (OpenCode `task`/`subagent`, Claude Code `Agent`, Codex `spawn_agent`, Antigravity `invoke_subagent`) |
| No subagents | Cold-read mode via a new session |
| Script | Python 3.8+ standard library only; no network; git optional; OpenSSH 8.1+ required for signed human gates. Supported: Linux, macOS, WSL2. `scripts/specmaker.py` is a thin entry file over the `specmaker_core/` package inside the skill folder, so it runs with no install step; it writes no bytecode there. Modules import one way only (a layer order checked by the tests), and a size limit per module is a review trigger. There is no pip package: the rules read the skill's own templates, which live next to the script |
| Distribution | `skills/` is discovered by the `npx skills` CLI, which copies whole folders, keeps them as siblings and keeps the executable bit. The repository root is also a Claude Code plugin and a one-plugin marketplace (`.claude-plugin/plugin.json`, `marketplace.json`; `claude plugin validate .` passes), a Codex plugin (`.codex-plugin/plugin.json`, marketplace `.agents/plugins/marketplace.json`) and an Antigravity plugin (`.antigravity-plugin/plugin.json`, which takes precedence over a root `plugin.json`). Each harness has its own manifest folder because Antigravity's schema rejects unknown keys, so no shared root `plugin.json` exists. All three point at the same `skills/` folders. `install.sh` covers setups without Node (`--agent antigravity` for `~/.gemini/config/skills`) |
| Install check | `doctor`: requirements, all seven skills side by side at one version, other installed copies an agent may load instead, workspace setup (approvers, instruction-file block, Quality Gates placeholder, Plan approval setting), and a lint of `system.md` and `roadmap.md` when they exist |
| Reviewer isolation | `doctor --isolation start` prints a canary into the parent agent's context and a probe prompt without it; `check` reads the probe's answer: canary present means the subagent sees the parent conversation (`none`, use cold-read mode); instruction files named means `partial`; otherwise `full`. Only the canary's hash is kept, outside the repository |
| Claude Code locate | `${CLAUDE_SKILL_DIR}` is substituted in the skill text, so the locate command's first candidate after `$SPECMAKER_HOME` is exact in plugin and plain-skills modes. The plugin cache (`~/.claude/plugins/cache/*/specmaker/*/`) is a fallback |
| Project instructions | `init` writes the managed block to `AGENTS.md`, and also to `CLAUDE.md` when one exists, because Claude Code reads `AGENTS.md` only when there is no `CLAUDE.md` |

Roadmap:

- Optional per-harness reviewer agent definitions with read-only permissions.

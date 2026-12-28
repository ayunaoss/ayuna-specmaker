# Design: how specmaker was put together, and why

This document explains the principles behind specmaker, the problem behind
each design decision, the phase model, and how it stays portable across agent
harnesses. Specmaker is MIT-licensed; the projects whose ideas it adapts are
thanked in the [README](../README.md#acknowledgements).

## 1. Principles

1. **Skills only.** No slash commands and no agent files are required. Each
   phase is an [Agent Skill](https://opencode.ai/docs/skills/) folder with
   `SKILL.md`, `references/` and `assets/`. The
   same folders work in OpenCode, Claude Code and other harnesses that read
   `SKILL.md`.
2. **Judgement in skills, rules in a script.** The model does conversation,
   drafting and review. A Python command does everything that
   must not depend on a model:
   - phase gates
   - artifact lint
   - the accreditation lock
   - running quality gates
   - traceability
   - the update of the master design
3. **Files are the memory.** Every decision, finding and verdict is on disk.
   Any session can resume from `status` and the ledger.
4. **Fresh eyes review, humans decide.** Context-free reviewers find the gaps.
   Only a named human can approve a design or sign off a sprint.
5. **Evidence over claims.** Sign-off checks:
   - gate results recorded against a commit
   - tests found by scenario ID
   - changed files compared with the plan

## 2. Problems that shaped the design

Each row pairs a recurring problem (seen in design-first workflows generally, in
our own audits and tests, or while running specmaker on real projects) with the
decision it led to.

| Problem | Specmaker decision |
|---|---|
| Reviews never converge; reviewers re-open settled decisions; findings with no basis | Every finding cites evidence (`doc:`/`code:`/`absent:`) or is a non-blocking `question`. An append-only ledger is given to reviewers so declined items are not re-raised. Re-review covers changed sections only. Hard round cap. Reviewers report defects only, never improvement ideas, and a fix removes its defect and adds no scope; exploring ideas belongs to the optional lens review in ideate |
| Token cost of reviewer swarms | Presets (2 / 5 / 7 reviewers) chosen by risk; reviewer count stated before dispatch; reports written per reviewer so an interrupted run resumes without repeating work |
| State lost on context compaction; files overwritten across features | Per-change folders; round-numbered reports; script-owned `change.json`; `status` prints the next step |
| No implementation or verification phase after the design | Sprint phase with recorded git base, script-run quality gates, a scenario→test trace, a fresh verifier and a human sign-off |
| Reviewer isolation leaks (AGENTS.md injected, parent context visible) | Isolation probe before the first dispatch; partial isolation is recorded in each report; cold-read fallback in a new session instead of a fake review |
| Same model drafts and reviews, sharing blind spots | Optional reviewer model or agent in `project.md`; the model is recorded in each report |
| Long, rule-heavy prompts; resource paths failing on some harnesses | Shared rules in one `conventions.md`; each SKILL.md is small; a one-line locate command that finds the core skill (`$SM`) on every harness; few "CRITICAL" markers |
| Too heavy for small changes | Triage: skip / lite / full; lite track skips ideate and writes a shorter record, uses the quick preset, and keeps accreditation and retro with short records |
| Gates block automation, yet some users want hands-on control | `Autonomy: guided \| autopilot`; only the human gates in conventions §4 are absolute (verdict, plan approval, accepting prior code, sprint sign-off, change-request decision, rewind, amending over budget or wording only, loosening the gate mode, changing the appetite after the design is approved) |
| Updating the source of truth is fragile: renames, dropped scenarios, conflicting changes | Section 8 of a record holds whole blocks of the final text, each marked added, modified or removed. `archive` copies them in; a second read checks that each is there word for word and that nothing else changed. Requirements have stable IDs that are never used again; a fingerprint of each changed block catches concurrent changes; `depends_on` |
| Parser and archive gaps: fences, hidden headings, text that is never copied, stray files, removals nobody traces, half-written archives | Markdown is read by a standard parser (an unclosed code block is an error); text in no block is an error; pages have fixed groups; `spec --lint` checks the master, and `check` checks it as it will be after the change; removed requirements need a `**Removes**` story and retired scenario IDs may not stay in tests or code; archive writes all files or none |
| Ticked checkboxes are not evidence; archive with zero tasks done | Gates run by the script and recorded with a commit SHA; sign-off re-checks everything; archive requires all sprints signed off |
| Several documents describe one design and contradict each other | One record per change and one master design; nothing is defined twice. A dedicated `consistency` reviewer is required on every full-track change |
| Decisions and design documents disappear into the archive | Records stay in `docs/design/decisions/`; decisions that are costly to reverse also get a block under Key decisions in the master; a changed block names its record |
| The design is lost when the tool goes, or an old one blocks a fresh start | `docs/design/` is complete without `specmaker/`; `init` starts a new workspace for an existing design and keeps its records as history |
| Ideas that are given up leave folders, plan rows and half-built code behind | `archive --dropped` needs the reason, checks that no code of the change is left, and keeps the record once a person decided something on it; `new --again` starts the feature again under a new ID |
| No traceability between requirements, tests and code | `trace` and `coverage` find scenario IDs in test files |
| Skills fire in projects that never set them up; users want explicit-only | Workspace guard in every skill; installer `--explicit-only` |
| A gate that relies on "no terminal" can be faked with a pty wrapper, and a sandbox doesn't help (found in our own audit) | `Human gates: signed` (default): every human decision is a statement bound to what was approved (design lock digest, sprint run and evidence digests, request decision), SSH-signed (`ssh-keygen -Y`, namespace `specmaker`) and verified against an allowed-signers file outside the repository. Statements form a hash-linked, gap-free chain bound to the change's unique ID and the repository's root commit; every record must match its statement field for field and every statement must belong to a record; sign-offs are re-checked against current evidence, approved requirement text and later rewinds; request statuses must follow from signed decisions (all found necessary by a second independent review, which forged approvals against a field-subset design); hardware (sk) keys need a touch; `verify --require-signed` in CI, with a signer list from CI configuration, is the enforcement point an agent cannot fake. OpenSSH 8.1+ is a hard requirement. For the weaker `terminal` mode: Each decision records its terminal and parent processes; `status` flags decisions recorded inside an agent's process tree; the gate mode fails closed and is fixed per change; conventions forbid terminal wrappers. `change.json` is not tamper-proof either; it is committed, so git history is the audit trail |
| An agent that cannot ask approves on its own (in a non-interactive run, the question tool was cancelled with "make reasonable assumptions", and the agent recorded an accreditation under the approver named in `project.md`) | `Human gates: terminal` (opt-in, weaker than the `signed` default): `accredit` and `signoff` record only when a person types a name at an interactive terminal (agent shells have none). Skills also say that not being able to ask is never a reason to pass a gate |
| Agents ignore installed skills and improvise from the files ("where are we?" was answered without loading the skill) | `init` writes a managed block into `AGENTS.md` telling agents to load `specmaker` first |
| Need to fix plans after implementation starts | `amend` reopens the design deliberately; the lock makes accidental edits visible |
| Random change requests mid-implementation create noise and erode the design | Change requests are recorded and parked (`cr add`); a sprint freeze admits only blockers; parked requests are triaged in batches at sprint boundaries by a human (`cr decide`); class 0–3 decides where a request re-enters; `impact` traces changed requirements to stories, tests and sprints; `rewind` discards code with a backup and a new commit; re-approval reopens affected signed-off sprints, which must produce fresh evidence; an amendment budget flags a design that no longer fits |
| Spikes found after the design reopen signed-off sprints; the cycle feels endless, and late unknowns undo the speed of agentic coding | Spikes used to exist only as backlog stories, after the lock, and the readiness rule ("every open decision is a Blocker") rewarded guesses over honest questions. Now each design keeps an unknowns register (`U1`…) with a class: resolve, probe, spike or assume. Probes run before accreditation, where a change is still an edit. What only a sprint can answer is planned as spike stories in sprint 1, with dependent stories after them (`check` enforces it), so a disproved assumption changes nothing signed off. The readiness persona accepts registered unknowns and hunts unregistered guesses. Escaped unknowns are recorded (`ledger --kind escaped`), counted by `status`, and fed back by the retro. The full track needs the register, or the reason why there is none |
| The build is more creative than the approved design, most visibly in deployment and configuration work (extra resources, changed values), and it still signs off | The approved design and plan are the whole scope: anything they do not name is not built, and a missing decision is a question. The File Boundary names files, not folders, and `check` holds backlog tasks to it (before, only the skill text did). Tracked files in folders named like build output count as changes. The verifier compares design and diff in both directions in a Design conformance table; an undeclared difference is a Blocker, a declared deviation a Major. Sign-off stops on an open Major until a person accepts it, and prints and signs every deviation. Applies to changes created with `plan_guard` in `change.json`, so changes in flight keep their rules |
| Agents write code faster than people can review it: one design review became a dozen sprints, a plan could exceed its stated capacity unnoticed, and an agent could retry the same failure for hours | Work is sized by the human effort to review it (XS to L; larger is refused), and the script holds four limits: an appetite in sprints, approved with the design; a sprint capacity; 3 failed attempts; 6 hours on a story, not counting time spent waiting for a person. None of this depends on how fast an agent writes. At sign-off a person has read the code of every M and L story; for smaller ones the evidence is enough. Reaching the last two is a question to the user, never another try. Sizes map to story points for trackers and for teams that keep points. The epic is a roadmap milestone and the feature is the change, so the backlog holds only stories and tasks. Applies to changes created with `sizing` in `change.json`; earlier ones keep points, epics and their checks |
| Too many separate approvals | Only changes that keep the scrutiny the same: `Plan approval timing: with-verdict` lets one signed decision cover the design and the plan (the person reviews both, the statement binds both digests); fewer late spikes means fewer amendment rounds, each of which costs a request decision, a verdict, a plan approval and re-signed sprints. Per-sprint sign-off and section-by-section design review are kept on purpose |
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
  P --> A[accredit<br/>fresh review + human verdict<br/>LOCK]
  A --> S[scrum<br/>backlog, sprint plan]
  S --> SP[sprint xN<br/>tests, gates, verifier,<br/>human sign-off]
  SP --> R[retro<br/>lessons, archive]
  A -. docs-only .-> R
  SP -. amend .-> P
  A -. rejected / amend .-> P
```

| Gate | Enforced by | Human needed |
|---|---|---|
| ideate → propose | Sections 1 to 5 of the record are answered | Agreement (guided mode) |
| propose → accredit | Design checks (the whole record, and the master and system map as they will be) | Agreement (guided mode) |
| verdict | Lint + minimum lenses with complete reports + every Blocker re-reviewed or settled in the ledger (never declined) + accreditation record | **Yes, SSH-signed** (or typed at a terminal, or named in chat, if configured) |
| accredit → scrum | Verdict approved or conditional, lock intact | No |
| scrum → sprint | Backlog lint (complete story → task tree, sizes, sprint capacity and appetite, coverage, files in the approved File Boundary and in known components, dependencies, plan) and a current plan approval | **Yes, plan approval** (`approve-plan`; signed in signed mode; `Plan approval: full \| all \| off`) |
| sprint-start | Plan unchanged since approval; no code changed since the last checkpoint (design approval, sign-off, rewind) | Only to accept prior code (`--accept-prior`) |
| sprint sign-off | Tasks, deviations, gates at HEAD, no unanswered STOP, verifier verdict, design conformance, no unaccepted Major, lock, boundary (task files and component ownership), trace; the person confirms that the code of M and L stories was read | **Yes, SSH-signed** (or typed at a terminal, or named in chat, if configured) |
| sprint → retro | All planned sprints signed off; no test or code names a retired scenario; component paths match the system map | No |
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

**Roadmap (optional).** `specmaker/roadmap.md` lists milestones in order, each
with a goal and the changes it groups. Progress is read from the changes
themselves (planned, active, archived, matched by the id in `change.json`), so
the file holds only the plan. It is advisory: hard ordering stays with
`depends_on`, and nothing is gated on milestones. It is edited directly and
reviewed, and linted strictly so a typo cannot drop a change from the plan.

## 4. Harness portability

| Concern | Approach |
|---|---|
| Discovery | Standard `<name>/SKILL.md` folders; names match `^[a-z0-9]+(-[a-z0-9]+)*$`; frontmatter limited to `name`, `description`, `license`, `compatibility`, `metadata` |
| Shared files | The installer keeps all seven skills side by side. Each SKILL.md starts with a one-line locate command (`$SPECMAKER_HOME`, then project and global skill folders), because OpenCode 2.4 hands the agent the skill text without its folder path (verified while building: the agent had to search for the script) |
| Subagents | `review-protocol.md` maps the dispatch tool per harness (OpenCode `task`/`subagent`, Claude Code `Agent`, Codex `spawn_agent`, Antigravity `invoke_subagent`) |
| No subagents | Cold-read mode via a new session |
| Script | A Python 3.12 package, `src/ayuna_specmaker/`, installed as a command with uv; no network; git optional; OpenSSH 8.1+ required for signed human gates. Supported: Linux, macOS, WSL2. Markdown blocks are read with `markdown-it-py`; `uv.lock` pins every library. Modules import one way only (a layer order checked by the tests), and a size limit per module is a review trigger |
| Distribution | `skills/` is discovered by the `npx skills` CLI, which copies whole folders, keeps them as siblings and keeps the executable bit. The repository root is also a Claude Code plugin and a one-plugin marketplace (`.claude-plugin/plugin.json`, `marketplace.json`; `claude plugin validate .` passes), a Codex plugin (`.codex-plugin/plugin.json`, marketplace `.agents/plugins/marketplace.json`) and an Antigravity plugin (`.antigravity-plugin/plugin.json`, which takes precedence over a root `plugin.json`). Each harness has its own manifest folder because Antigravity's schema rejects unknown keys, so no shared root `plugin.json` exists. All three point at the same `skills/` folders. `install.sh` covers setups without Node (`--agent antigravity` for `~/.gemini/config/skills`) |
| Install check | `doctor`: requirements, all seven skills side by side at one version, other installed copies an agent may load instead, workspace setup (approvers, instruction-file block, Quality Gates placeholder, Plan approval setting), and a check of `docs/design/`, and of `roadmap.md` when it exists |
| Reviewer isolation | `doctor --isolation start` prints a canary into the parent agent's context and a probe prompt without it; `check` reads the probe's answer: canary present means the subagent sees the parent conversation (`none`, use cold-read mode); instruction files named means `partial`; otherwise `full`. Only the canary's hash is kept, outside the repository |
| Claude Code locate | `${CLAUDE_SKILL_DIR}` is substituted in the skill text, so the locate command's first candidate after `$SPECMAKER_HOME` is exact in plugin and plain-skills modes. The plugin cache (`~/.claude/plugins/cache/*/specmaker/*/`) is a fallback |
| Project instructions | `init` writes the managed block to `AGENTS.md`, and also to `CLAUDE.md` when one exists, because Claude Code reads `AGENTS.md` only when there is no `CLAUDE.md` |

Roadmap:

- Optional per-harness reviewer agent definitions with read-only permissions.

<p align="center"><img src="assets/specmaker.svg" alt="Ayuna specmaker logo" width="128"></p>

# Ayuna specmaker

**Spec-driven development for coding agents, as plain Agent Skills.** Specmaker
takes an idea through six phases:

- a design settled in conversation: why, impact, unknowns and approach
- a reviewed and approved record with the exact changes to the master design and
  testable requirements
- an agile backlog
- verified sprints
- one master design that grows with your system, and a decision record per change

It is built first for [OpenCode](https://opencode.ai) and works with any harness
that reads `SKILL.md` folders (Claude Code, Codex and others). There are no
slash commands to learn: you talk to your agent, and it loads the right phase.

```mermaid
flowchart LR
  I[ideate<br/>why · impact · approach] --> P[propose<br/>decisions · build plan · changes to the design] --> A[accredit<br/>fresh-eyes review<br/>+ human verdict] --> S[scrum<br/>stories · tasks · sprint plan] --> SP[sprint ×N<br/>build · verify · sign-off] --> R[retro<br/>learn · update the master · archive]
```

| Phase | Skill | You get |
|---|---|---|
| ideate | `specmaker-ideate` | Sections 1 to 5 of the change's decision record: why, impact, challenge, unknowns and risks, approach. Shaped by a challenging, one-question-at-a-time conversation |
| propose | `specmaker-propose` | An unknowns register, settled by reading, asking or time-boxed probes before the design is locked; sections 6 to 8 of the record: decisions, build plan, and the exact new text for the master design, with requirement and scenario IDs |
| accredit | `specmaker-accredit` | Reports from context-free reviewers, triage to convergence, `accreditation.md`, a named human's verdict. The design is then **locked** (hashed) |
| scrum | `specmaker-scrum` | `backlog.md`: stories (covering scenario IDs) → tasks (with exact files), sizes, a sprint plan within the agreed limits, CSV export |
| sprint | `specmaker-sprint` | Test-first code inside the agreed file boundary; script-run quality gates; scenario→test trace; a fresh verifier; a named human's sign-off |
| retro | `specmaker-retro` | Metrics and lessons fed back into `project.md`; the master design updated with the approved text; the change archived. Also runs drift checks |

The core skill, `specmaker`, sets up the workspace, decides how much process a
change deserves (**skip / lite / full**, see
[the tracks walkthrough](docs/walkthrough-tracks.md)), and resumes work from
the files. It
also carries a multi-language
[naming convention](skills/specmaker/references/naming.md) that every phase and
reviewer applies.

## Why specmaker

- **Fresh-context review.** The agent that wrote the design never reviews it.
  Reviewers start with an empty context and see only the files, so they find
  the gaps the author cannot see. Every finding cites evidence, and a decision
  ledger stops settled points from coming back.
- **One master design, one record per change.** `docs/design/` says how the
  system is now; each change's record says why it became so. A change proposes
  the exact new text, you approve it, and `archive` copies it in and checks the
  result. Requirements keep stable IDs. The folder is ordinary documentation
  and stays complete without specmaker.
- **Unknowns settled early.** Full-track designs list what they do not know. What
  an agent can answer is probed before the design is locked; what only a
  sprint can answer runs first, so later sprints are not reopened by surprises.
- **A locked design and signed human decisions.** An approved design is
  hashed. By default the verdict, plan approval and sprint sign-offs are
  signed with a person's SSH key, and `verify --require-signed` in CI rejects
  any decision an agent recorded on its own.
- **Built as approved.** Tasks may name only the files the design lists, the
  verifier compares design and code in both directions, and a departure from
  the design stops the sign-off until it is fixed or a person accepts it.
- **Evidence, not ticked boxes.** The script runs the quality gates and
  records them against a commit, keeps each sprint inside its file boundary,
  traces every scenario to a test, and a fresh verifier checks the design against
  the code.
- **An agile planning layer.** Roadmap milestones as epics, changes as features,
  stories tied to scenario IDs, and tasks with exact files; a sprint plan, and
  CSV export for issue trackers.
- **Limits that match human review.** Stories are sized XS to L by the effort to
  review them, and map to story points. A change has an appetite in sprints, a
  sprint has a capacity, and an agent stops and asks after 3 failed attempts or
  6 hours of work on a story. A person reads the code of the larger stories.
- **Decisions that outlive the change.** Records stay in `docs/design/decisions/`,
  and each changed part of the master names the record that explains it.
- **Change requests under control.** Requests are recorded and parked, and
  sprints are frozen except for blockers. A person triages them in batches;
  an accepted one goes through impact analysis, an amendment and
  re-approval, and reopens only the sprints it affects.
- **Process sized to the change.** Skip, lite or full tracks, and review cost
  presets.
- **Room to grow.** An optional system map of libraries, applications and
  tools that changes keep in step with the code, and a roadmap of milestones.

[docs/design.md](docs/design.md) explains the principles and the reason behind
each decision.

## Known issues in 0.5.0

These are planned to be fixed in 1.0. Until then, don't rely on `verify` alone.

| Issue | What to do |
|---|---|
| Code changed after the last sprint sign-off still passes `verify`, retro and archive | Compare the merged code with the signed commit before you archive |
| `verify` passes while a sprint is unsigned | Check `status` before you merge |
| A skipped test, or a test file that only mentions a scenario ID in a comment, counts as covered | Read the test run, not only the trace |
| Merging a teammate's work can block sprint start or sign-off | Merge between sprints. If `sprint-start` then refuses, a person checks the merged code and runs `sprint-start <id> N --accept-prior "<reason>"` |
| If a rebase removes the base commit, the file boundary check only warns. Before a sprint starts, code written too early then goes unnoticed without any warning | Don't rebase between the design approval and the last sign-off |
| Later edits to the ledger, plan (after sprint start), accreditation record, sprint file or sign-off time, and deleted design reviews, aren't noticed | Review changes under `specmaker/` in the pull request |
| `verify --base` reports approvals as deleted after a change is archived, or when your branch is behind main | Merge main first, then check that they moved to the archive folder |

## Install

You need Linux, macOS or WSL2, with [uv](https://docs.astral.sh/uv/) and OpenSSH
8.1+ (used to sign human approvals). Git is recommended. There are two parts: the
command that checks and records, and the skills your agent reads.

**First the command.** uv also fetches Python 3.12 if you don't have it:

```bash
uv tool install git+https://github.com/ayunaoss/ayuna-specmaker
```

**Then the skills.** Always install **all seven** skills: the phase skills rely on the
core `specmaker` skill.

**Any agent, with the [skills CLI](https://skills.sh)** (OpenCode, Claude Code,
Codex, Cursor and 70+ more), run in your project:

```bash
npx skills add ayunaoss/ayuna-specmaker --skill '*' -a opencode -a claude-code
```

**Claude Code plugin:**

```bash
claude plugin marketplace add ayunaoss/ayuna-specmaker
```

```bash
claude plugin install specmaker@ayuna
```

Inside a session: `/plugin marketplace add ayunaoss/ayuna-specmaker`, then
`/plugin install specmaker@ayuna`.

**Codex plugin:** `codex plugin marketplace add ayunaoss/ayuna-specmaker`, then
install `specmaker` from the `ayuna` marketplace.

**Antigravity plugin:**

```bash
agy plugin install https://github.com/ayunaoss/ayuna-specmaker
```

**Without Node, from a clone:**

```bash
../ayuna-specmaker/install.sh
```

This installs into `.agents/skills/`, the shared folder that OpenCode, Codex,
Cursor and others read. Use `--agent claude` for Claude Code,
`--agent opencode` for `.opencode/skills/`, `--agent antigravity --global`
for `~/.gemini/config/skills/`, `--global` for
your user folder, `--link` to symlink, and `--explicit-only` so the skills
load only when you name them.

Then check the installation with `specmaker doctor`. Details and invocation per agent are in [HOW-TO §1–2](docs/how-to.md#1-install).

## Update

Coming from 0.5.0 or older, first [install the command](#install). Then, and for
every later release, update both and start a new agent session:

```bash
uv tool upgrade ayuna-specmaker
```

```bash
npx skills update --source ayunaoss/ayuna-specmaker    # the skills CLI (any agent); add -g for a global install
```

```bash
claude plugin marketplace update ayuna && claude plugin update specmaker@ayuna    # the Claude Code plugin
```

```bash
codex plugin marketplace upgrade ayuna    # the Codex plugin
```

```bash
agy plugin install https://github.com/ayunaoss/ayuna-specmaker    # the Antigravity plugin: install again
```

```bash
git -C ../ayuna-specmaker pull && ../ayuna-specmaker/install.sh --force    # from a clone; same options as the install
```

An update doesn't touch `docs/design/` or `specmaker/`. **Coming from 0.5.0 or older,
first finish your open changes with that version:** this one can't read them, and
it doesn't convert their specs. Ask the agent to run `doctor` to confirm
the version. Details per harness are in [HOW-TO §1g](docs/how-to.md#1g-update).

## Uninstall

Remove the skills the way you installed them:

```bash
npx skills remove                              # choose the seven specmaker skills
claude plugin uninstall specmaker@ayuna        # the Claude Code plugin
../ayuna-specmaker/install.sh --uninstall      # from a clone; same --agent, --global or --target as the install
uv tool uninstall ayuna-specmaker              # the command
```

Your project's `docs/design/` and `specmaker/` folders (design, changes, approvals,
archive) are never touched, so a later reinstall carries on where you left off. If you are done
with specmaker, also delete the block between `<!-- specmaker:start -->` and
`<!-- specmaker:end -->` in `AGENTS.md` and `CLAUDE.md`. Codex, Antigravity and what stays on disk are in
[HOW-TO §1f](docs/how-to.md#1f-uninstall).

## Quick start

In OpenCode, inside your project:

```text
@specmaker set this project up
```

The agent creates `specmaker/` and fills in `project.md` with you. Most
importantly, it fills in **Quality Gates**: the commands that must pass before
any sprint is signed off. Then:

```text
@specmaker Session tokens never expire. I want them to time out after inactivity.
```

From there the agent guides you phase by phase. It asks one question at a
time and writes every artifact to a file. At the points where a human must
decide, the agent prints one command for you to run in your own terminal:
approving the design, approving the plan before any code is written, signing
off a sprint, deciding a change request, and
discarding code. The command **signs** the decision with your SSH key; a
hardware key needs a touch. Later steps, and CI, verify those signatures, so
an agent cannot approve its own work (see
[HOW-TO §4.4](docs/how-to.md#44-accredit--reviews-verdict-lock)). Register
your key once first: `approvers add` ([HOW-TO §3](docs/how-to.md#3-set-up-a-project)).
To pick up later, in any new session:

```text
@specmaker where are we?
```

## Learn by example

| Read | For |
|---|---|
| [docs/walkthrough.md](docs/walkthrough.md) | A real change, "idle session timeout", told as a story from idea to archive |
| [docs/walkthrough-tracks.md](docs/walkthrough-tracks.md) | Skip, lite or full: one day's three requests, each on its own track, and what each track runs |
| [docs/walkthrough-unknowns.md](docs/walkthrough-unknowns.md) | The full-track "share notes" change, replayed for real: unknowns written down, a probe run against the code before the lock, a spike planned first, design and plan approved in one decision, and an escaped unknown that costs one amendment and no rework |
| [docs/walkthrough-system.md](docs/walkthrough-system.md) | The same project grows into a library, a contract library, two applications and a tool, planned with a roadmap |
| [examples/acme-notes](examples/acme-notes) | Every artifact of that change, plus the code and tests; run the final archive step yourself. It is a **full-track** change, the heaviest lane: most everyday work is a skip or a lite change, as the tracks walkthrough shows |
| [docs/how-to.md](docs/how-to.md) | 22 recipes: lite changes, adopting an existing codebase, handling findings, deviations and amendments, tagging tests, exporting to Jira, drift checks, CI, troubleshooting, and the full command reference |
| [docs/design.md](docs/design.md) | Architecture, principles, and the problem behind each decision |

## Repository layout

```text
src/ayuna_specmaker/    the command: checks, lock, gates, trace, master design, signed approvals
skills/
  specmaker/            core: triage, routing, conventions, record format, review protocol
    references/
  specmaker-ideate/     SKILL.md, references/lenses.md
  specmaker-propose/    SKILL.md, references/decision-guide.md, assets/templates/probe.md
  specmaker-accredit/   SKILL.md, references/personas/*.md, assets/templates/accreditation.md, accreditation-lite.md
  specmaker-scrum/      SKILL.md, references/agile-guide.md, assets/templates/backlog.md
  specmaker-sprint/     SKILL.md, references/personas/verifier.md, assets/templates/sprint.md
  specmaker-retro/      SKILL.md, assets/templates/retro.md, retro-lite.md
examples/acme-notes/    worked example project
docs/                   how-to, walkthroughs, design
tests/                  script tests by feature (test_*.py, shared support.py), including checks that the example stays valid
.claude-plugin/          Claude Code plugin and marketplace manifests
.codex-plugin/          Codex plugin manifest (marketplace: .agents/plugins/marketplace.json)
.antigravity-plugin/    Antigravity plugin manifest
assets/specmaker.{svg,png} logo and plugin icon
pyproject.toml, uv.lock  the Python package and its exact library versions
install.sh
LICENSE                 MIT
```

## What lives in your project

```text
docs/design/                  the master design; its pages are written only by archive
  README.md                   overview, structure, key decisions, list of pages
  areas/<capability>.md       requirements, data, interfaces and flows of one capability
  components.md               optional system map: libraries, applications, tools, scripts
  decisions/<change-id>.md    one record per change: why, impact, decisions, plan
specmaker/
  project.md                  charter: stack, conventions, quality gates, review policy, approvers
  changes/<change-id>/        one folder per change in flight
  archive/YYYY-MM-DD-<id>/    finished changes
```

Commit both with your code.

## Development

You need uv. With [direnv](https://direnv.net), `direnv allow` once sets up
Python 3.12 and the environment; without it, `uv sync` does.

```bash
uv run ruff check --fix
```

```bash
uv run pytest
```

The tests drive the script through complete lifecycles in temporary git
repositories, including:

- lock breaks and out-of-boundary files
- stale gate runs and missing tests
- base drift between concurrent changes

They also check that the worked example still passes every check.

## Licence

MIT. See [LICENSE](LICENSE).

## Acknowledgements

Thank you to two projects whose ideas shaped specmaker:

- the [Elephant-Goldfish Model](https://github.com/google/elephant-goldfish-model)
  ([egm.dev](https://egm.dev)), by Google (Apache-2.0), for reviewing with a
  fresh context
- [OpenSpec](https://github.com/Fission-AI/OpenSpec), by Fission AI (MIT), for
  the idea of changes that update one lasting source of truth

Specmaker adapts these concepts; its text and code are original.

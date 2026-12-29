<p align="center"><img src="assets/specmaker.svg" alt="Ayuna specmaker logo" width="128"></p>

# Ayuna specmaker

**Spec-driven development for coding agents: one command and one small skill.** Specmaker
takes an idea through six phases:

- a design settled in conversation: why, impact, unknowns and approach
- a reviewed and approved record with the exact changes to the master design and
  testable requirements
- an agile backlog
- verified sprints
- one master design that grows with your system, and a decision record per change

It is built first for [OpenCode](https://opencode.ai) and sets up Claude Code, Codex and
Antigravity too. There is nothing to learn by heart: you talk to your agent, and
`specmaker next` tells it the step to take and prints the guide for it.

```mermaid
flowchart LR
  I[ideate<br/>why · impact · approach] --> P[propose<br/>decisions · build plan · changes to the design] --> A[accredit<br/>fresh-eyes review] --> S[scrum<br/>stories · tasks · sprint plan<br/>+ you approve] --> SP[sprint ×N<br/>build · verify<br/>+ you sign] --> R[retro<br/>learn · update the master · archive]
```

| Phase | You get |
|---|---|
| ideate | Sections 1 to 5 of the change's decision record: why, impact, challenge, unknowns and risks, approach. Shaped by a challenging, one-question-at-a-time conversation, and argued against by a fresh reviewer. For an idea with several features: the roadmap |
| propose | An unknowns register, settled by reading, asking or time-boxed probes before the design is approved; sections 6 to 8 of the record: decisions, build plan, and the exact new text for the master design, with requirement and scenario IDs |
| accredit | Reports from context-free reviewers, who mark every change to the design as same, stronger or weaker; triage to convergence |
| scrum | `backlog.md`: stories (covering scenario IDs) → tasks (with exact files), sizes, a sprint plan within the agreed limits, CSV export. You approve the design and the plan in one decision, and the design is then **locked** (hashed) |
| sprint | Test-first code inside the agreed file boundary; script-run quality gates; proof from the test results that each scenario passes; a fresh verifier; a named person's signature |
| retro | Metrics and lessons fed back into `project.md`; the master design updated with the approved text; the change archived. Also runs drift checks |

The skill holds the safety rules and decides how much process a
change deserves: **skip, lite or full** (see
[a lite change](docs/walkthrough-lite.md)). Everything else comes from the command when its
turn comes, so the text always matches the program. That includes a
[naming convention](src/ayuna_specmaker/guides/topics/naming.md) for many languages, which every phase and
reviewer applies.

## Why specmaker

```mermaid
flowchart TB
  subgraph without [An agent on its own]
    direction LR
    A1[Idea] --> A2[Code] --> A3[Is this what<br/>I asked for?] --> A2
  end
  subgraph with [With specmaker]
    direction LR
    B1[Settled<br/>design] --> B3{{You sign}} --> B4[Code, tests,<br/>verifier] --> B5{{You sign}} --> B6[(Design that<br/>stays true)]
  end
  without ~~~ with
```

- **Fresh-context review.** The agent that wrote the design never reviews it.
  Reviewers start with an empty context and see only the files, so they find
  the gaps the author cannot see. Every finding cites evidence, and a decision
  ledger stops settled points from coming back.
- **One master design, one record per change.** `docs/design/` says how the
  system is now; each change's record says why it became so. A change proposes
  the exact new text, you approve it, and `archive` copies it in and checks the
  result. Requirements keep stable IDs. The folder is ordinary documentation
  and stays complete without specmaker.
- **Impact first, and everything earns its place.** Before anything is designed, you
  confirm what the change touches and what must keep working. Then a fresh reviewer
  argues against every goal: is it needed, and is there something simpler?
- **Unknowns settled early.** Designs list what they do not know. What an agent can
  answer is probed before the design is approved. What needs real work gets a spike, a
  small change whose only product is an answer, and the design waits for it.
- **A locked design and signed human decisions.** An approved design is
  hashed. By default a person signs each decision with their SSH key: the design with
  its plan, and each sprint; on the lite track, once at the end. `audit` in
  CI rejects any decision an agent recorded on its own, and code that differs from what was signed.
- **Nothing gets weaker unnoticed.** Every edit of a design is reviewed again, and the
  script lists what changed. A requirement that a reviewer finds weaker is restored, or
  you accept it by name.
- **Built as approved.** Tasks may name only the files the design lists, the
  verifier compares design and code in both directions, and a departure from
  the design stops the sprint until it is fixed or a person accepts it by name. One
  approach is chosen, once, and new dependencies pass a security check first.
- **Evidence, not ticked boxes.** The script runs the quality gates and
  binds them to the exact code, keeps each sprint inside its file boundary, and reads in the
  test results that every scenario passed. A fresh verifier checks the design against
  the code.
- **An agile planning layer.** A signed roadmap of milestones (epics) and features (changes),
  built in the order of their needs;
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
  tools that changes keep in step with the code.

[docs/design.md](docs/design.md) explains the principles and the reason behind
each decision.

## Install

You need Linux, macOS or WSL2, with [uv](https://docs.astral.sh/uv/), Git and OpenSSH
8.1+ (used to sign human approvals). uv also fetches Python 3.12 if you don't have it.

**The command, once per computer:**

```bash
uv tool install ayuna-specmaker
```

The package is `ayuna-specmaker`: `specmaker` on PyPI, and so `uvx specmaker`, is someone else's project.

**Your project**, with the tools your team uses:

```bash
specmaker init --tools claude,opencode,codex,antigravity
```

A person runs this, not the agent. It creates the workspace and writes one skill, a block in `AGENTS.md`
and the rules that say which commands the agent may run. It shows every change to a settings file and asks
first. `specmaker doctor` checks the result. Details for each tool: [setup](docs/reference/setup.md).

## Update

```bash
uv tool upgrade ayuna-specmaker    # the command
specmaker update                   # the skill, the block and the rules in your project
```

An update doesn't touch your design, changes or approvals. **Coming from 0.5.0 or older,
first finish your open changes with that version:** this one can't read them.
[From 0.5 to 1.0](docs/from-0.5.md) has the steps.

**Tested tools:** specmaker 1.0 is tested with Claude Code and OpenCode. Codex and Antigravity are set up
as their documentation describes, but not tested yet.

## Uninstall

```bash
specmaker uninstall                    # in the project, first
uv tool uninstall ayuna-specmaker      # the command
```

`docs/design/` and `specmaker/` stay: they are your project's record. What else stays is in
[setup](docs/reference/setup.md#uninstall).

## Quick start

After `specmaker init`, in OpenCode (`/specmaker` in Claude Code and Antigravity, `$specmaker` in Codex):

```text
@specmaker set this project up
```

The agent fills in `specmaker/project.md` with you. Most
importantly, it fills in **Quality Gates**: the commands that must pass before
any sprint is signed, one of them with test results. Then:

```text
@specmaker Session tokens never expire. I want them to time out after inactivity.
```

From there the agent guides you phase by phase. It asks one question at a
time and writes every artifact to a file. At the points where a human must
decide, the agent asks you to run one command in your own terminal,
`specmaker sign <change>`: for the design with its plan before any code is written (on lite, a yes in chat does that), for
each sprint, for a change request, and for taking back code. It shows what you are
deciding, and **signs** your answer with your SSH key; a
hardware key needs a touch. Later steps, and CI, verify those signatures, so
an agent cannot approve its own work (see
[decisions and signatures](docs/reference/signing.md)). Register
your key once first: `approvers add` ([the project file](docs/reference/project.md)).
To pick up later, in any new session:

```text
@specmaker where are we?
```

## Documentation

| Read | For |
|---|---|
| [The guide](docs/guide.md) | Everything for daily work, in 15 minutes |
| [Walkthrough: lite](docs/walkthrough-lite.md) | A small change from request to archive, with real output |
| [Walkthrough: full](docs/walkthrough-full.md) | A feature with open questions: a probe, a spike, an unknown that nobody listed |
| [Use cases](docs/use-cases/index.md) | Existing code, urgent fixes, big ideas, change requests, teams, audits, and two longer stories |
| [Reference](docs/reference/index.md) | One page for each topic, every command and option, and troubleshooting |
| [Design](docs/design.md) | The full design of 1.0: decisions, rules and trials, the principles, and the problem behind each decision |
| [From 0.5 to 1.0](docs/from-0.5.md) | For projects on an older version |
| [examples/acme-notes](examples/acme-notes) | The example project, with every file of a full change |

The same pages as a website: `uvx zensical@0.1.8 serve` in this folder.

## Limits

What `audit` can't prove:

| Limit | What to do |
|---|---|
| A push straight to main bypasses CI | Protect the branch ([CI and audit](docs/reference/ci-and-audit.md)) |
| Results of reviews, tests and gates are self-reported | Run your tests and gates in CI too |
| A squash keeps only the final content of several statements, and a statement that was never merged can be deleted | Merge each signed sprint on its own |

## Repository layout

```text
src/ayuna_specmaker/    the command: checks, lock, gates, test evidence, master design, signed decisions
  skill/SKILL.md        the one skill that `init` writes into a project
  guides/               phases, topics and reviewers: what `next`, `guide` and the instruction files print
  templates/            the record, the backlog, the sprint file, the retro and the CI workflow
examples/acme-notes/    worked example project
docs/                   guide, walkthroughs, use cases, reference, design
zensical.toml           the same documents as a website
tests/                  tests by feature (test_*.py, shared support.py), including checks that the example stays valid
assets/                 logo
pyproject.toml, uv.lock the Python package and its exact library versions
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

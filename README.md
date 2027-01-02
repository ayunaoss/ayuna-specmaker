<p align="center"><img src="https://raw.githubusercontent.com/ayunaoss/ayuna-specmaker/main/assets/specmaker.svg" alt="Ayuna specmaker logo" width="128"></p>

# Ayuna specmaker

**Your agent writes the code. You decide what gets built, and can prove it.**

Coding agents are fast, but they guess, forget and say "done" too early. Specmaker is one command and one small skill
that stop this. Before any code is written, you and your agent settle what to build. Afterwards, tests and an
independent check show that it was built. This way of working is called *spec-driven development*.

**Supported harnesses:** Claude Code, OpenCode, Codex and Antigravity. The command, the
skill and the workflow are the same in each.

```mermaid
flowchart LR
  A([You say what<br/>you want]) --> B[The agent asks,<br/>and writes it down] --> C[Independent<br/>reviewers check it] --> D{{You approve}} --> E[The agent builds<br/>and tests it] --> F{{You sign}} --> G[(The description of<br/>your system is updated)]
```

There is nothing to learn by heart: you talk to your agent, and `specmaker next` tells it the step to take. A typo gets
no process, a small change a little, and a large one all of it.

**New here?** [Your first change](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/first-change.md) starts from zero and explains every step.
[Words](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/words.md) explains the terms in plain language.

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
first. At the end it offers to set up **your signing key**: it asks for your name, e-mail address and a passphrase,
or uses your hardware key. Teammates run `specmaker approvers add` for theirs. `specmaker doctor` checks the result. Details for each tool: [setup](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/reference/setup.md).

## Quick start

1. **Set up your project.** After `specmaker init`, tell your agent the following. In OpenCode the first word is
    `@specmaker`, in Codex `$specmaker`:

    ```text
    /specmaker set this project up
    ```

    It asks a few questions. The most important one is about your **quality gates**: the commands, such as your tests, that must
    pass before you sign anything.

2. **Say what you want**, in your own words:

    ```text
    /specmaker Session tokens never expire. I want them to time out after inactivity.
    ```

    The agent asks one question at a time and writes every result to a file.

3. **Decide.** When it is your turn, the agent asks you to run one command in your own terminal:

    ```bash
    specmaker sign <change>
    ```

    It shows what you are deciding, and signs your answer with your key. So an agent can't approve its own work, and your CI can
    check that. You decide on the design with its plan, on each finished sprint, on change requests, and on taking code back.
    For a small change, a yes in chat starts the work, and you sign once at the end
    ([decisions and signatures](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/reference/signing.md)).

4. **Come back any time.** A new session goes on where the last one stopped:

    ```text
    /specmaker where are we?
    ```

## Documentation

| Read | For |
|---|---|
| [Your first change](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/first-change.md) | **Start here.** From zero, step by step |
| [Words](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/words.md) | Every term in plain language |
| [The guide](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/guide.md) | Everything for daily work, in 15 minutes |
| [Walkthrough: lite](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/walkthrough-lite.md) | A small change from request to archive, with real output |
| [Walkthrough: full](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/walkthrough-full.md) | A feature with open questions: a probe, a spike, an unknown that nobody listed |
| [Use cases](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/use-cases/index.md) | Existing code, urgent fixes, big ideas, change requests, teams, audits, and three longer stories |
| [Reference](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/reference/index.md) | One page for each topic, every command and option, and troubleshooting |
| [Design](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/design.md) | The full design: decisions, rules and trials, the principles, and the problem behind each decision |
| [From 0.5 to 1.0](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/from-0.5.md) | For projects on 0.5 or older |
| [examples/acme-notes](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes) | The example project, with every file of a full change |

The same pages as a website: `uvx zensical@0.1.8 serve` in this folder.

## How it works

A change goes through up to six phases. The names are only labels: the agent leads you through them.

```mermaid
flowchart LR
  I[ideate<br/>why · impact · approach] --> P[propose<br/>decisions · build plan · changes to the design] --> A[accredit<br/>fresh-eyes review] --> S[scrum<br/>stories · tasks · sprint plan<br/>+ you approve] --> SP[sprint ×N<br/>build · verify<br/>+ you sign] --> R[retro<br/>learn · archive]
```

| Phase | What happens | You get |
|---|---|---|
| **ideate** | The agent asks one question at a time: why, what does it touch, what could go wrong? A fresh reviewer, the *challenger*, argues against every goal | The first half of the change's *record*: why, impact, unknowns, risks and approach. For a large idea, a roadmap |
| **propose** | Open questions are answered by reading, asking or a quick experiment | The second half: decisions, build plan, and the exact new text of the design, with IDs for each requirement |
| **accredit** | Reviewers who don't know your conversation read it, and mark every change as same, stronger or weaker | Their reports, and a decision on each finding |
| **scrum** | The work is cut into small stories, with the exact files of each | A plan. You approve it together with the design, which is then *locked*: a later edit is noticed |
| **sprint** | Tests first, then code, only in the agreed files. Your quality gates run, and a fresh *verifier* compares code and design | Proof that each scenario works, and your signature |
| **retro** | A look back at what helped and what hurt | New rules in `project.md`, and a design that is marked as built |

The skill holds the safety rules and decides how much process a
change deserves: **skip, lite or full** (see
[a lite change](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/walkthrough-lite.md)). Everything else comes from the command when its
turn comes, so the text always matches the program. That includes a
[naming convention](https://github.com/ayunaoss/ayuna-specmaker/blob/main/src/ayuna_specmaker/guides/topics/naming.md) for many languages, which every phase and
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
  the gaps the author cannot see. Every finding cites evidence and names what it
  breaks, and a decision ledger stops settled points from coming back.
- **Reviews end.** The agent corrects what is clear and shows you all of it together. Everything else
  comes to you as one list. After three rounds, or three failed checks of the code, it stops and asks.
- **One master design, one record per change.** `docs/design/` says how the
  system is meant to be, and marks what isn't built yet; each change's record says why it became so. A change proposes
  the exact new text, you sign it, and the signature copies it in and checks the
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
  approach is chosen, once, and new dependencies pass a security check first. Of several libraries that would do, the agent recommends the one with the best
  security record that is well maintained, with a permissive licence first.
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
- **No hidden rework.** When a design changes, you see every finished component that it could make wrong before you
  sign. A component is built only when everything it needs is complete and up to date.
- **Process sized to the change.** Skip, lite or full tracks, and review cost
  presets.
- **Room to grow.** Each library, application, tool and script has its own folder in the
  design, which changes keep in step with the code.
- **A website of your design.** `docs/` shows the overall design, each component in the order it is built, and every
  decision. You read it locally; nothing is published.

[docs/design.md](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/design.md) explains the principles and the reason behind
each decision.

## Update

```bash
uv tool upgrade ayuna-specmaker    # the command
specmaker update                   # the skill, the block and the rules in your project
```

An update doesn't touch your design, changes or approvals. **Coming from 1.0,** `update` moves each page of your design into the folder
of its component, once, word for word, and you sign for it ([how](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/reference/setup.md#from-10-to-11)).
**Coming from 0.5.0 or older,
first finish your open changes with that version:** this one can't read them.
[From 0.5 to 1.0](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/from-0.5.md) has the steps.

**Tested tools:** version 1.1 was tried on a real change with Claude Code and with OpenCode, from the idea to the archive. Codex and Antigravity are set up
as their documentation describes, but not tested yet.

## Uninstall

```bash
specmaker uninstall                    # in the project, first
uv tool uninstall ayuna-specmaker      # the command
```

`docs/`, `zensical.toml` and `specmaker/` stay: they are your project's record. What else stays is in
[setup](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/reference/setup.md#uninstall).

## Limits

What `audit` can't prove:

| Limit | What to do |
|---|---|
| A push straight to main bypasses CI | Protect the branch ([CI and audit](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/reference/ci-and-audit.md)) |
| Results of reviews, tests and gates are self-reported | Run your tests and gates in CI too |
| A script can't tell whether a reviewer's answer is true, only that there is one and that it points to something real | Read what `sign` shows you, and the code of larger stories ([what no script can prove](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/design.md#86-what-no-script-can-prove)) |
| A squash keeps only the final content of several statements, and a statement that was never merged can be deleted | Merge each signed sprint on its own |

## Repository layout

```text
src/ayuna_specmaker/    the command: checks, lock, gates, test evidence, master design, signed decisions
  skill/SKILL.md        the one skill that `init` writes into a project
  guides/               phases, topics and reviewers: what `next`, `guide` and the instruction files print
  templates/            the record, the backlog, the sprint file, the retro and the script for CI
examples/acme-notes/    worked example project
docs/                   guide, walkthroughs, use cases, reference, design
zensical.toml           the same documents as a website
.github/workflows/      the release to TestPyPI and PyPI
tests/                  tests by feature (test_*.py, shared support.py), including checks that the example stays valid
assets/                 logo
pyproject.toml, uv.lock the Python package and its exact library versions
LICENSE                 MIT
```

## What lives in your project

```text
zensical.toml                 settings of the website; yours
docs/index.md                 its start page; yours, except the table of components
docs/design/                  the master design; its pages change only when you sign
  index.md                    overview, structure, key decisions, list of components
  roadmap.md                  milestones and features in their order (optional)
  implementations.md          where the parts are built, if that isn't one folder each (optional)
  <component>/index.md        what one part of the system is: kind, path, needs, contracts
  <component>/<capability>.md requirements, data, interfaces and flows of one thing it does
  decisions/<change-id>.md    one record per change: why, impact, decisions, plan
specmaker/
  project.md                  charter: stack, conventions, quality gates, review policy, approvers
  changes/<change-id>/        one folder per change in flight
  archive/YYYY-MM-DD-<id>/    finished changes
```

Commit all of it with your code. If the code lies in other repositories than the design, each of those has a locked copy of its part in
`specmaker/design/`, and the design has their signed reports in `specmaker/completions/`
([several repositories](https://github.com/ayunaoss/ayuna-specmaker/blob/main/docs/reference/repositories.md)).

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

### Release

1. Set the new version in `pyproject.toml`, in the script for CI (`templates/ci.sh`), and in the pipelines of
    `docs/reference/ci-and-audit.md`. Run `uv lock` and
    `uv run python tests/make_example.py`, which writes the example project again. Bring it all to `main`.
2. Tag that commit, such as `git tag -a v1.0.2 -m "..."`, and push the tag.
3. The workflow [`release.yml`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/.github/workflows/release.yml) tests the tag, builds the package, and publishes it to
    [TestPyPI](https://test.pypi.org/project/ayuna-specmaker/).
4. Look at the page there. Then approve the job `pypi` on GitHub, and the same files go to
    [PyPI](https://pypi.org/project/ayuna-specmaker/). A version can be published only once.

For a tag that exists already, start the workflow by hand: Actions, *release*, *Run workflow*, and enter the tag. It stops after TestPyPI,
unless you tick the box for PyPI.

**Once, before the first release:** in GitHub under Settings, Environments, create these two. Each token is a secret *of its
environment*, so only its own job can read it:

| Environment | Secret | Token from | Also |
|---|---|---|---|
| `testpypi` | `TESTPYPI_PUBLISH_TOKEN` | [test.pypi.org](https://test.pypi.org/manage/account/token/), an account of its own | |
| `pypi` | `PYPI_PUBLISH_TOKEN` | [pypi.org](https://pypi.org/manage/account/token/) | A required reviewer; without one it publishes without asking |

The first upload needs a token for the whole account, because the project doesn't exist yet. Afterwards, replace each with one that
is limited to the project `ayuna-specmaker`.

## Licence

MIT. See [LICENSE](https://github.com/ayunaoss/ayuna-specmaker/blob/main/LICENSE).

## Acknowledgements

Thank you to two projects whose ideas shaped specmaker:

- the [Elephant-Goldfish Model](https://github.com/google/elephant-goldfish-model)
  ([egm.dev](https://egm.dev)), by Google (Apache-2.0), for reviewing with a
  fresh context
- [OpenSpec](https://github.com/Fission-AI/OpenSpec), by Fission AI (MIT), for
  the idea of changes that update one lasting source of truth

Specmaker adapts these concepts; its text and code are original.

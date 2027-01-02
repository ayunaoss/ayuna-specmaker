# The guide

Everything you need for daily work, in about 15 minutes. **Never used specmaker?** Do
[your first change](first-change.md) first; it explains each step. A word is unclear? See [Words](words.md). Each part here
links to the [reference](reference/index.md) for the details.

## The idea in one picture

```mermaid
flowchart TB
  subgraph think [Think]
    direction LR
    A([Your idea]) --> B[Settled design] --> C[Fresh reviewers] --> D[Plan]
  end
  subgraph make [Build, sprint by sprint]
    direction LR
    E[Tests and code] --> F[Fresh verifier] --> G{{You sign}}
    G -. next sprint .-> E
  end
  think == "you sign" ==> make
  make --> H[(Master design,<br/>updated)]
```

- **Talk first.** The agent asks one question at a time until the design is settled.
- **Fresh eyes.** Reviewers, which are other agents that never saw your conversation, look for what is missing.
- **You decide.** Your signature opens the build and closes each sprint; for a small change, one at the end is
  enough. An agent can't produce it.
- **One master design.** `docs/design/` always says how you agreed the system works, marks what isn't built yet, and each change
  leaves a record of why.

## Set up

You need Linux, macOS or WSL2, [uv](https://docs.astral.sh/uv/), Git and OpenSSH 8.1 or later.

```mermaid
flowchart LR
  A["uv tool install<br/>ayuna-specmaker"] --> B["specmaker init<br/>--tools ..."] --> C["specmaker<br/>approvers add"] --> D["Agent fills in<br/>project.md with you"] --> E["specmaker<br/>doctor"]
```

```bash
uv tool install ayuna-specmaker
specmaker init --tools claude,opencode,codex,antigravity
specmaker approvers add        # only if you answered no when init offered it
specmaker doctor
```

| Step | What it does |
|---|---|
| `init` | Creates the workspace and writes the skill, a block in `AGENTS.md`, and rules that say what the agent may run. It shows changes to settings and asks |
| `approvers add` | Sets up your signing key, so that your decisions can be verified. It asks for your name and e-mail address, then uses a good key you have or makes one, with a passphrase or on a hardware key, which is best. `init` offers the same at its end |
| `doctor` | Says what is still missing |

The package is `ayuna-specmaker`. **`uvx specmaker` would run someone else's project.** Then let the agent
finish the setup: `/specmaker set this project up` (`@specmaker` in OpenCode, `$specmaker` in Codex). The most important part is the
**quality gates**, the commands that must pass before you sign anything. One of them writes its
test results to a file:

```markdown
## Quality Gates

- test: `pytest -q --junitxml=build/tests.xml` -> `build/tests.xml`
- lint: `ruff check .`
- security: `trivy fs --exit-code 1 .` ignores `.trivyignore`
```

Details: [setup](reference/setup.md), [the project file](reference/project.md).

## Talk to your agent

Write in your own words, and start with the skill's name:

| Tool | You type |
|---|---|
| Claude Code, Antigravity | `/specmaker ...` |
| OpenCode | `@specmaker ...` |
| Codex | `$specmaker ...` |

```text
/specmaker I want to add idle session timeouts. Tokens never expire today.
/specmaker where are we?
/specmaker start sprint 2 of idle-session-timeout
/specmaker support wants the timeout per team
```

You don't need to know any command for this. The agent runs `specmaker next` first, in every session. It prints the state of the change, what blocks it,
the next step and the guide for it. So you can close the terminal at any time: the next session goes
on where this one stopped. You can run it too, and `specmaker status` shows the same state for people.

## How much process?

A typo needs no design, and a new payment system does. So there are three **tracks**: skip, lite and full. The agent
recommends one, and you can overrule it, except that lite is refused for what is too large or too risky for it, such as a
change of the login.

```mermaid
flowchart TD
  R([A request]) --> Q1{Does it change behaviour<br/>that the design describes?}
  Q1 -- no --> Q2{Typo, small fix,<br/>dependency bump?}
  Q2 -- yes --> SKIP[<b>Skip</b><br/>just do it]
  Q2 -- no --> Q3
  Q1 -- yes --> Q3{One capability, one short sprint,<br/>and a clear design?}
  Q3 -- no --> FULL[<b>Full</b><br/>a signature for the design,<br/>and one for each sprint]
  Q3 -- yes --> Q4{Login, secrets, personal data, payments,<br/>a contract, or costly to reverse?}
  Q4 -- yes --> FULL
  Q4 -- no --> LITE[<b>Lite</b><br/>one signature at the end]
```

Lite saves conversation and a signature, never evidence: tests, gates and a fresh verifier stay.
See [tracks](reference/tracks.md).

Some work isn't a code change. The **kind** says so:

| Kind | For | Result |
|---|---|---|
| `code` | A change of behaviour | Code and an updated master design |
| `docs` | Describing code that exists | Pages of the master design |
| `design` | Settling the whole design before anyone builds | A signed design, marked as not built yet |
| `build` | Building what a `design` change settled | Code |
| `roadmap` | An idea with several features | A signed order of features |
| `spike` | A question that needs real work | An answer, and no product code |

You don't have to name the kind: say what you want, and the agent picks one. More about the two that belong together:
[design first, build later](reference/system-map.md#design-first-build-later).

## From idea to archive

A change goes through up to six phases. The names are only labels; the agent leads you through them, and the last
column is all that you do.

```mermaid
flowchart TB
  subgraph d [Design]
    direction LR
    I[ideate] --> P[propose] --> A[accredit] --> S[scrum]
  end
  subgraph b [Build]
    direction LR
    SP[sprint 1] == "you sign" ==> S2[sprint 2] == "you sign" ==> R[retro]
  end
  d == "you sign the design and the plan" ==> b
```

| Phase | What happens | Your part |
|---|---|---|
| **ideate** (full only) | Why, impact, challenge, unknowns and approach. A fresh *challenger* argues against every goal | Answer questions, confirm the impact |
| **propose** | Decisions, build plan and the exact new text of the master design. Unknowns are read up, probed or turned into a spike | Agree section by section |
| **accredit** | Reviewers with an empty context read the design, and mark each change as same, stronger or weaker | Decide on what they found |
| **scrum** | Stories, tasks with exact files, and a sprint plan | **Sign** the design and the plan together |
| **sprint** | Tests first, then code, inside the agreed files. Gates and a fresh verifier | Read the code of larger stories. **Sign** |
| **retro** | Lessons go into `project.md`, and the design is marked as built | Agree to the lessons |

**Reviews end by themselves.** The agent corrects what is clearly wrong, and you see those corrections together before you
sign. What would change a goal, a requirement or a decision comes to you as one list, with a recommendation for each. After three
rounds the agent stops and asks how to go on: [findings and rounds](reference/reviews.md#handle-findings).

Details: [the six phases](reference/phases.md).

## Decide

When a decision is due, the agent asks and you answer **in your own terminal**, a normal window outside the agent. That
way it can't answer for you:

```mermaid
sequenceDiagram
  participant A as Agent
  participant C as specmaker
  participant Y as You
  A->>C: ask add-sso design
  C->>C: repeats every check
  C-->>A: refuses while anything is open
  A->>Y: "Please run: specmaker sign add-sso"
  Y->>C: sign add-sso
  C->>Y: shows what you are deciding
  Y->>C: approve or reject, with your key
  C->>C: writes a signed statement
```

```bash
specmaker sign add-sso
```

- **It shows everything that matters:** what changes in the design, open findings, gaps in the tests, files
  outside the plan. What you accept anyway is named, with your reason.
- **Reject** when something is wrong. That is normal, and nothing is lost. You say whether it is the design, the plan or the code.
- **The design is in `docs/design/` at once,** marked as not built yet, so everybody can read what is coming.
- **From then on it is locked.** A later edit of the design or of signed code is reported.

What a signature covers, and why it can't be faked: [decisions and signatures](reference/signing.md).

## When something changes on the way

```mermaid
flowchart TD
  N([Someone wants something else]) --> P["cr add: recorded and parked"]
  P --> B{Would going on build<br/>something wrong?}
  B -- "no" --> W[Waits for the end of the sprint] --> D
  B -- "yes: a blocker" --> D{{You decide}}
  D --> rej[reject or defer]
  D --> back[into the backlog]
  D --> am["amend: the design is<br/>reopened, reviewed, signed"]
```

| It happens | Do this |
|---|---|
| A new wish during a sprint | Tell the agent. It is recorded, and the sprint goes on |
| The design turns out wrong | Reject the sprint and say so. The design is reopened once |
| Code must go back | The agent asks for a `rewind`. You sign, and a backup branch keeps everything |
| The idea is dropped | The agent asks for a `drop`. The record stays, with the reason |

**When other parts are affected:** if a new design could make finished components wrong, you see a table of them before you sign, each
with *rework* or *not affected* and the reason. Until that rework is done, nothing that needs such a component can be built.
Details: [rework](reference/system-map.md#rework-when-a-design-changes-and-the-code-is-there-already).

Details: [deviations and change requests](reference/requests.md).

## Work as a team

- **One branch for each change,** and a pull request as usual.
- **CI runs `specmaker audit`** on each pull request. It fails when a decision isn't signed, or when
  code differs from what was signed. [One line in your pipeline](reference/ci-and-audit.md#run-the-check-on-any-git-host) runs it on any Git host.
- **Protect the branch.** Without that, a push to main bypasses every check.

```mermaid
flowchart LR
  B[Branch:<br/>design, sprints, signatures] --> PR[Pull request] --> CI{"audit --base<br/>and your tests"}
  CI -- pass --> M[(main)]
  CI -- fail --> B
```

Details: [CI and audit](reference/ci-and-audit.md).

## Every command

For looking up. In daily work you type `sign`, and sometimes `status`.

**You** run these:

| Command | For |
|---|---|
| `sign <id>` | Approve or reject what was asked |
| `status [<id>]` | Where things stand |
| `audit` | Check every decision and today's code |
| `init`, `update`, `uninstall` | Set a project up, bring it to the installed version, take it out |
| `approvers` | Add, end, list and check the keys that may sign |
| `doctor` | Check the installation and the workspace |

**The agent** runs these for you:

| Command | For |
|---|---|
| `next [<id>]` | The next step, with its guide. `--done` reports finished tasks |
| `guide [<topic>]` | One guide, or the list |
| `new`, `set`, `phase` | Start a change, change a setting of it, go to the next phase, or back when you send a design back |
| `check` | Check the record, the design, the backlog or a sprint, and prepare a review |
| `ask` | Leave a decision for you |
| `impact` | What a change touches. `--confirm` records your answer |
| `cr`, `amend` | Record change requests, and reopen the design for those you accepted |
| `sprint-start`, `attempt`, `gates` | Begin a sprint, count failed attempts, collect the evidence |
| `ledger` | Record decisions, answers and outcomes of findings |
| `trace` | Which test proves which scenario |
| `design`, `roadmap` | Look into the master design and the order of the features |
| `export` | The backlog for Jira, GitHub or Azure DevOps |
| `archive` | Mark the design as built and close the change |
| `complete` | Record what another repository has built ([several repositories](reference/repositories.md)) |

Each option, with examples: [commands](reference/commands.md). `specmaker <command> -h` works too.

## Settings

Seven settings in `specmaker/project.md`, and good defaults for all of them:

| Setting | Default | Change it when |
|---|---|---|
| `Default preset` | `standard`: 5 reviewers | Your changes are riskier (`deep`: 7) or smaller (`quick`: 2) |
| `Reviewer model`, `Reviewer agent` | Not set | You want reviews by another model |
| `Mode` | `guided` | `autopilot` goes from phase to phase and from sprint to sprint by itself, starts reviews without asking, and stops only for your decisions |
| `Human gates` | `signed` | `unsigned` is for trials: nothing then proves who decided |
| `Sprint capacity` | 8 points | You can review more, or less, in a sprint |
| `Main branch` | Found by itself | A command or CI says that it can't find it |

## Your files

```text
docs/index.md             the start page of your design website; its text is yours
docs/design/              the master design: as signed, with a mark on what isn't built yet
  index.md                the overall design
  <component>/            a folder for each part of your system: what it is and what it does
  roadmap.md              features and their order (optional)
  implementations.md      where the parts are built, if that isn't one folder for each (optional)
  decisions/<id>.md       one record for each change: why
specmaker/
  project.md              your stack, rules, gates and settings
  changes/<id>/           changes in flight: plan, reviews, evidence, signatures
  archive/                finished changes
```

Commit all of them. `docs/design/` stays complete without specmaker. To read it as a website, run
`uvx zensical@0.1.8 serve` in your project ([the website](reference/setup.md#the-website)).

A *component* is one part of your system: an application, a library, a tool or a script. If your project is one program, it
has one component ([components](reference/system-map.md)). Each normally has one folder of code. If yours don't, for example
because the same library exists in Python and in JavaScript, see [several places](reference/system-map.md#when-a-component-isnt-simply-one-folder).
If your parts lie in several repositories, see [one design, several repositories](reference/repositories.md).

## Update and remove

```bash
uv tool upgrade ayuna-specmaker && specmaker update        # then start a new agent session
specmaker uninstall && uv tool uninstall ayuna-specmaker   # the design and the records stay
```

Details: [setup](reference/setup.md#update).

## If you get stuck

- `specmaker status <id>` names the next step, and each error says how to go on.
- `specmaker doctor` checks the installation.
- [Troubleshooting](reference/troubleshooting.md) explains the messages one by one.

Next, watch it work: [a lite change](walkthrough-lite.md), then [a full one](walkthrough-full.md).

# Use cases

Find the one that looks like yours. Each shows what you say to your agent, what happens and what you decide. You can
copy the sentence and put your own case into it. In OpenCode, start it with `@specmaker`, in Codex with `$specmaker`. Unclear words are
in [Words](../words.md).
The three longer stories follow a project from start to end.

```mermaid
flowchart LR
  Q([What do<br/>you have?]) --> A[A project without<br/>a design] --> A1[Existing code]
  Q --> B[A bug that<br/>customers feel] --> B1[Urgent fix]
  Q --> C[A big idea] --> C1[Several features]
  Q --> H[A design to settle<br/>before building] --> H1[Design, then build]
  Q --> D[A question<br/>nobody can answer] --> D1[Spike]
  Q --> E[A new wish in the<br/>middle of work] --> E1[Change request]
  Q --> F[Several people<br/>and agents] --> F1[Team]
  Q --> R[Several<br/>repositories] --> R1[One design,<br/>many builders]
  Q --> G[An auditor<br/>at the door] --> G1[Audit]
```

"Track or kind" says how much process it gets, and "You sign" how many signatures you give:

| Case | Track or kind | You sign |
|---|---|---|
| [Start with existing code](#start-with-existing-code) | `docs` | 1 |
| [Fix something urgent](#fix-something-urgent) | skip or lite | 0 or 1 |
| [Split a big idea](#split-a-big-idea) | `roadmap`, then one change per feature | 1, then each feature's own |
| [Design everything before building](#design-everything-before-building) | `design`, then `build` | 1 for each design, then for the code as usual |
| [Answer an open question first](#answer-an-open-question-first) | `spike` | 1 |
| [Someone changes their mind](#someone-changes-their-mind) | change request | 1 for the request, 1 for the new design, and each sprint that runs again |
| [Work with several people](#work-with-several-people) | any | each approver their own |
| [Show an auditor what was decided](#show-an-auditor-what-was-decided) | none | 0 |
| [Session timeout](session-timeout.md): a security finding, told with all its files | full | 3 |
| [A growing system](growing-system.md): one service becomes five parts | roadmap, lite and full | 1 for each, 2 for the full one |
| [Several repositories](several-repositories.md): one design, built in two other repositories | `design`, then `build` | 1 for each design, then for the code as usual |

## Start with existing code

**You have** a working project and no written design.

```text
/specmaker we want to start using specmaker. First capture how sessions work today.
```

```mermaid
flowchart TD
  I["You: specmaker init"] --> N["Agent: a docs change<br/>for one area"] --> R[Reads the code,<br/>writes what it does today] --> V[2 reviewers compare<br/>text and code] --> S{{"You sign:<br/>yes, it works like this"}} --> P[(First page of the<br/>master design)]
```

You don't have to describe everything first. Start with the area you are about to change, not with everything. The rest stays under
"Not covered yet" until it is its turn. More: [existing code](../reference/existing-code.md).

## Fix something urgent

**You have** a bug in production.

```text
/specmaker customers are signed out after 3 minutes instead of 30
```

```mermaid
flowchart TD
  B([Bug]) --> Q{What does the<br/>design say?}
  Q -- "30 minutes: the code is wrong" --> F[Skip: fix it, with a test]
  Q -- "3 minutes: the design is wrong" --> L[Lite: change the design<br/>and the code together]
  F --> A["audit lists the fix;<br/>it doesn't fail"]
  L --> S{{You sign once}}
```

The agent reads the requirement first (`specmaker design SESS-02`). A fix that brings the code
back to its design needs no process, so nothing slows you down. If other work waits for its next sprint at that moment, you are asked
once whether this fix may stay.

## Split a big idea

**You have** an idea that takes several changes.

```text
/specmaker we want to import files from customers: large ones too, with a report
```

```mermaid
flowchart TD
  I([Idea]) --> R["roadmap change:<br/>features, needs, sprints"] --> C[Challenger:<br/>is each one needed?] --> S{{You sign}}
  S --> F1[spike:<br/>parser limits] --> F2[file-import] --> F3[import-report]
```

You settle what all features share once. The command works out the order, and a feature can't be approved
before what it needs is on main. More: [the roadmap](../reference/roadmap.md).

## Design everything before building

**You have** several parts that must fit together, and you want to see the whole design before anyone writes code.

```text
/specmaker design the import library and the report first. We build them later.
```

```mermaid
flowchart TD
  D["design changes:<br/>one or more"] --> S{{"You sign each one"}} --> M[("docs/design/ shows it all,<br/>marked as not built yet")]
  M --> B["build changes, in the order<br/>of what needs what"] --> V{{"You sign the code"}} --> C[Marked as built]
```

The building decides nothing. If something turns out to be missing, the design is changed and signed first, and then the building goes on.
More: [design first, build later](../reference/system-map.md#design-first-build-later).

## Answer an open question first

**You have** a design that hangs on something nobody knows.

```text
/specmaker does the parser really stream files over 1 GB? Find out before we design the import.
```

```mermaid
flowchart TD
  Q([Question]) --> K{Who can answer it?}
  K -- "someone knows" --> A1[read or ask]
  K -- "an hour of trying" --> A2[probe, inside<br/>the design]
  K -- "real work" --> A3[spike: a small change<br/>with a time limit]
  A3 --> W[Says beforehand what<br/>each result would mean] --> S{{You sign the answer}}
```

A *spike* is a small investigation. It changes no product code. The walkthrough [full](../walkthrough-full.md) shows a probe and a
spike with their real output.

## Someone changes their mind

**You have** a sprint in progress, and support wants something else.

```text
/specmaker support says night shifts get signed out. The 12 hours should be per team.
```

```mermaid
sequenceDiagram
  participant S as Support
  participant A as Agent
  participant Y as You
  S->>A: "per team, please"
  A->>A: records CR-001, parked
  Note over A: the sprint goes on
  A->>Y: sprint done: sign it
  A->>Y: CR-001: reject, defer, backlog or amend?
  Y->>A: amend (you sign)
  A->>A: updates the design, has it reviewed
  A->>Y: the new design: sign it
  Note over A: only affected sprints run again
```

A request that shows that you are building something wrong is a **blocker** and doesn't wait.
More: [change requests](../reference/requests.md#change-requests-when-someone-asks-for-something-different).

## Work with several people

**You have** a team, several agents and one main branch.

```mermaid
flowchart LR
  A1[Alex and an agent<br/>branch: sso] --> PR1[Pull request]
  A2[Priya and an agent<br/>branch: export] --> PR2[Pull request]
  PR1 & PR2 --> CI{audit in CI<br/>with a protected<br/>list of approvers} --> M[(main)]
```

- One branch and one pull request for each change.
- The list of approvers lives in the CI settings, where no pull request can change it.
- If two changes touch the same requirement, `check` warns, and the second is reviewed against the first
  one's result.

More: [CI and audit](../reference/ci-and-audit.md).

## Show an auditor what was decided

**You have** someone who asks who approved what, and whether the code still matches.

```bash
git clone <your repository> && cd <your repository>
specmaker audit --allowed-signers approvers.txt --out audit.md
```

```mermaid
flowchart LR
  C[A clone with<br/>all history] --> A["specmaker audit"]
  K[List of approvers,<br/>from you, not from the repository] --> A
  A --> R["Report: who approved what,<br/>when and with which key"]
  A --> D["Code that changed<br/>since it was signed"]
```

The report also says what it can't prove. More: [audit a project](../reference/ci-and-audit.md#audit-a-project).

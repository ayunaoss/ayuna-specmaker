# Tracks

How much process a request gets. The agent recommends a track, and you can overrule it. Only the [limits of lite](#lite) hold
in any case: `check` refuses a change that exceeds them, also when you asked for lite.

```mermaid
flowchart TD
  R([Request]) --> B{Changes behaviour that<br/>the design describes?}
  B -- "no, and it is small" --> S[Skip]
  B -- yes --> L{Within the limits of lite?}
  L -- yes --> LI[Lite]
  L -- no --> F[Full]
  LI -. "grows: set track full" .-> F
```

## What each track runs

| | Skip | Lite | Full |
|---|---|---|---|
| Change folder | none | yes | yes |
| First phase | - | propose | ideate |
| Decision record | - | the same eight sections, short: problem, goals, non-goals, approach in a sentence or two, tests, file boundary | eight sections with all their fields; 1 to 5 are settled first |
| Unknowns register (resolve, probe, spike, assume) | - | `none` with the reason, or the table; no spikes | the table, or why there are none; probes answered before the approval |
| Changes to the master, requirements with IDs | - (it may not change described behaviour) | yes; structure and interfaces are answered, other topics when they change | yes; all six topics are answered |
| Decisions | - | what, why and who decided; `none` with the reason | also consequences and what they supersede |
| Fresh reviewers of the design | - | consistency and readiness | the project's preset: 2, 5 or 7 |
| `security` reviewer | - | for a new dependency or service | also when login, secrets, personal data or payments are touched |
| Backlog | - | a flat list of stories | stories, grouped only when there are many |
| Appetite (the most sprints it is worth) | - | 1 | 3 by default |
| Go-ahead for the design and the plan | - | the user says yes in chat, and the script records the words | a signature |
| Every task names its files | - | yes | yes |
| Gates, test evidence, trace and a fresh verifier for each sprint | - | yes | yes |
| Signatures | none | **1**, after the sprint; it covers the design too | **1**, and one for each sprint |
| Retro | - | short form | full form |
| The signature writes the design into `docs/design/` | - | yes, at the end | yes, before building |

## Lite

```text
/specmaker Add a "copy link" button to notes. Small change, one component.
```

The agent recommends **lite** and runs `specmaker new copy-note-link --track lite`.
Differences from the full track:

| Full | Lite |
|---|---|
| ideate settles sections 1 to 5 first | skipped; a few questions fill them in propose |
| the record: all fields, and all six topics in section 8 | the same eight sections with fewer fields; structure and interfaces are answered, the other topics when they change |
| 2, 5 or 7 reviewers by preset; `security` also for login, secrets, personal data or payments | consistency and readiness; `security` for a new dependency or service |
| appetite: 3 sprints by default | 1 sprint of at most 5 points |
| you sign the design with its plan, then each sprint | you say yes in chat, and sign **once**, after the sprint |
| retro: metrics table, what helped and hurt, lessons | a short form: what shipped, drift, one lesson (or `none: <why>`) |

Before the build, the agent shows you the design, the review and the plan, and asks. Your
answer goes on record in your words:

```bash
specmaker phase copy-note-link sprint --agreed "Yes, build it"
```

That command repeats every check and locks the design. It refuses, and names
`specmaker set copy-note-link track full`, when the change needs more than one sprint of 5
points, has an unknown that needs a spike, has a decision that is costly to reverse, changes a contract,
removes a requirement, or touches login, secrets, personal data or payments. What the design alone shows is
refused earlier, by `check copy-note-link design`, before anyone reviews it.

Everything else is unchanged: requirements with IDs, every task naming its files,
gates, test evidence, a fresh verifier and a person who signs. A lite change that
modifies a requirement covers all of that requirement's scenarios in its
backlog, not only the one that changed.

[The lite walkthrough](../walkthrough-lite.md) walks through one day's requests,
one per track, with real output.

## Skip

```text
/specmaker typo in the sign-in error message
```

The agent should tell you this does not need a change folder and just fix it.
If the fix changes behaviour the master design describes, the agent says which
requirement and opens a lite change instead. The master changes only through
`archive`.

A skip fix committed while a change waits to start its next sprint makes that
`sprint-start` stop: no design lists that code. Accept it
(`--accept early-code:all "<reason>"`), or revert it. The
[lite walkthrough](../walkthrough-lite.md) shows both cases.

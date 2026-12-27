# Project Charter

> **TL;DR** <!-- One paragraph: what this system is, who uses it, and the one or two constraints that shape every design. -->

This file is read by every specmaker phase. Keep it short and true. Phases treat
it as settled context: a design that contradicts it must say so and record an
ADR, not silently diverge.

## Context

<!-- What the system does, for whom, and where it runs. Link the architecture overview if one exists. -->

## Stack

<!-- Languages, frameworks, data stores, hosting, CI. One line each. Decisions listed here need no new ADR; changing them does. -->
- Language/runtime:
- Frameworks:
- Data:
- Hosting/deployment:
- CI/CD:

## Conventions

<!-- Code style, layout, error handling, logging, branching/commit rules. Link existing docs instead of copying them.
     Naming follows the specmaker naming guide (references/naming.md in the specmaker skill). List here only the
     repository's own naming rules that override it, e.g. "DB columns stay camelCase (legacy schema)". -->

## Rules by Phase

<!-- Extra rules each phase must follow. Delete lines you do not need. -->
- ideate:
- propose:
- accredit:
- scrum:
- sprint:
- retro:

## Spec Areas

<!-- Requirement ID prefixes in use, one per capability area, so IDs stay unique. Example: - AUTH: identity/user-auth -->

## Quality Gates

<!-- Commands `specmaker.py gates` runs before sprint sign-off. Format: - name: `command`. All must exit 0. With a system map, components carry their own gates and these run for shared files or components without gates; name a gate `<name> (always)` to run it in every sprint (whole-repo checks). -->
- test: `echo "replace with your test command" && exit 1`

## Definition of Ready (story)

- Covers at least one scenario ID, or is typed enabler/spike/chore.
- Every task names its files and leaves no design decision to the implementer.
- Dependencies are planned in the same or an earlier sprint.

## Definition of Done (story)

- All tasks ticked; each covered scenario has a test that names its ID.
- Quality gates pass on the committed code.
- No change outside the sprint file boundary, unless it is recorded as a deviation.

## Review Policy

<!-- How much fresh-context review each change gets. Presets: quick (2 reviewers), standard (5), deep (7). -->
- Default preset: standard
- Lite track preset: quick
- Max re-review rounds: 2
- Reviewer model: <!-- optional; a different model from the drafting model catches different issues -->
- Reviewer agent: <!-- optional; name of a harness subagent to use for reviewers (default: the general-purpose subagent) -->

## Autonomy

<!-- Mode - guided: the agent asks at every phase gate. autopilot: the agent advances on its own
     through gates that are not human gates.
     Human gates (accreditation verdict, sprint sign-off, change-request decisions, rewinds, gated amends,
     appetite changes after approval) -
     signed (default, recommended): each decision is a statement signed with the approver's SSH key and verified
       against an allowed signers file outside the repository; with a hardware key (sk-*) it needs a touch.
       Needs OpenSSH 8.1+. Each approver runs `approvers add` once.
     terminal: a person types their name at an interactive terminal (a safeguard, not a security boundary).
     chat: the agent records the decision after you state it in chat (relies on the model obeying).
     A missing or unreadable line means signed. Each change keeps the mode it was created with;
     loosening it is itself a human gate. -->
- Mode: guided
- Human gates: signed

## Delivery Limits

<!-- See references/sizing.md in the specmaker skill. A missing or unreadable line means the default shown here. -->
- Sprint capacity: 8 points
- Max failed attempts: 3
- Max hours per story: 6

## Change Control

<!-- How change requests to a change in flight are handled (see references/change-requests.md in the specmaker skill).
     Sprint freeze on: during a sprint only blocker requests can be accepted; others wait for the sprint boundary.
     Max amendments per change: beyond this, `amend` needs --over-budget "<reason>". -->
- Sprint freeze: on
- Max amendments per change: 3
<!-- Plan approval: implementation starts only after a person approves the complete story/task
     tree and sprint plan (`approve-plan`, a human gate). full: required on the full track only (default);
     all: every change; off: never. -->
- Plan approval: full
<!-- Plan approval timing - separate (default): the design verdict and the plan approval are two decisions.
     with-verdict: the backlog is drafted during accreditation, and the person giving the design verdict approves
     the plan in the same decision (`accredit --with-plan`), so one signature covers both. The person still
     reviews both, and a plan changed later is approved again with `approve-plan`. -->
- Plan approval timing: separate

## Approvers

<!-- People who may give an accreditation verdict or a sprint sign-off. -->
-

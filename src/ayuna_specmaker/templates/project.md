# Project Charter

> **TL;DR** <!-- One paragraph: what this system is, who uses it, and the one or two constraints that shape every design. -->

This file is read by every specmaker phase. Keep it short and true. Phases treat
it as settled context: a design that contradicts it must say so and record a
decision, not silently diverge.

## Specmaker

<!-- Written by `specmaker init` and `specmaker update`. Don't edit it. -->
- Version line: 1.1
- Tools:

## Projects

<!-- Where this project's repository is: https://<host>/<path> or <user>@<host>:<path>, without a password. CI and other people fetch from there.
     Write `none yet` while the project is on your computer only. When parts of the design are built in other repositories, each of them has a
     line too: - <name of the project>: <URL> -->
- Repository:

## Context

<!-- What the system does, for whom, and where it runs. The design itself is in docs/design/. -->

## Stack

<!-- Languages, frameworks, data stores, hosting, CI. One line each. Choices listed here need no new decision; changing them does. -->
- Language/runtime:
- Frameworks:
- Data:
- Hosting/deployment:
- CI/CD:

## Conventions

<!-- Code style, layout, error handling, logging, branching/commit rules. Link existing docs instead of copying them.
     Naming follows the specmaker naming guide (`specmaker guide naming`). List here only the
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

<!-- Requirement ID prefixes in use, one per capability area, so IDs stay unique. Example: - AUTH: app-b/identity/user-auth -->

## Quality Gates

<!-- Commands `specmaker gates` runs for each sprint. All must exit 0. Format:
     - name: `command`                         a check without test results
     - name: `command` -> `path/results.xml`   a test run that writes its results as JUnit XML
     The results file proves which scenarios passed, by the scenario ID in each test's name, so at least one gate
     needs it. Examples: pytest --junitxml=build/tests.xml, gotestsum --junitfile, jest-junit, surefire.
     A component can have gates of its own, after these, under a heading `### <component>`, or
     `### <implementation>` if implementations.md says where it is built. They run in its folder, and these run for shared files and components without gates;
     name a gate `<name> (always)` to run it in every sprint (whole-repo checks).
     The gate `security` is your own scanner for dependencies, secrets and code; it runs in every sprint:
     - security: `command` ignores `file`      the scanner's own list of tolerated weaknesses; each new line is accepted by name -->
- test: `echo "replace with your test command" && exit 1`

## Shared Paths

<!-- Files that belong to no component in docs/design/, once there are several: one path per line, such as - `.github/` -->

## Definition of Ready (story)

- Covers at least one scenario ID, or is typed enabler or chore.
- Says what it depends on. Every task names its files and what it needs, and leaves no design decision to the implementer.
- Dependencies are planned in the same or an earlier sprint.

## Definition of Done (story)

- All tasks ticked; each covered scenario has a passing test with its ID in the name.
- Quality gates pass on the committed code, and a fresh verifier checked it.
- No change outside the sprint file boundary, unless it is recorded as a deviation.

## Review Policy

<!-- How much fresh-context review each change gets. Presets: quick (2 reviewers), standard (5), deep (7).
     Lite changes get quick. -->
- Default preset: standard
- Reviewer model: <!-- optional; a different model from the drafting model catches different issues -->
- Reviewer agent: <!-- optional; name of a harness subagent to use for reviewers (default: the general-purpose subagent) -->

## Autonomy

<!-- Mode - guided: the agent asks at every phase gate. autopilot: the agent advances on its own
     through gates that are not human gates.
     Human gates (the design with its plan, each sprint, change requests, rewinds, drops, a changed appetite) -
     signed (default, recommended): each decision is a statement signed with the approver's SSH key and verified
       against an allowed signers file outside the repository; with a hardware key (sk-*) it needs a touch.
       Needs OpenSSH 8.1+. Each approver runs `approvers add` once.
     unsigned: for trials. The agent records the decision after you state it in chat, and nothing proves who took it.
     A missing or unreadable line means signed. The stricter of this line and the mode a change began with applies;
     loosening a change is itself a decision: `ask <id> mode unsigned`. -->
- Mode: guided
- Human gates: signed

## Delivery

<!-- Sprint capacity: how much the team can review and sign in one sprint (`specmaker guide sizing`). A missing or
     unreadable line means 8 points.
     Main branch: only needed if specmaker can't find it, or if CI finds another one. Add `- Main branch: <name>`. -->
- Sprint capacity: 8 points

## Approvers

<!-- People who may approve designs and sprints. -->
-

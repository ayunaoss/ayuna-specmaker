# {cr}: {title}

> **TL;DR** <!-- One line: what is asked, the class (0-3), and the recommended outcome. Fill in at triage. -->

- Requested by: {by}
- Received: {received} (phase: {phase})
- Blocker: {blocker}
- Status: see `specmaker cr list` (the script owns the status)

## Request

<!-- The request in the requester's own words. Quote; do not improve it. -->
{reason}

## Goal Fit

<!-- Which goal (G1...) does this serve? If none, it is new scope (class 3) and belongs in a new change. -->

## Classification

<!-- Answer both questions, then pick the class.
Q1: Does it change anything observable from outside (a scenario, a contract, a decision)?
Q2: Is it needed to meet the current goals?
- Class 3 New scope: Q2 no -> defer to a new change (check this first)
- Class 0 Implementation: Q2 yes, Q1 no, stays within the file boundary -> fix in the sprint
- Class 1 Plan: scenarios unchanged; order/size/split of work changes -> backlog
- Class 2 Design: Q1 yes and Q2 yes -> amend (ideate if goals/scope/shape change, else propose)
Blocker = continuing the current sprint would build something known to be wrong. -->
- Q1 observable change:
- Q2 needed for current goals:
- Class:

## Impact

<!-- Paste or link the output of `specmaker impact <id> --reqs <IDs>`: requirements, scenarios,
stories, files, tests, and signed sprints that would reopen. Add the size of the work (XS to L per story). -->

## Options

<!-- At least: reject, defer, and the cheapest way to accept. For accept options, say where the change
re-enters (backlog / propose / ideate) and whether code must be rewound (head / sprint:N / change). -->

## Recommendation

<!-- One option with the reason. A person decides: `specmaker ask <id> request {cr} --outcome ...`. -->

## Decision

<!-- Filled in after the decision: outcome, reason, by whom, ledger entry (L-NNN). The signed decision is in approvals/. -->

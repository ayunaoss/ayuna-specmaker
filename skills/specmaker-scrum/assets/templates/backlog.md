# Backlog: <!-- change-id -->

> **TL;DR** <!-- Number of stories and points; number of sprints against the appetite; the riskiest story and why. -->

- Capacity per sprint: 8 points <!-- not above project.md "Sprint capacity" -->
- Team: <!-- agent / humans; who owns human-only tasks -->

<!--
Format (the script parses it):
#### S<n> - As a <role>, I want <x>, so that <y>
- **Covers**: AREA-01.1, AREA-01.2   scenario IDs (acceptance criteria)
- **Size**: M                        XS | S | M | L = 1, 2, 3, 5 points (or **Points**: 3 instead); XL is split
- **Priority**: Must                 Must | Should | Could | Won't
- **Depends**: S1                    optional
- **Removes**: AREA-02               REMOVED requirement IDs whose code and tests this story deletes
- **Type**: story                    story | enabler | spike | chore
- **Resolves**: U3                    spike stories only: the design unknowns they answer
- [ ] T<story>.<n> <imperative step> - files: path/a.ts, path/a.test.ts - owner: agent|human

The epic is the roadmap milestone and the feature is this change. A large backlog may group its stories:
## E<n> - <group>    and under it    ### F<n> - <group>
-->

## Stories

#### S1 - As a <!-- role -->, I want <!-- capability -->, so that <!-- benefit -->
- **Covers**: <!-- AREA-01.1, AREA-01.2 -->
- **Size**: M
- **Priority**: Must
- **Type**: story
- [ ] T1.1 Write failing tests for <!-- AREA-01.1, AREA-01.2 --> - files: <!-- tests/... -->
- [ ] T1.2 <!-- implement ... --> - files: <!-- src/... -->

## Sprint Plan

| Sprint | Goal | Stories | Points |
|---|---|---|---|
| 1 | <!-- demoable goal --> | S1 | 3 |

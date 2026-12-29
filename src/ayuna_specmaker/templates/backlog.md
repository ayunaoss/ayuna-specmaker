# Backlog: <!-- change-id -->

> **TL;DR** <!-- Number of stories and points; number of sprints against the appetite; the riskiest story and why. -->

- Capacity per sprint: 8 points <!-- not above project.md "Sprint capacity" -->
- Team: <!-- agent / humans; who owns human-only tasks -->

<!--
Format (the script parses it):
#### S<n> - As a <role>, I want <x>, so that <y>
- **Covers**: AREA-01.1, AREA-01.2   scenario IDs (acceptance criteria)
- **Design**: D2, AREA-01          the parts it builds: decisions, requirements, `<page> <group>`, `<page>#<block>`, or Build
- **Size**: M                        XS | S | M | L = 1, 2, 3, 5 points (or **Points**: 3 instead); XL is split
- **Priority**: Must                 Must | Should | Could | Won't
- **Depends**: S1                    stories whose results it uses, or none
- **Removes**: AREA-02               REMOVED requirement IDs whose code and tests this story deletes
- **Type**: story                    story | enabler | chore
- **Repairs**: AREA-01.2              a scenario under Must keep working that is broken now and passes from here on
- [ ] T<story>.<n> <imperative step> - files: path/a.ts, path/a.test.ts - needs: T1.1 (or none) - owner: agent|human

The epic is the roadmap milestone and the feature is this change. A large backlog may group its stories:
## E<n> - <group>    and under it    ### F<n> - <group>
-->

## Stories

#### S1 - As a <!-- role -->, I want <!-- capability -->, so that <!-- benefit -->
- **Covers**: <!-- AREA-01.1, AREA-01.2 -->
- **Design**: <!-- D1, AREA-01 -->
- **Size**: M
- **Priority**: Must
- **Depends**: none
- **Type**: story
- [ ] T1.1 Write failing tests for <!-- AREA-01.1, AREA-01.2 --> - files: <!-- tests/... --> - needs: none
- [ ] T1.2 <!-- implement ... --> - files: <!-- src/... --> - needs: T1.1

## Sprint Plan

| Sprint | Goal | Stories | Points |
|---|---|---|---|
| 1 | <!-- demoable goal --> | S1 | 3 |

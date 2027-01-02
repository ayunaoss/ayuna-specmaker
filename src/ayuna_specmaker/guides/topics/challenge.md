# Challenge: everything asked for earns its place

## In the record

One row for each goal, feature and capability in section 3; once section 8 has them, for each
requirement too. The **Goal** cell of a requirement names the goal it serves (`G1`). A goal that no requirement
serves ends its own row with `Kept: no requirement, because <why>`. What happens without it? Which simpler or existing option was checked, and
where? The outcome is kept, reused, merged or dropped, with the reason. What is dropped goes to
the non-goals. Then the line `Contradictions:`, with the master, a decision or the ledger, and how
each was settled, or `none`.

## The challenger

One fresh reviewer argues against sections 1 to 5, on every full-track change and every roadmap.

1. `check <id> --prepare-review` writes its instructions. Dispatch it (`guide reviewing`).
2. Go through its Majors with the user, **who decides**: drop, shrink, reuse, or keep. What
   they keep goes into section 3 and
   `ledger <id> --kind kept --ref accredit-r<N>-challenger#G<n> "<their reason>"`.
3. `phase <id> propose` refuses while one is open, or sections 1 to 5 changed since.

## Optional lenses

For a risky or novel idea, offer more fresh reviewers, one per lens.

- Pick three to five that fit the
  idea (for example, "cost and scale" for a data pipeline, or "migration" for a
  rewrite).
  `cost-scale`, `ux`, `migration`, `operability`, `security`, `maintainability`, `inventive`.
- `check <id> --prepare-review --lenses cost-scale,ux` writes their instructions
  (`Mode: BRAINSTORM`). They get the record and `project.md`, and not the ledger, because they
  exist to challenge the decisions recorded there. Reports go to `reviews/ideate-r<N>-<lens>.md`.
- Summarise the two or three objections that matter most. Discuss each with
  the user, update the record, and record each outcome in the ledger.

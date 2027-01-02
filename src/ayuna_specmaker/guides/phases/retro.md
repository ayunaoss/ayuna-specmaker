# Retro: lessons, then the archive

## 1. Retrospective

`phase <id> retro` wrote `changes/<id>/retro.md` with the facts the script knows. You fill in the rest.

**On the lite track** it is the short form: what shipped (from the signed sprint), the drift result for the touched
capabilities (`guide drift`, steps 1 and 2, scoped to them), and one lesson, or `none: <why>`. Skip the interview, apply a lesson
to `project.md` only if the user agrees (step 2), then continue at step 3. The rest of this step is the full track.

Explain the facts, from the backlog, the sprint files, the review reports and the ledger:

- the points planned and finished per sprint, against the appetite, and the stories that were sized wrong and why
- every STOP (`attempt`, in the ledger) and what got past it
- the number of review rounds and findings by severity
- the deviations and amendments, and what caused each
- the gate failures, verifier FAILs, and accepted gaps
- the change requests (`cr list`): how many were received, rejected, deferred, folded into the backlog, and amended, plus how many were
  blockers, with the requesters. Note any rewinds (`ledger`). A high count of amend outcomes or rewinds is a lesson about ideate or the
  intake, not about the build.
- the unknowns (`status` shows the count): how many were registered by class, and each escaped one (`ledger --kind escaped`). For every
  escaped unknown, ask what question at propose would have found it. That question is a lesson: a line under Rules by Phase in
  `project.md` such as "probe the vendor's rate limits before the approval". Escaped unknowns that keep coming from one area are worth a
  standing rule.

Then discuss them with the user, **one question at a time**: what helped, what hurt, and what to change. Keep only lessons that are specific
and actionable. "Communicate better" is not one. "Name the external rate limit under constraints" is.

## 2. Promote lessons

For each lesson that should change future work, propose an exact edit to `project.md`: a line under Rules by Phase, the Definition of Ready or
Done, the Review Policy, or the Quality Gates. Apply it only after the user agrees.

## 3. Check the wording

The master has read as your section 8 says since the signature. It must be plain facts about the system. The propose phase writes section 8 in present tense, so this is normally a quick read.
Scan its blocks for change wording: "now", "no longer", "new", "instead of", "will be changed to".

If you find any, show the user the exact rewording. If they want it fixed before archiving, follow `guide wording-fix`: one reviewer, one
signature, and no sprint runs again.

## 4. Archive

1. `archive <id> --dry-run` shows what the archive writes: which text counts as built, and every known difference. Show the user that output,
   with a one-line explanation of each, and **end your turn** with the question "Archive now?"
2. Only after the user has seen the dry-run and says yes, run `archive <id>`. An earlier "finish the retro" is not
   that yes, because the user had not yet seen it. The script:
   - refuses if a question still waits for a signature, or code changed after the last one (`--accept early-code:all "<reason>"` when the
     user keeps it)
   - refuses if the master no longer has the signed text, or what the change was based on is another one now (base drift)
   - marks the signed text as built, and adds known differences that were accepted. It changes no other text
   - sets the record to Built (Settled for docs-only and `design`), and names superseded decisions in older records
   - moves the change to `specmaker/archive/YYYY-MM-DD-<id>/`
   - says when the change completes a milestone in `roadmap.md`; tell the user
3. Commit first, so that the archive gets a commit of its own.

If main's master changed meanwhile, or Git reports a conflict in `docs/design/`, don't merge the script's lines by hand: take either side,
then the user runs `specmaker update`, which writes them again. Two designs that changed the same block: the second is amended.

To end a change that will not be built, see "Dropping a change" in `guide repairs`.

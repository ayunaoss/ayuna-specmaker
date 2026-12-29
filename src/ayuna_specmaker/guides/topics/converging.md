# Converging: from findings to an end

Reviews tend to keep producing findings forever. These rules make them stop:

1. **Zoom-out first.** Triage zoom-out Blockers before anything else. If one
   changes the design's shape, set the other reports aside and re-dispatch
   once the design is revised.
2. **Merge duplicates** without losing their sources: each merged item keeps
   every `<report>#G<n>` it came from.
3. **Triage** every Blocker and Major finding with the user, one at a time
   where needed. Each gets one outcome:
   - `FIX`: you propose the exact edit; the user approves it.
   - `CONTEST`: the finding is wrong. Cite `doc:` or `code:` evidence the
     reviewer **was given**. A memory of the conversation is not evidence;
     without citable evidence, use `ESCALATE`. Never contest a comprehension
     finding: if a fresh reader misunderstood, the text is unclear.
   - `ESCALATE`: the answer lives outside the files. The user decides, and the
     fact is then written into the design, or the user confirms that nothing
     changes.
   - `DECLINE` (**Majors and Nits only**): valid, but accepted as a trade-off,
     with the reason. A **Blocker is never declined**: it is fixed, contested
     with evidence, escalated, or carried into the plan (`--kind condition`) as a
     story that names the ledger entry, when the work needs no design edit.
     The script refuses to go on while a Blocker in a lens's latest report is
     neither re-reviewed nor settled this way.
   Never change a reviewer's severity; contest it instead. Add text to the
   design only when a human reader needs it, not just to satisfy a reviewer.
   Nits are fixed if cheap, otherwise ignored.
   A finding that names no defect is dropped, not acted on: tell the
   user how many. A fix removes its defect and changes nothing else.
4. Record each outcome in the ledger with `--ref <report>#G<n>`, using the
   kind named after it: `contested`, `escalated`, `declined` or `condition`;
   what the user keeps against a challenge is `kept`; an answered question is `answer`. FIX needs no entry: the next round
   reviews it. `decision` is for design and process choices, never for a
   finding. This stops the next round from
   re-raising them. The ledger is append-only: to change an outcome, add a new
   entry; the latest one stands.
5. **Every edit is reviewed**, also a small one: run `check <id> --prepare-review`
   again. It names who reviews the round: consistency, each lens whose Blocker or Major was
   fixed, and zoom-out if the preset has it. An amendment starts over with the whole
   preset.
6. **Weaker items** are restored, or the user accepts each one by name with a reason:
   `--accept weaker:<item> "<reason>"` at the approval. The mark stays on the list until then,
   however often the text is edited.
7. **Stop** when a round has no Blocker or Major with evidence, or when the
   round cap in `project.md` (default 2 re-review rounds) is reached. After the cap, an
   edit is still reviewed, but the list of changes tells the reviewers to report only the
   marks and the defects that this edit caused. Anything else goes to the user, who has it fixed or
   carries it into the plan. `sign` shows every Major that is still open.

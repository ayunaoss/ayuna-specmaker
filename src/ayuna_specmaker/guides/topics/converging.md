# Converging: from findings to an end

Reviews tend to keep producing findings forever. These rules make them stop:

1. **Zoom-out first.** Triage zoom-out Blockers before anything else. If one
   changes the design's shape, set the other reports aside and re-dispatch
   once the design is revised.
2. **Merge duplicates** without losing their sources: each merged item keeps
   every `<report>#G<n>` it came from.
3. **Triage** every Blocker and Major. Each gets one outcome:
   - `FIX`, clear: the edit removes the defect and changes no goal, non-goal,
     requirement, scenario, decision, contract, dependency, limit, unknown or file
     boundary. You make it. The user sees all of them together before the approval.
   - `FIX`, any other: the user decides. Show **one list** with your recommendation
     for each, and discuss any entry they open. Record it with `--kind fix --ref
     "<report>#G<n>, <item>"` before the next round: the script refuses without it.
   - `CONTEST`: the finding is wrong. Cite `doc:<file>#<section>` or `code:<path>:<line>` that the
     reviewer **was given**; the script refuses without one. A memory of the conversation is not evidence;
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
   Nits never start a round: they go in with the next edit that is needed anyway, or
   all in one edit of the wording (`--wording-only`: consistency alone reviews it), or stay.
   A finding that names no defect is dropped, not acted on: tell the
   user how many. A fix removes its defect and changes nothing else.
4. Record each outcome in the ledger with `--ref <report>#G<n>`, using the
   kind named after it: `contested`, `escalated`, `declined` or `condition`;
   what the user keeps against a challenge is `kept`; an answered question is `answer`. A clear FIX needs no entry: the next round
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
7. **Found late** (`Origin: late`, in a re-review): it blocks no round, and the user decides on
   each, in one list: fix it now (`fix`), carry it into the plan (`condition`) or, a
   Major only, leave it (`declined`). Until then nobody can approve the design.
8. **Stop** when no Blocker or Major is open. A review has **three rounds**. The script
   refuses a fourth: show the user what is open and the choices it prints, and end your turn. It is one
   more round (`--one-more "<their words>"`), settling without an edit, going back
   (`phase <id> propose --back "<their words>"`) or dropping the change.
   `sign` shows every Major that is still open.

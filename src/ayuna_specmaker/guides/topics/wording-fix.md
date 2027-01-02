# A wording fix in an approved design

An approved design is locked. For a pure wording fix, edit the text, run
`check <id> --prepare-review --wording-only` and dispatch the one reviewer it
names. Then `ask <id> design --wording-only` and a signature. No sprint runs
again. The script refuses it when an ID changes or an item isn't `same`: then
`amend`.

Before the approval, `--wording-only` works too, after a review: for Nits that are corrected together. It uses up
no round (`guide converging`).

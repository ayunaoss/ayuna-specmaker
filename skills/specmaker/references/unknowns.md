# Unknowns, probes and spikes

An unknown settled before accreditation costs an edit. One found after it
costs a change request, an amendment, a new review, a new verdict, and
reopened sprints. So specmaker makes the design say what it does not know,
and settles as much of it as it can before the design is locked.

## The register

`hld.md` (section 9, Risks and Unknowns) and `lld.md` (section 14, Unknowns)
hold one table:

| ID | Unknown | Affects | Class | Answer, assumption or tripwire |
|---|---|---|---|---|
| U1 | Does the session store support TTL on update? | AUTH-01, ADR 0001 | probe | Yes: `touch()` resets TTL (probes/U1-store-ttl.md) |
| U2 | Does p99 stay under 50 ms with the extra write? | AUTH-01 | spike | Assume yes; fallback: batch last-seen writes every 10 s |
| U3 | Will support accept a 30-minute default? | AUTH-01.1 | assume | Tripwire: more than 5 complaints in the first week |

- **ID** `U1`, `U2`… is permanent. The LLD carries every HLD row with the
  same ID; a settled row stays, with its answer.
- **Affects** names what depends on it: requirement IDs (`AUTH-01`, or a
  scenario `AUTH-01.2`), ADRs, design sections. A spike must name at least one
  requirement of this change: scrum uses them to hold stories behind it.
- **Class** says how it gets settled:

| Class | When | Settled by | Last column |
|---|---|---|---|
| resolve | Someone or something already knows: code, docs, a person | Reading or asking, now | The answer and its source (ledger L-NNN, file, person) |
| probe | An experiment can answer it in about an hour | A time-boxed probe, before accreditation | The answer; the note is `probes/U<n>-<slug>.md` |
| spike | Only a running sprint can answer it: real infrastructure, real load, a vendor | A spike story in sprint 1 | The working assumption, and the fallback if it is wrong |
| assume | Being wrong is cheap, or cannot be tested in this change | Nothing now; a tripwire watches it | The assumption and its tripwire: what shows it is wrong, and who watches |

No unknowns at all is a claim: replace the table with
`None - <why you are sure>`. `check` accepts only that form, and reviewers
test it. Probe notes (`probes/*.md`) are locked with the design.

## Finding them

Ask of every decision in the design: "what would have to be true for this to
work, and have we seen it be true?" Typical sources:

- a library or framework behaviour the design relies on
- a limit: rate, size, quota, timeout of an external API
- the shape, volume or quality of existing data
- a performance or cost figure
- how existing code behaves on a path nobody has read yet
- a person's or team's acceptance

## Probes

A probe answers one unknown, now, before the design is locked. It needs no
approval: tell the user each answer and what it changes.

1. Copy the propose skill's `assets/templates/probe.md` to
   `changes/<id>/probes/U<n>-<slug>.md`. State the question and a time box.
2. Read code, run read-only commands, or write throwaway code under
   `changes/<id>/probes/U<n>/`. Never edit the project's own files; probe code
   is not production code and is not reused as such.
3. Fill in Findings with evidence and Answer in a sentence or two. If the time
   box runs out, say what is still unknown and reclassify the row (spike or
   assume).
4. Update the register row and every design section the answer changes.

`check <id> design` fails a probe row without an answered note.

Prefer a probe to a spike whenever an agent can answer the question in an
hour. That is where agentic work is cheapest, and it keeps later sprints free
of surprises.

## Spikes

What remains for a sprint is kept small and early:

- The design is written on the working assumption, and the fallback is
  stated, so the reviewers and the approver see what is being bet on.
- Scrum gives each spike unknown a spike story (`**Type**: spike`,
  `**Resolves**: U2`) in sprint 1. Every story that builds a requirement the
  unknown affects lists the spike under `**Depends**` and runs in a later
  sprint. `check <id> backlog` enforces this.
- After it runs, the row keeps class `spike`; its outcome goes in the answer
  column (through `amend` when the design is locked). Stories in sprints
  already signed off are not re-ordered.
- In the sprint, the spike writes its answer in the sprint file and the
  ledger. Confirmed: later sprints go ahead. Disproved: the fallback is a
  design change, raised at once with `cr add --blocker`. No dependent story
  has been built yet, so nothing signed off reopens.

## Escaped unknowns

An unknown the register never listed, found after accreditation, is an
escaped unknown. Record it as soon as it is found, next to the deviation or
change request it causes:

`ledger <id> --kind escaped "<what was not known, and what it affects>"`

`status` shows the register and the escaped count. The retro asks, for each
escaped unknown, what question at propose would have found it, and turns the
answer into a rule in `project.md`. The goal is no escaped unknowns after
sprint 1.

## Compatibility

The register is required on the full track for changes created once this
check existed (`new` writes `"unknowns_register": true` to `change.json`).
Lite changes may keep one; if they do, it is checked. On older changes the
checks only warn, so nothing that passed before fails after an upgrade.

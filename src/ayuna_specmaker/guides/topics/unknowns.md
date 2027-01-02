# Unknowns and probes

An unknown settled before the design is approved costs an edit. One found after it
costs a change request, an amendment, a new review, a new approval, and
reopened sprints. So specmaker makes the design say what it does not know,
and settles as much of it as it can before that.

## The register

Section 4 of the record (Unknowns and risks) holds one table:

| ID | Unknown | Affects | Class | Answer, assumption or tripwire |
|---|---|---|---|---|
| U1 | Does the session store support TTL on update? | AUTH-01, D1 | probe | Yes: `touch()` resets TTL (probes/U1-store-ttl.md) |
| U2 | Does p99 stay under 50 ms with the extra write? | AUTH-01 | spike | spike-write-load: yes, 31 ms at 200 requests per second |
| U3 | Will support accept a 30-minute default? | AUTH-01.1 | assume | Tripwire: more than 5 complaints in the first week |

- **ID** `U1`, `U2`… is permanent. A row is never removed; a settled one
  stays, with its answer.
- **Affects** names what depends on it: requirement IDs (`AUTH-01`, or a
  scenario `AUTH-01.2`), decisions, goals.
- **Class** says how it gets settled:

| Class | When | Settled by | Last column |
|---|---|---|---|
| resolve | Someone or something already knows: code, docs, a person | Reading or asking, now | The answer, and `Source: <file, URL, L-NNN or person>` |
| probe | An experiment can answer it in about an hour | A time-boxed probe, before the review | The answer; the note is `probes/U<n>-<slug>.md` |
| spike | It needs real work: a library in practice, infrastructure, load, a vendor | A change of kind `spike` that comes first (`guide spikes`) | The name of the spike, and what it found |
| assume | Being wrong is cheap, or cannot be tested in this change | Nothing now; a tripwire watches it | The assumption, and `Tripwire: <what shows it is wrong, and who watches>` |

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

A probe answers one unknown, now, before the design is approved. It needs no
approval: tell the user each answer and what it changes.

1. Copy the text that `guide probe-template` prints to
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

## Escaped unknowns

An unknown the register never listed, found after the approval, is an
escaped unknown. Record it as soon as it is found, next to the deviation or
change request it causes:

`ledger <id> --kind escaped "<what was not known, and what it affects>"`

`status` shows the register and the escaped count. The retro asks, for each
escaped unknown, what question at propose would have found it, and turns the
answer into a rule in `project.md`.

## On the lite track

Section 4 may say `none`, with the reason. When it has the table, it is checked.

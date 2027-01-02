# The master design and the record of a change

There are two kinds of design document, both in `docs/design/`:

| | Master: `index.md`, `<component>/index.md`, `<component>/<capability>.md` | Record: `decisions/<change-id>.md` |
|---|---|---|
| Answers | What is the design now? | Why, who, when, and what exactly was decided? |
| Shows | What is signed, and whether it is built yet | One change, from draft to built |
| Written by | The script, when the design is signed | You, with the user; its header by the script |

Never edit the master by hand. If something in it is wrong, a change corrects
it. The folder is complete on its own: nothing in it links to a file outside
it, and code files are named as plain text.

## The record

`new` creates it. The title and the table above section 1 belong to the
script (`set <id> title "..."` changes the title). `none`, with the reason, is
an answer in any section or field; an empty one is not. Nest lists by four
spaces.

| Section | Holds |
|---|---|
| 1. Why | TL;DR, problem, users, goals (`G1`...), non-goals, success measures, constraints and assumptions |
| 2. Impact | What the change touches: requirements, scenarios, components, contracts, files; who needs a migration or a notice; decisions and open changes concerned. `### Must keep working`: scenario IDs or exact test names in backticks, one per bullet. Confirmed by the user before the rest is written |
| 3. Challenge | One row per goal, feature and, once section 8 has it, requirement; no blank cells. Outcome: kept, reused, merged or dropped, with the reason. Then `Contradictions:` |
| 4. Unknowns and risks | The register (`guide unknowns`) and the risks |
| 5. Approach | The solution in plain words, a diagram, alternatives and why they lost, what is settled for propose |
| 6. Decisions | `### D1: <what>`, with why, who decided, consequences, what it supersedes; new dependencies or services, each with its security check; the line about sensitive data |
| 7. Build | Test strategy, migration and rollout, phases, file boundary, contract declarations |
| 8. Changes to the design | The exact new text for the master (below) |

- On the full track, sections 6 to 8 stay empty until ideate is finished the
  first time. When a change returns to ideate, its text stays.
- On the lite track the record stays short: section 1 holds problem, goals and
  non-goals, section 5 a sentence or two, other fields only where they apply.
- A docs-only change leaves out sections 5 and 7, and needs only `Contradictions:` in section 3. A `roadmap` change ends with section 5. A spike has its own template (`guide spikes`), and a `build` change a file of its own (`guide building`).
- `check` warns when a section is over the word limit named in the template.
- Links in sections 1 to 7 lead only to `index.md` and to records that
  were approved once. Name anything else in words: it can go away one day, and the record can't be changed then.

**Decisions.** Others refer to one as `<change-id>/D1`. A decision that
replaces an earlier one says `- Supersedes: add-export/D2`; that record must be
of a finished change. Each says `- Costly to reverse: yes` or `no`. A costly one compares at
least two options under `#### Option 1: <name>`, and section 8 adds or changes a
block under Key decisions that names it as `<change-id>/D1`. New dependencies or
services need a block under Technology and deployment.

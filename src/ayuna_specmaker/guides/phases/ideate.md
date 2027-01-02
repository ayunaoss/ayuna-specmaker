# Ideate: from idea to a settled approach

**Goal:** sections 1 to 5 of the record `docs/design/decisions/<id>.md`, short enough that a
newcomer can read them in ten minutes and understand *what* problem we are solving, *for whom*,
*why this shape of solution*, and *what we decided not to do*. Data models, APIs and libraries come
later, in sections 6 to 8, which stay empty until then.

## 1. Orient

- Read `project.md`, `ledger.md` if present, the master design (`docs/design/index.md` and the
  pages the idea touches) and its inventory (`design`, and `design --map` for the components). In an existing codebase, look at the code
  areas the idea touches before asking questions, so your questions are informed.
- If `docs/design/roadmap.md` exists, run `roadmap`. A change without a row adds its own
  (`guide roadmap`).
- **Impact first** (`guide impact`): `check` refuses the other sections until the user confirmed it.

## 2. Converse (most of the phase)

Explore the idea with the user, **one question per message**. Lead with what you understood and what
worries you, then ask the single most useful next question. Cover these, in whatever order the
conversation goes:

- **Problem:** what hurts today, for whom, and how often? How is it handled now, and why is that not
  good enough?
- **Users and stakeholders:** who uses it, who operates it, who pays, and who can say no?
- **Outcome:** what does success look like, and how will it be measured (numbers, not adjectives)?
- **Boundaries:** what is explicitly out of scope? Ask about the tempting neighbour features.
- **Appetite:** the most sprints this is worth, before anyone designs it. Record it with
  `set <id> appetite <sprints>` (default 3), and shape the design to fit.
- **Constraints:** deadlines, budget, compliance, platforms, existing systems that must not change,
  team skills.
- **Shape:** two or three candidate approaches, including "buy or reuse instead of build" and "do
  nothing". Push on the weakest point of each.
- **Risks and unknowns:** what would make this fail? What are we guessing? Register each unknown
  (section 4: `U1`, `U2`...) with what it affects and a class: resolve, probe, spike or assume
  (`guide unknowns`). The propose phase answers or probes them before the design is approved.

Behaviour during the conversation:

- While exploring the problem, users and outcome, ask open questions without canned answers or a
  recommended option: the user's own words are the material. Offer options only for the shape of the
  solution.
- Challenge before you agree. When the user states a conclusion, test it: name the strongest
  counter-argument and what they may not be seeing.
- Bring in knowledge the user may lack (prior art, known failure modes, standards), and say where it
  came from.
- Keep a running hypothesis. Every few turns, restate it in two or three sentences so the user can
  correct drift early.
- Record firm decisions as they happen: `ledger <id> --kind decision "<decision and reason>"`.
- **Several features?** When the idea needs more than one change, or more than three sprints, say so,
  and with the user's yes run `set <id> kind roadmap`. Then follow `guide roadmap` instead of steps
  4 and 5.
- If the user wants to stop and continue later, write what you have to the record, with open questions
  as rows of the Unknowns table, so the next session can pick up from the file.

## 3. Write sections 1 to 5

When the problem, scope and shape are clear, ask once: "Ready for me to write it down?" Then fill the
rest of sections 1 to 5.

- Use the user's words for the problem. Use your own words for the solution overview.
- **Challenge** (section 3): one row for each goal, feature and capability, and the line
  `Contradictions:` (`guide challenge`).
- **Alternatives** (section 5) lists each option discussed, with the concrete reason it lost. Propose
  compares them again where a decision is costly.
- Include a Mermaid context diagram: the system as one box, with the actors and external systems
  around it.
- Keep each section within the limit the template names. Write the `> **TL;DR**` last.

Run `check <id> record` and fix every error.

## 4. The challenger

`check <id> --prepare-review`, dispatch the one reviewer it names (`guide reviewing`), and settle each
of its Majors with the user (`guide challenge`).

## 5. Close

Show the user the record's path, the TL;DR, and the unknowns that remain, with their classes. An
unknown that blocks the shape of the solution is answered now; the rest go forward to propose with
their IDs. Never turn a question into a silent assumption: an assumption is a registered unknown of
class assume.

When the user agrees that it is right, run `phase <id> propose`, then `next <id>`.

Here again after `amend --to ideate`? Follow `guide amending`.

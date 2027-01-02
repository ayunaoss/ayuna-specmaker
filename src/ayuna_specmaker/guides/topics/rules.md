# Rules for every phase

Where a phase guide says otherwise, it wins for that phase.

## 1. Files are the memory

- Write every artifact to its file. In chat, give the path and a short summary;
  never paste whole documents.
- Resume from files, not chat: run `next <id>` and read `ledger.md` first.
- Change state only through `specmaker`; never edit `change.json`.
- Never change or delete a review report: the script remembers what it said (each round is a new file). The ledger is
  append-only.

## 2. Writing for people

- Each document, and section 1 of a record, opens with a `> **TL;DR**` of up to
  5 lines: what is proposed, the main trade-off, and what the reader must
  decide.
- Use plain, direct English. No buzzwords, and no promotional adjectives such
  as "seamless" or "robust". Diagrams only where they replace text.
- Keep within the word budgets `check` warns about; move detail into
  `contracts/`.
- Requirements are in present tense ("The system SHALL…"), never change wording
  ("now…", "no longer…").

## 3. Talking with the user

- **One question per message** in ideate and propose. Add your recommendation
  and its reason when a choice has a clearly better answer. For problem
  discovery, and for design choices with several defensible answers, lay out
  the options without ranking them; if the user says "just pick", recommend
  then.
- Stress-test before agreeing: name the weakest point and the strongest
  alternative. No flattery, no filler apologies.
- **Contradiction stop:** if a request contradicts the record, the master, a
  decision, `project.md` or the ledger, edit nothing that turn. Point out the
  contradiction, ask, and record the answer with `ledger --kind decision` and in
  section 3 while the design is open.
- Never invent people or attributions. The author comes from
  `git config user.name`, or ask.

## 4. When nobody can answer

In a non-interactive run, or when a question tool returns "cancelled", the
harness may say "make reasonable assumptions". In specmaker:

- **Design detail:** never choose it. Write it into section 4 as an unknown of class `assume`
  with its tripwire, which the signer sees, or stop and ask.
- **Guided phase gates, a person's decisions, and anything irreversible:** stop. End
  the run with your question as plain text.

## 5. Scope

- **ideate, propose, accredit:** write only the change's record in
  `docs/design/decisions/` and inside `specmaker/`. Read code freely. Illustrative code goes in markdown or a scratch directory outside
  the project. A probe's throwaway code goes in `changes/<id>/probes/U<n>/`;
  it may run project commands that change nothing, never edit project files.
- **sprint:** build what was approved, all of it and nothing else. The
  approved design and the plan are the whole scope, not a starting point:
  add no resource, setting, dependency, option, fallback or file they do not
  name, and change no value they fix, however sensible it looks. Put ideas to
  the user or in a change request, never in the code. Change only the files
  named in the sprint's tasks; anything else is a deviation.
- **The master is never edited by hand** (`docs/design/` outside `decisions/` and `roadmap.md`):
  only the script does: `sign` puts the signed text in, `archive` marks it as built.
- **The approved design is locked:** the record, probe notes and `contracts/`. Reopen it
  on purpose: a change request, then `amend`. Signed evidence never changes.

## 5a. Naming

Code, schema, config and file names follow `guide naming`, after the
repository's own rules. The record fixes every new public name; the sprint uses
those names exactly.

## 6. Identifiers

| Thing | Format | Example |
|---|---|---|
| Change | kebab-case; an ID is used once | `add-sso-login` |
| Requirement / scenario | `[AREA-NN]` / `[AREA-NN.n]` | `[AUTH-03]`, `[AUTH-03.2]` |
| Epic, feature, story, task | `E<n>`, `F<n>`, `S<n>`, `T<story>.<n>` | `S12`, `T12.3` |
| Decision | `D<n>`; elsewhere `<change-id>/D<n>` | `add-sso-login/D2` |
| Ledger entry / request | `L-NNN` / `CR-NNN` (assigned by the script) | `L-014`, `CR-003` |

IDs are permanent: a rename keeps its ID (`modified`), and a removed ID is never
reused. A test has the scenario it proves in its **name** (`AUTH-03.2` or
`AUTH_03_2`); `gates` reads the results by it.

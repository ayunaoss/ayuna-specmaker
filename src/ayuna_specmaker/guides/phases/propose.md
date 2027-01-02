# Propose: decisions, build, changes to the design

**Goal:** a design complete enough that an engineer who was not in the room can build it without making
a single design decision. That is the bar the accredit phase will test against.

It produces sections 6 to 8 of the record on the full track, all eight on lite; an answered note
`changes/<id>/probes/U<n>-<slug>.md` for each unknown of class probe; and in `changes/<id>/contracts/`
drafts of interface files (OpenAPI, JSON Schema, proto, SQL DDL), as `<component>/<contract>.<ending>`.

## 1. Ingest

Read the record, `ledger.md`, `project.md`, the master pages this change touches (`design`,
`design <REQ-ID>`, `design --map`) and the code areas named in section 2.

On the **lite track** sections 1 to 5 are still empty. Fill Problem and section 2 first and have the user
confirm them (`guide impact`); goals and summary stay empty until then. Then a short version of the ideate conversation: goal, non-goals, the
chosen approach and the appetite (`set <id> appetite <sprints>`, default 1), in a few questions. Kind
`spike` follows `guide spikes` instead of steps 2 to 5; `design` and `build`: `guide building`.

Then propose a **section plan** to the user: which requirements and other blocks are added or changed (with
ID prefixes for new capabilities), which decisions are open, which contracts are needed, and the unknowns
you already see. Agree on it before writing anything.

**Unknowns first** (`guide unknowns`). Complete section 4 before the sections that depend on it: add what
the code and the section plan raise, and recommend a class for each. Settle the resolve and probe rows now:
an unknown settled before the approval costs an edit; one found after it costs an amendment and reopened
sprints. Prefer a probe to a spike whenever an agent can answer it in an hour. A spike is a change of its own
that comes first; this design waits as a draft.

## 2. Decisions (section 6)

Follow `guide choosing`: only what is new or changed, the first approach that fits, a security check for each
new dependency or service, and at least two options for a costly one. Settle decisions before the sections
that depend on them. The user decides.

## 3. Changes to the design (section 8)

Follow `guide page-format` and `guide requirements` exactly. Work through it in this order, pausing after each
group for the user's go-ahead (one question per message):

1. Structure → Data
2. Requirements, one capability at a time
3. Interfaces → Flows and errors
4. Cross-cutting → Technology and deployment → Key decisions

- Write and save one page at a time, so an interrupted session keeps its progress. In guided mode, ask
  "Approve the <page> changes?" after each: the signature copies it word for word.
- Requirements say *what*, never *how*, in present tense, describing the system **after** the change ("The
  system SHALL lock the account after 5 failed attempts"), never the change itself ("now locks"). Cover error,
  limit and permission behaviour, not just the happy path.
- A non-goal that users might expect gets a requirement or nothing, never a vague mention.
- Every decision the implementer would otherwise have to make is written down: names of new modules,
  schema fields and types, error codes, timeout values, config keys, library versions.
- Choose those names by `guide naming`. Record any repository rule that overrides it in `project.md` →
  Conventions.
- For deployment, configuration and pipeline work, the values **are** the design: write each one down, and
  what is left out on purpose ("no autoscaler"). The sprint may add nothing that is not written.
- A change with no behaviour change at all (pure refactor, tooling) runs `set <id> skip_specs true` and says why in section 5, in a line
  `No behaviour change: <reason>`, which the signer sees. Never invent a requirement to satisfy the checker.

## 4. Build (section 7)

- **Phases** must leave the system buildable and testable after each one. They become the backbone of the
  sprint plan.
- **File boundary** lists the exact repository files to create, modify or delete, never a folder. Use a glob
  only for generated output. The backlog is held to this list. A file that a sprint changes beside it is a
  deviation that the signer sees. A file that names dependencies can't be one: it must be in this list.
- **Contracts** declares each contract the change alters (`- lib-a/api: compatible`, or `breaking (D3)`).
- A field that truly does not apply says `N/A: <reason>`. Do not delete it.

## 5. Self-consistency pass

Before leaving the phase, check the whole record yourself:

- Section 3 has a row for every requirement, and every goal is served there (`guide challenge`).
- Section 2 names everything section 8 and the file boundary touch. If you had to add something, the user
  confirms it again.
- Nothing normative (SHALL or MUST behaviour) appears outside the requirements.
- Sections 6, 7 and 8 and the contracts agree on names, fields, error codes and limits.
- Nothing duplicates or contradicts a master page that this change does not modify.
- With components: every path of the file boundary lies in one (or section 8 adds one), and new capabilities
  name their owner.
- Every unverified choice is a row in Unknowns, and every probe is answered.
- List every place where section 6 or 8 decides differently from section 5, the master, an earlier decision or
  the ledger, and every new external interface or dependency. The user decides each one, and `Contradictions:`
  says how it was settled; never silently change either side to make them agree.

Fix what you find. Then run `check <id> design` and fix every error. Review the warnings with the user.

## 6. Close

Give the user the record's path and TL;DR. Is the design ready for review? On a yes, run
`phase <id> accredit`, then `next <id>`. Tell the user that fresh-context reviewers read it next, and that they
decide on the design and the plan together after that.

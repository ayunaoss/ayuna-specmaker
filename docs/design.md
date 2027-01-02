# Specmaker 1.1: design

> **TL;DR** Specmaker makes AI-assisted coding deterministic: what may be built,
> in what order, which checks must pass and who approved it. Version 1.0 keeps one
> current **master design** in `docs/design/`, with a decision record per change as
> evidence, and a signed record a third party can check. It adds impact analysis, a
> challenge to every requirement, ordered features and one settled approach. People
> learn less: one skill instead of seven, one `sign` command, seven settings
> instead of fourteen, one `init` for all four tools. The price is uv, a security
> gate, a roadmap when features depend on each other, and one breaking release
> (section 17). There is no upgrade tool: work in progress ends on 0.5.x, then the
> project starts fresh (Part B).

- Status: approved, 2026-12-28. Each stage needs its own approval
- Changed for 1.1 on 2027-01-01: D28 to D30. Words such as "1.0" in the rest tell what came with that release, and hold for 1.1 too
- "Today" and "as today" mean 0.5.0: tag `v0.5.0` plus commit `f75cdae`
- New here? Part C has the principles and the problem behind each decision
- "Probed" means tried in a throwaway model, not in specmaker's code

---

---

# Part A: Design

## 1. Purpose

**Make AI-assisted coding deterministic.** A model can write different code each
time. Specmaker fixes everything around the code:

| Fixed by the script or a signature | Still judgement |
|---|---|
| Which work comes next | How good an idea is, and its priority |
| What may be built: locked design and file boundary | How the code inside is written |
| What existing work a change may touch | What impact analysis finds by reading code |
| That registered questions are answered or accepted before approval | Which questions are worth asking |
| That every requirement names its goal and the simpler option checked | Whether that challenge was good |
| What counts as a passed check | What reviewers notice |
| When work must stop | Whether to go on: a person |
| Who approved exactly which content | Whether they read it well |

**Three rules:**

1. **Same state, same answer.** For the same files, Git history and approver
    list, `next`, `check` and `audit` answer the same. Only the hours limit and
    the end dates of approvers read the clock.
2. **If a script can check it, a script checks it.** Prompts keep judgement.
3. **One command per step,** because each tool call usually costs a model turn.

**The core that nothing may weaken** (test A17):

- C1. No product code before the design is reviewed and agreed.
- C2. Unknowns are written down and settled, never guessed.
- C3. Reviewers and verifiers start fresh, without the author's reasoning.
- C4. A person approves outside the agent, knowing exactly what is approved.
- C5. Code is compared with the design both ways: nothing missing, nothing extra.
- C6. Tests prove the behaviour, and each scenario traces to its test.
- C7. Repeated failure stops the agent and brings in a person.
- C8. Every design change is reviewed in depth, so that no requirement is
  weakened unnoticed (section 5.1).
- C9. The record shows who decided what, when and why. Once it is on a protected
  main branch, it can't be changed unseen.

**The five promises:**

| # | Promise | Basis |
|---|---|---|
| 1 | One command tells you what to do next, solo or in a team | `next`, `sign` |
| 2 | Design choices are settled, and unknowns listed, before coding | Impact analysis, challenge, one chosen approach, spikes, section-by-section confirmation, fresh reviewers, locked design |
| 3 | Every approval records who, what, when and why | Signatures. "Why" is in the decision records, ledger and reasons they cover |
| 4 | A third party can verify the approvals and the approved content without trusting you or the agent | `audit` with the auditor's own copy and approver list |
| 5 | Agents build only the approved design; any departure is fixed or accepted by a person | File boundary, two-way verifier, recorded test results confirmed by your CI |

**We never claim** "no hallucination", identical code, that an approver
understood, or that times, reviews and gate records are independent. Those come
from the developer's machine and are labelled **self-reported**.

## 2. Why 0.5.0 falls short

| Finding (all probed) | Effect |
|---|---|
| Code changed after the last sign-off passes `verify`, retro and archive | Unapproved code is archived as approved |
| `verify` passes while a sprint is unsigned | CI doesn't block it |
| A comment-only test file or a skipped test passes sign-off | Hollow evidence |
| A teammate's merge blocks sprint start and sign-off | Doesn't fit daily merging |
| A base commit lost in a rebase only warns, or says nothing before a sprint starts | A rebase can switch off a control |
| Two branches can use the same ADR number | Ambiguous decision log |
| Edits to the ledger, plan, accreditation, sprint file or sign-off time, and deleted design reviews, go unnoticed | "Why" isn't protected |
| `verify --base` reports approvals as deleted after an archive, or when the branch is behind main | Correct work can fail CI |

We go straight to 1.0. Until then the README lists these as known issues.

## 3. Decisions

### 3.1 Agreed

| ID | Decision |
|---|---|
| D1 | Lead promise: third-party audit |
| D2 | Lite has **one external sign-off**, at the end |
| D3 | Full signs the design and plan, then each sprint |
| D4 | SSH signatures by default, same for solo and team. No profiles |
| D5 | Merge and review rights belong to the Git host. No roles or owner field |
| D6 | A scenario is tested only when its tests ran and passed |
| D7 | Rebase, squash and teammates' merges are supported |
| D8 | One skill with `next`. If its trial fails, seven skills stay and `next` ships anyway |
| D9 | Any tool that reads `.agents/skills` should work; tested on OpenCode, Claude Code, Codex and Antigravity. A tool is added only when a real user needs it and the trial passes |
| D10 | Monorepo or single repository only. Replaced by D40 |
| D11 | Review depth is never cut to save approvals |
| D12 | Fresh concepts end in evaluated features, grouped into milestones (epics) |
| D13 | Enhancements start with impact analysis, then follow the same way |
| D14 | Dependencies come first: features, stories and tasks |
| D15 | Unknowns that need real work are settled in early spike features |
| D16 | Tool-heavy for mechanical work, prompts for judgement |
| D17 | Many small, related files instead of big scripts or prompts. Brevity |
| D18 | Every design change gets an in-depth review, so that requirements don't get weakened |
| D19 | Every requirement is challenged in ideate and propose: is it needed, and does something simpler or existing already do it? |
| D20 | One approach is chosen once and kept: complete, through its security check, standard SDKs and tools first |
| D21 | A new decision never removes an earlier one unless the two contradict. Contradictions are called out early |
| D22 | One master design in `docs/design/` always shows the current, built design. One decision record per change is its evidence (3.6). Since 1.1 it shows the signed design: D37 |
| D23 | `docs/design/` is complete on its own. If `specmaker/` is deleted, a new installation continues from it as an existing solution |
| D24 | Python 3.12 with uv, and standard libraries where they make our code simpler (11.4, 11.5) |
| D25 | Zensical shows the design as a website. For projects that want it, until D28 |
| D26 | No migration tool. Few projects use 0.5.x, so they finish their work on it and start fresh on 1.0 (Part B) |
| D27 | `update` and `uninstall` stand beside `init`, so the project's files are managed with specmaker's own commands. The program itself stays with uv (11.4) |
| D28 | Each component has a folder in `docs/design/`, and every capability lies in one. A project has at least one component. `docs/` is one website, with `docs/index.md` as its landing page (3.6). Replaces `components.md`, `areas/` and the optional website |
| D29 | Shared paths and the gates of components are settings in `project.md`. They are about the repository and not the design. As in 1.0, they are edited in a pull request of their own, and a spike can't edit them (8.5) |
| D30 | `update` moves a project from 1.0 to 1.1. One signature confirms the move, and no approved text is written anew (11.4) |
| D31 | Recommend the software with the best record of known weaknesses (CVEs) that is well maintained, and prefer a permissive licence; the same for specmaker's own packages (4.6, 11.5) |
| D32 | A component can depend on any kind of component. `Depends on` and `Uses` together decide the order, and a cycle through them is refused (4.7) |
| D33 | The design of each component has a revision number, which the script counts from signed statements (4.7) |
| D34 | The rework table in section 2 names every place that a changed design could make wrong, before anyone signs it (4.7) |
| D35 | A component is built only when everything it needs, through the whole chain, is complete and up to date with its latest signed design, rework included (4.7) |
| D36 | A signed sprint runs again also when a decision, a block or a contract that its stories name changes, or a story that they depend on (8.2) |
| D37 | The signature on a design writes it into `docs/design/`, where each part says whether it is built. Changes D22: the master shows the latest signed design, no longer only the built one (3.7) |
| D38 | Designing and building can be separate changes, of kind `design` and `build`. `code` still does both (4.8) |
| D39 | Components and the places where they are built are many-to-many. `docs/design/implementations.md` says so when a component isn't simply one folder (4.9) |
| D40 | The design and its implementations can share one repository or lie in independent ones, and both can be mixed. The rules are the same (4.10). Replaces D10 |
| D41 | A review of a design has three rounds, and the script refuses a fourth unless the user decides on it. In a re-review only an earlier finding or a defect of the last edit can block; what is found late goes to the user as a list (5.1) |
| D42 | A Blocker or Major names what it breaks, by a name that the script can find. One that doesn't goes back to its reviewer once. What is unclear after that is for the user (D49) |
| D43 | The agent makes the fixes that change nothing the design promises, and shows them together before the approval. The user decides on every other fix, in one list (5.1) |
| D44 | `gates` counts a failed verification by itself, so three always stop the sprint. A later verifier also gets the findings of the earlier one (5.2) |
| D45 | Nobody is asked about rework where nothing is built yet. The script signs that such a place is built to the new design, so a repository that holds only the design works without extra steps (4.7) |
| D46 | The check of a pull request is one shell script that the command prints (`guide ci`). It works on any Git host, and no file of ours belongs to one host (8.5, 10) |
| D47 | Every project records the URL of its repository, and the design project those of all that build something. They are mandatory in all three setups: design only, one repository, several. `none yet` is allowed for a repository that doesn't exist, never for the design project of a linked one (4.10) |
| D48 | The script notes what each finished report says, and refuses to go on when a report was edited, deleted or made anew with fewer findings (5.1) |
| D49 | An open Major stops the design, as a Blocker does. It is fixed and reviewed again, or the user leaves it. So does a finding that stays unclear after its correction: the user decides. Changes D42 (5.1) |
| D50 | A report proves that somebody looked: isolation, a reason for every mark, a row for each scenario and each part of the design with a place in the code that exists (5.1, 5.2) |
| D51 | What can be built is decided by the files that change, not only by what the plan says, and the order holds inside one change too (4.7) |
| D52 | Open ends in a design are refused: words that leave a choice to the builder, an assumption without a tripwire, an answer without its source, a decision made by an agent (4.5, 4.6) |
| D53 | A failed test fails its gate, whatever the exit code (7) |
| D54 | A `docs` change says that something is built, so each of its requirements names the line of code that does it (4.8) |
| D55 | Codes stay where they are short names of things in the text: `AUTH-01.2`, `S1`, `D1`, `L-002`. Names of changes, paths and fingerprints get none (11.5) |
| D56 | `Needs` in the roadmap names every feature that the components of a change wait for; a `design` change can be finished on signed designs, and only building waits (4.4) |

### 3.2 Contradictions, settled on 2026-12-28

Earlier decisions stay unless a later one contradicts them.

| ID | Contradiction | Settled |
|---|---|---|
| X1 | "Reviewers only report defects" / "challenge every requirement" | An unneeded, repeated or replaceable requirement counts as a defect. Other design ideas still don't (4.3) |
| X2 | "Keep earlier decisions" / "redundant features are bad design" | Merged only where two mechanisms did the same job. A spike uses the lite track instead of a third one. A multi-feature idea is a change instead of a special folder. Plan and appetite are signed through `ask design`. One `--accept` option replaces four |
| X3 | "Keep earlier decisions" / the other cuts recommended on 2026-12-28 | Withdrawn. Working on main, wording-only fixes, the signature after three amendments, confirming impact again, the risk column and the audit lists all stay |
| X4 | Two fixed reviewers on lite (N10) / "passes security audit" | A new third-party dependency or service adds the `security` reviewer, also on lite, but never on a spike (4.6) |
| X5 | A person may accept gaps (N18) / "passes security audit" | A failing security gate can't be accepted. A project without one can accept that gap by name (4.6) |
| X6 | Decisions compare at least two options, as today / "avoid looping through ways" | A lasting decision compares them once, in a fixed order. Then the search is over (4.6) |
| X7 | "No requirement is weakened" (D18) / a challenge may drop requirements | Free to drop before the first agreement or signature: the user's recorded decision is enough. After that a person accepts it by name (5.1) |
| X8 | One reviewer per spike and a recorded "ok" per idea / the merges in X2 | A spike keeps **one** reviewer, so personal projects stay light. An idea with several features takes one signature |
| X9 | HLD, LLD, specs, ADRs and system map (D3, N11, N15) / one master design with records alone (D22) | The record replaces them (3.6). Ideate and propose stay as steps, in the same order, with the same reviews and signatures |
| X10 | "No packages, plain `python3`" / standard libraries and uv (D24) | The script needs its own environment, so everyone, agents too, runs the installed `specmaker`. The project holds no script. Still no network calls by specmaker |
| X11 | Several ways to install (`npx skills`, three plugins, `install.sh`) / one simple setup | Only `init` remains. Several copies led to old versions being loaded. `install.sh --explicit-only`, a skill that loads only when it is named, ends without a successor |
| X12 | Python 3.8 or newer / Python 3.12 | 3.12. uv fetches it where it is missing |
| X13 | "Living specs, ADRs and `system.md` don't change on migration" / D22, D26 | They stay as they are in Git history. The first 1.0 `docs` changes write the master from them, word for word where the requirement still holds |
| X14 | "An archived change satisfies `Needs`" / changes can now be dropped | A dropped one never does. Dropping something signed or agreed takes a signature |
| X15 | "Unfinished changes can be moved; archived approvals stay verifiable" (X3) / D26 | Finish or drop them on 0.5.x. The tag and 0.5.x verify old approvals |
| X16 | "A library that doesn't remove more code than it adds is left out" / a Markdown reader that follows the standard | `markdown-it-py` is the one exception: it saves no code, but our own reading of code blocks and comments was wrong in several cases, and every check depends on it. Since 1.1 it also reads headings, tables and lists |
| X17 | "Code changed after sign-off blocks retro and archive" (A4) / teammates' commits on main aren't yours | A4 stays. When the work moved between a branch and main, Git can't say whose a later unsigned change is. Then a sprint start, retro and archive stop and list all of them, and a person says once that they are fine (8.1). One limit: on a new branch, cut after the sprint was merged, later commits on main aren't the sprint's and stop nothing; `audit` lists them (A16) |

Also accepted, because they change something agreed or told earlier:

| ID | Decision | What you give up |
|---|---|---|
| N7 | **Changes an earlier definition:** lite also covers a *small new* capability, as today, not only existing ones. Otherwise the first small change in every unspecified area needs the full track | Slightly more on the lite path. All other limits stay |
| N13 | An idea with several features is a change whose result is the signed roadmap | One signature per such idea |
| N14 | Since 1.1: a design can be signed when the designs it needs are signed and its spikes answered. It is built only when all of that is archived on main (4.7). Before, signing waited too | A design may rely on one that turns out wrong; the rework table then names it |
| N15 | A spike is a lite change with a short record, and always one reviewer. Spike stories inside features go away | One signature per spike |
| N20 | Three of your five points are worded more carefully in section 1. "Clear about **every** design choice" becomes "design choices are settled and unknowns listed"; "the **entire solution**" becomes "the approvals and the approved content"; "least or no hallucination" becomes "only the approved design; departures are fixed or accepted" | The bolder claims, which an auditor could disprove |

### 3.3 Proposals

Approved on 2026-12-28, with this version of the design.

**Look closely at these:**

| ID | Proposal | What you give up |
|---|---|---|
| N15a | A spike starts building on an agreement the agent recorded, as on lite | An approval outside the agent before a spike starts |
| N17 | Git is required. Working on main stays possible (X3), but one change at a time, from design signature to archive | Use without Git; parallel work on main |
| N21 | `project.md` names a `security` gate that runs the scanners the project already trusts, at every sprint sign-off of product code | Setup, and stops for newly published weaknesses |
| N9 | In CI, code outside any change is reported, not failed, **unless it touches files of an open approved change**. One pull request builds one change | Code of any size outside a change passes CI. The audit lists it (section 10). An urgent fix to a file of an open change needs a change of its own |
| N12 | Nothing started on 0.5.x continues on 1.0 (D26) | Every open change is finished or dropped first |
| N18 | A person may accept a missing or skipped test by name, also when there is no results file at all | Such scenarios are signed without test proof. The report lists them |

**These carry out what is agreed:**

| ID | Proposal | What you give up |
|---|---|---|
| N1 | The agent prepares each approval with `ask`; the person runs one command, `sign`, instead of up to nine | People confirm options and reasons the agent drafted. The report says so |
| N2 | Full takes the design and plan in one signature | A rejected design means redoing the plan |
| N3 | Changes are measured from the last signature that covered code. Early code still **stops** the sprint; the person reverts or accepts it, and the next statement records it | The separate signature for accepting early code |
| N4 | A signed sprint is reopened when its code changes, also by a teammate's merge | A new sign-off for a late fix |
| N5 | A verifier's PASS counts only for the exact code it read | A rerun after late fixes |
| N6 | `terminal` and `chat` become `unsigned`, for trials. `audit` fails it. As today, a change keeps its mode and loosening needs a signature | Teams on those modes must set up a key |
| N8 | No "conditional" verdict: a condition becomes a story in the plan being signed. Docs-only is signed once, on either track | |
| N10 | Eight settings are fixed or removed (12.2) | Tuning, including stricter limits. A stronger review can still be chosen per change |
| N11 | Replaced by X9: decisions are named `<change-id>/D<n>` | Project-wide sequential numbers |
| N19 | An amendment runs **all** reviewers again on the whole design | More tokens per amendment |

N16 is now part of D16.

### 3.4 Dropped ideas

Profiles; typed names; author-is-not-approver checks; owner field; one reviewer
for lite; a fingerprint of every project file; tokens in the report; a separate
`explore` command; onboarding; config file; custom workflows; shared stores; bulk
archive; a 0.5.1 release; refusing rows that aren't in the best order; an idea
folder with its own ledger and agreements; a third track for spikes; scripts that
call a model, fix designs or code, or score text.

### 3.5 Test for later additions

It fixes a failure we saw or supports a promise; nothing the team already has
does it; it can be tested on every release; and it is worth the learning.

### 3.6 Master design and decision records

There are only two kinds of design document. HLD, LLD, `impact.md`, `spike.md`,
`answer.md`, delta specs and separate ADR files no longer exist.

```text
docs/design/              the solution: what most people read
  index.md                master: purpose, structure, technology, key decisions
  implementations.md      where components are built, when that isn't one folder each (4.9)
  roadmap.md              milestones and features in their order, if there are several (4.4)
  <component>/            everything about one component
    index.md              what it is, where its code is, what it needs
    <capability>.md       one page per capability, e.g. notes-api/identity/session.md
    contracts/            signed interface files, if any
  decisions/<change>.md   one record per change
docs/index.md             the landing page of the website; its text belongs to the project
zensical.toml             the settings of the website
specmaker/                the work and the proof: plans, reviews, ledger, approvals
```

| | Master (all files outside `decisions/`, but not the roadmap) | Record |
|---|---|---|
| Answers | What is the design now? | Why, who, when, and what exactly was decided? |
| Shows | The latest signed design, and whether it is built (3.7) | One change, from draft to built |
| Written by | The script, when a design is signed | The agent with the user; the header by the script |
| If they differ | It is current | It is history |

**`docs/design/` is complete on its own** (test A22). It never links to a file
outside itself, and names code files as plain text. The master states each key
decision with its reason in a sentence; the record holds the full evidence. If
`specmaker/` is deleted, people lose the plans and the proof, not the solution.

**The master is made of blocks:** each `###` heading with its text, in groups under
`##` headings. The groups and their order are fixed; a new block goes last in its
group, and a new requirement after the last one.

| File | Groups | Blocks |
|---|---|---|
| `index.md` | Overview; Structure; Cross-cutting; Technology and deployment; Key decisions; Not covered yet | Any number per group, e.g. one per key decision or per uncovered area |
| `implementations.md` | Implementations | One block for each place that builds components (4.9). The script keeps a table of them at the end |
| `<component>/index.md` | Component; Overview; Structure | One block `Component: <name>`, in today's format; any number in the others |
| `<component>/<capability>.md` | Overview; Requirements; Data; Interfaces; Flows and errors | Purpose; one per requirement with its scenarios, in today's format; any number in the others |

A new master has one uncovered block, "Everything else". On an existing codebase
`docs` and `code` changes add components and their capabilities, and in the end remove it. The consistency
reviewer checks these blocks, so nobody trusts the master too far.

A heading is used once per page. The script keeps a list at the end of two pages: in `index.md` a table of the
components with what each needs, its signed and its built revision, in build order, and in `<component>/index.md` the links to its other pages.

**Every capability belongs to a component** (D28): the one whose folder holds its page. Its full name is the path, such as
`app-b/import`, so two components can have a capability of the same name. The first change that adds a
capability also describes its component. A project that is one program has one component with `Path: .`. The names `areas`,
`decisions`, `implementations`, `index` and `roadmap` are taken.

**A record has eight sections.** `check` refuses an empty one; `none`, with a
reason, is an answer.

| Section | Step | Holds |
|---|---|---|
| 1. Why | Ideate, the problem first | TL;DR, problem, users, goals, non-goals, success measures, constraints, assumptions |
| 2. Impact | Ideate, right after the problem | Section 4.2 |
| 3. Challenge | Both | The table of 4.3; `Contradictions:` |
| 4. Unknowns and risks | Both | Unknowns with ID, what they affect, class, and answer or tripwire; risks with likelihood, impact, mitigation and owner |
| 5. Approach | Ideate | The solution in plain words, a diagram, alternatives and why they lost, and what is already settled for propose |
| 6. Decisions | Propose | D1, D2...: what, why, who decided, consequences, what it supersedes. Costly ones compare options; smaller alternatives get a line. `New dependencies or services:`, `Touches login...:` |
| 7. Build | Propose | Test strategy, migration and rollout with rollback, phases, file boundary, contract declarations such as `app-b/http: breaking (D3)` |
| 8. Changes to the design | Propose | The exact new text for the master |

- **Order is enforced.** Until the impact is confirmed (4.2), only the problem in
  section 1 and section 2 may have content. Sections 6 to 8 stay empty until
  ideate is finished for the first time. On lite, propose fills all eight, impact
  first. When a change **returns** to ideate, or moves from lite to full, its text
  stays and is reviewed again.
- **On lite the record stays short:** section 1 holds problem, goal and non-goals;
  section 5 the approach in a sentence or two; the other fields only where they
  apply. No diagram, users or success measures are asked for.
- **By kind:** `docs` fills 1 to 4, 6 and 8, with only `Contradictions:` in
  section 3; `roadmap` 1 to 5; `spike` 1 to 4 plus Experiment and Answer (4.5); `design` all eight, where section 7 has only migration and
  contracts. A `build` change has no record, but a build file (4.8).
- **Section 8 is the only source of the master.** It comes last, and everything
  after its heading belongs to it. Under `## Page: <file>` and the group name it
  lists blocks, each marked `Change: added`, `modified` or `removed`. A modified
  one gives the full new text; a removed one gives reason and migration, as today.
- **On full, section 8 answers six topics:** structure, data, interfaces, flows
  and errors, cross-cutting, technology and deployment. Each has a block or
  `N/A: <reason>`. Lite answers structure and interfaces, as today, and
  any topic it changes: a new field, service or dependency needs its block on every
  track.
- **Blocks contain no relative links,** because they are read in two places. They
  name pages, IDs and decisions instead.
- **A costly decision also adds or changes a Key decisions block** in section 8.
  `check` refuses it otherwise.
- **References** to a decision read `add-export/D2`. No numbers can collide.
- **The header is written only by the script,** as a visible table; everything
  below it is what people sign. It shows names, never e-mail addresses, because
  the pages may be published. `audit` builds it again and compares:

  | Field | Comes from |
  |---|---|
  | Epic, feature, kind | The latest statement (6.3); before that, `change.json` |
  | Approved or agreed by, and when | Statements. `sign` writes the display name from `approvers add --name` into them and refuses without one. On lite before the end, the `AGREED` ledger entry |
  | Superseded decisions | Section 6 of later records that are Built or Settled |
  | Reason for a drop or an amendment | The statement; where none is needed, the ledger |
  | Status | The table below |

  | Status | When |
  |---|---|
  | Draft | From `new`, and again after an amendment, as "Draft, amended" |
  | Agreed / Approved | After `--agreed` / after the design signature |
  | Built, or Settled for `docs`, `design`, `roadmap` and `spike` | The change is in the archive folder, whose name has the date |
  | Dropped | A drop statement or, for old records after starting again, a ledger entry. It comes before Built |
- Draft interface files (`.proto`, OpenAPI) are in the change folder, as `contracts/<component>/<contract>.<ending>`
  or a folder of that name, and are signed with the record. The signature puts them into
  `docs/design/<component>/contracts/`. They must belong to a contract that the component has. Replacing one counts as altering
  the contract, so section 7 declares it. The built files live in the code, and the block of the component names them.

**The signature on a design updates the master** (3.7); on lite, that is the one signature. One rule covers requirements,
components and all other text:

1. A block to be modified or removed must still be the one the design was based
    on; otherwise it refuses, as today.
2. It adds, replaces or removes exactly the blocks in section 8, and ends each
    added or modified one with "Signed, and not built yet:" or "Last changed by", and a link to the record. That
    line belongs to the script: it is replaced, never repeated, and left out of
    every copy, fingerprint and comparison.
3. It checks the result: every approved block is there word for word, everything
    else is unchanged except the script's own lines and page list, no link is broken,
    and no ID in the master and no heading on a page appears twice.

**Two changes in parallel:** they conflict in Git only where both wrote the same lines. In a line or list of the script, take
either side, and `update` writes all of them again. Where both changed the same block, the second one takes the
other's text in with `amend`, and is signed again.

**An accepted departure is shown in the master.** When a person accepts a finding
that departs from section 8, the verifier's report names the block, and archive ends
that block with "Known difference: ...", a line of the script like "Last changed
by". One without a block goes under "Not covered yet". Each verifier also
gets the departures accepted in earlier sprints and marks each `open` or `resolved`;
archive writes those still open. A later change that touches the block or its code
says `resolved` or `stays` for each line in section 2, and its verifier checks that. So the master never claims
what the code doesn't do.

No AI rewrites approved text. IDs of removed requirements are never used again;
the script finds them in the records. For IDs removed on 0.5.x, see section 20.

**Dropping a change:** `archive <id> --dropped "<reason>"` frees the roadmap row. If its design was signed, the drop
puts the earlier text back (3.7). It refuses while any file differs from what it
would be without the change; teammates' edits don't count. The drop statement covers
the reverted files as `code`, so merged sprints are undone in the same pull request
with one signature; the gates run first. Where a teammate changed the same lines, the
person accepts the file: `--accept unchanged:<file>`. A draft never signed or agreed is deleted after the user says so.
**Anything signed or agreed first needs `ask <id> drop` and `sign`,** except old
records after starting again (below); its record
stays, marked Dropped. A dropped change never satisfies `Needs`.

**A change ID is used once.** `new` refuses one that has a record.
`new <id> --again` starts a dropped feature again as `<id>-2`. The roadmap row keeps
its name; its state, its limits and every `Needs` on it follow the newest attempt.

**Starting again without `specmaker/`:** `init` finds `docs/design/`, keeps it and
creates a new, empty workspace. If the folder holds files in another format,
it stops and lists them. Work goes on as enhancements (4.1), based on the
master. It writes the
names and fingerprints of the records it finds, already on main, to a list in the
workspace: these are history, and `audit` says that their approvals can't be
checked here, and that Git history may still hold them. Records that were never
built are listed; the user drops them, which needs no change folder or code check
here, or starts them with `--again`, which marks the old record Dropped. Both are noted
in the list. Stack, rules and gates are asked for again,
with the master as the starting proposal. `init` never overwrites a file it didn't
create. In CI, the pull request that deletes `specmaker/` fails on purpose, because
it removes the proof; an administrator has to merge it knowingly.

**The list of old records** is written once, by `init` when starting again. Each entry holds
the status and a fingerprint of the text; later only a drop note can be added to an
entry. CI checks that every entry was on main before.
Superseded decisions are left out of the fingerprint, because `audit` rebuilds them.

**As a website:** `docs/` is a complete website for [Zensical](https://zensical.org). `init` writes `zensical.toml`
and a short `docs/index.md`, and `uvx zensical@<version> serve` shows it. No check or signature needs
it, because the pages are plain Markdown.

- **`docs/design/` is specmaker's, and the rest of `docs/` is the project's.** In `docs/index.md` and in `nav` of
  `zensical.toml` the script keeps only the lines between two comments, `specmaker:start` and `specmaker:end`: the
  table of components, and the navigation. Everything around them is the project's own, needs no
  signature, and is never changed.
- The navigation follows the build order, because Zensical's own order is by name.
- A file that is there already: `init` shows what it would add, and asks.
- `sign` and `archive` write the marked lines again, and `audit` lists them when they don't match the design.

The version of Zensical is fixed and gets the security check of 4.6 at each specmaker release. Google Fonts are off,
and nothing is published. Tried with 0.1.8, which is a beta:

| Found | Rule |
|---|---|
| A link leaving `docs/` breaks without a warning | `check` tests the links of the design itself |
| Header fields it doesn't know aren't shown | The header is a visible table |
| Lists nested by two spaces become flat | Templates use four |
| Diagrams load a script from unpkg.com in the browser | Stated in the guide. Templates use only diagram types that it supports |

**Where today's fields go:**

| Today | 1.0 |
|---|---|
| HLD 1 to 6; LLD 1 | 1 |
| HLD 7, 8, 10 | 5; propose turns settled points into decisions |
| HLD 9; LLD 13, 14 | 4 |
| LLD 8; ADR context, drivers, options, decision, consequences | 6 |
| LLD 2 to 7: architecture, data, interfaces, behaviour, cross-cutting, technology | 8, one answer per topic |
| LLD 9 to 12: tests, rollout, phases, file boundary; contract declarations of LLD 4 | 7 |
| LLD 15, traceability | 3; the capability is the page in 8 |
| Delta specs, system delta | 8; shared paths went there in 1.0, and into `project.md` in 1.1 (D29) |
| TL;DR and word limits of HLD and LLD | One TL;DR; limits per section in the template |
| Probe notes | Unchanged, in the change folder, signed with the record |
| ADR status | Header; a rejected option stays under its decision; "deprecated" becomes superseded or removed |
| Dates, deciders | Header; "who decided" in 6 |
| Author of HLD and LLD | Dropped: Git knows it |

### 3.7 The signed design is shown at once

"Up to date with the latest signed design" needs one place where that design is. So the master changes when a design is
signed, not when its change is archived.

- **`sign` writes it,** and checks it as 3.6 says, before it asks for the key. If anything would be wrong, nothing is signed or written.
  An interrupted `sign` puts the files back.
- **Each block says whether it is built.** Its last line is "Signed, and not built yet:" or "Last changed by", with a link to the record.
  A component's page says it under the title, and the table in `index.md` and on the landing page has the columns Signed and Built:

  ```markdown
  Signed: r3. Built: r2. Rework: open, from [add-sso](../decisions/add-sso.md).
  ```

  These lines are worked out from signed statements. They belong to the script, and no fingerprint or comparison includes them.
- **The text from before is kept** in `replaced.json` in the change folder, and the statement covers that file. The checks of a
  running change compare with it, so an amended design is compared with the same starting point as the first one.
- **`archive` changes only the state:** the lines above, accepted known differences, and the record's header.
- **`ask <id> drop` puts the earlier text back.** It lists what goes back and what was designed on top of it, and refuses when a later
  design changed the same text.
- **After a merge** the script's lines can be out of date, because each branch knew only its own statements. `audit` lists them, and
  `update` writes them again.
- **`audit` repeats it** from the master on main and the signed designs, and any other difference fails (8.5, rule 5).

Because the master now changes earlier, two branches that change the same block meet earlier too.

## 4. From idea to one settled design

### 4.1 Two ways in

**First: is a change wanted at all?** A request to review, check or explain gets
one findings report, and the work stops there. No change or roadmap row is
created until the user picks findings to act on.

```mermaid
flowchart LR
  W{Change wanted?} -->|no| RP[One findings report,<br/>then stop]
  W -->|yes| Q{Changes something<br/>that exists?}
  Q -->|no| N[Fresh concept:<br/>explore the idea]
  Q -->|yes| E[Enhancement:<br/>impact analysis FIRST]
  E --> E2[Explore the request]
  N --> F[List features<br/>and unknowns]
  E2 --> F
  F --> CH[Challenge<br/>each one]
  CH --> O[Spikes and<br/>dependencies first]
  O --> C[One change per feature]
```

A **milestone** is the epic and a **feature** is one change, as today. Fixes and
refactoring are enhancements. Tiny work without a behaviour change skips
specmaker.

Work starts in a change, as today: `new <id>`, then ideate (full) or propose
(lite). A user may also just talk first.

**A change has a kind,** set by `new --kind` or, before it is agreed or approved,
`set <id> kind`:

| Kind | Result | Differs from a normal change |
|---|---|---|
| `code` (default) | Working code | |
| `docs` | Design of existing code, as today's `docs_only` | No sprint |
| `design` | A signed design that is built later (4.8) | No plan and no sprint |
| `build` | Code for signed designs (4.8) | A build file instead of a record. No challenger, and no impact to confirm |
| `roadmap` | Ordered features for one idea | Record sections 1 to 5 and `roadmap.md`. It stays in ideate until signed |
| `spike` | An answer (4.5) | Lite track. A short record; one reviewer |

**When one idea turns out to be several features,** the change becomes
`roadmap`. If it had moved on, it returns to ideate, and drafts of sections 6 to 8
are set aside for the features to use. The features go into `roadmap.md`, one fresh
reviewer challenges them
(4.3) and looks for contradictions (4.2), missing or wrong dependencies,
overlaps, uncovered goals and
milestones that give nothing usable on their own. It has no other
reviewer, preset or accreditation record. `ask <id> design` runs from ideate and
`sign` shows the features, their order and the **total number of sprints**. A
rejection stays in ideate; an approval leads to `archive`. Then `new <feature>`
starts each one. Section 1 of its record restates what it relies on, and
`new` copies the `kept` entries (4.3) of the roadmap change into its ledger.

**The roadmap changes only by signature:** a `roadmap` change for any rows whose
feature hasn't started, a feature's own signature for its own row, a spike's for
the rows its answer changes. If that touches a feature in progress, its design
is signed again. So:

- `new <feature>` refuses an existing row that no statement covers. A change
  without a row adds its own, and its own signature covers it.
- `ask design` refuses more sprints than the feature's row says. Raising the row
  is allowed; `sign` then shows the old and new figure, and the old and new total.
- A roadmap edit is a design change: a goal, feature or need removed or lowered
  is listed as in 5.1.

### 4.2 Impact analysis

`impact` lists what the script knows. The agent reads the code for the rest and
marks which is which. **The analysis comes first, and the script holds to it:**
`impact <id> --confirm "<the user's words>"` records that the user confirmed
section 2 of the record, or that nothing existing is touched. The **first**
confirmation is refused if more than the problem and section 2 has content; the
error says to
move the draft aside, confirm the impact, then write the design. It holds only for
the content confirmed: if design work shows that more is touched, section 2 is
extended and confirmed again. That includes the rework table (4.7). Without a valid confirmation, `check` refuses those
sections, and `phase <id> propose` refuses.

| Question | Source |
|---|---|
| Which requirements and scenarios change, and which one is broken now? | Master: the pages of the capabilities |
| Which components, contracts and files are affected? | Master: structure and components; tests, code |
| What must keep working? | Named scenarios, or named existing tests |
| Who or what needs a migration or notice? | Code and the user |
| Which decisions, open changes and planned features does it touch, and **does it contradict any**? | Master, records, workspace |
| What behaves today but isn't in the master? | "Not covered yet", code; listed as unknowns |

**Enforced by content, not by a label:** `check` fails if the design modifies or
removes a requirement, changes a contract, or changes or deletes an existing
file, and section 2 doesn't cover it. Existing means on main when the design is
signed or agreed, except files this change created. A small lite
change may need only a few lines.

**Contradictions are called out early.** When a request, an answer or a design
contradicts the master, an accepted decision or an earlier decision in the ledger, the
agent names both sides and asks before it goes on. An earlier decision is never
dropped just to make room. Every record has a line `Contradictions:`,
where `none` is an answer and `check` refuses a blank. The consistency reviewer
looks for unnamed ones, and `sign` shows how each was settled.

**Regression checks:** what must keep working must pass at every sign-off. A
broken scenario must pass from the story marked `**Repairs**: <scenario>`. If an
important behaviour has no test, writing one is the first task.

### 4.3 Challenging every requirement

People and agents defend their own ideas. So everything asked for must earn its
place, in both stages: each goal, feature and capability in ideate, each
requirement in propose.

**The author answers, in one table,** section 3 of the record: goals, features and
capabilities in ideate, requirements in propose. `check` refuses blanks.

| Requirement | Goal | Without it | Simpler or existing option checked | Outcome, with the reason if kept against a challenge |
|---|---|---|---|---|
| EXP-02 | Monthly report | Finance copies by hand | The database's own CSV export: fits | Reuse |
| EXP-04 | None | Nothing breaks | - | Dropped |

"None found" says where was looked. For an existing product that includes its own
master design: extending what is there comes before adding something beside it.

**Then someone who didn't write it argues against it:**

| Stage | Who |
|---|---|
| Ideate, for `code` on full and for `roadmap` | One fresh reviewer, the **challenger**. This is today's optional `yagni` lens, now always run |
| Propose, every track | The consistency reviewer, again after every edit. For a spike, its one reviewer |

- A challenge names a requirement that serves no goal, repeats another, or can be
  met by a **named** simpler or existing option. Taste isn't a finding. It is a
  Major at most, so the user can always turn it down. It names the goal or the rule
  that it is about, as every finding does (5.1).
- It can only remove, shrink, merge or reuse. It never adds.
- It never argues away security, data protection, error handling or regression
  checks of something that stays.
- The user's own ideas are challenged too, before the agent agrees with them.
- **The user decides.** What is kept against a challenge gets its reason in the
  ledger, as kind `kept`. Reviewers get those entries and don't raise them again
  without new evidence. What is dropped goes to
  the non-goals, so it doesn't come back.
- `docs` changes need no table, only `Contradictions:`, and only duplicates are reported: the code
  already does it.
- Once something is agreed or signed, removing it needs acceptance by name (5.1).

### 4.4 Evaluating and ordering

| Asked with the user, for what survives | Kept in |
|---|---|
| About how many sprints? More than three means split it | Roadmap |
| Priority: Must, Should or Could | Roadmap |
| What does it need, and **what exactly** does it use from it? | Roadmap |
| Risk: could an unknown change its shape? | Roadmap |
| Is any goal left without a feature? | Record |

```markdown
## Milestone: m1-import
- Goal: files can be imported and checked

| Feature | What it gives | Priority | Needs | Because | Risk | Sprints |
|---|---|---|---|---|---|---|
| spike-parser-limits | Spike: does the parser stream files over 1 GB? | Must | - | | High | 1 |
| file-import | Import a file | Must | spike-parser-limits | Decides how files are read | Low | 2 |
| import-report | Show what was imported | Should | file-import | Reports on its results | Low | 1 |
```

The script works out the order; people decide the inputs.

| Level | Order | Refused |
|---|---|---|
| Feature | By milestone, then needs, priority, higher risk, position | Unknown names, cycles, needing a later milestone or a lower priority |
| Story | Needs, then priority, then position in the Sprint Plan | No `Depends` line (`none` is an answer); cycles; planned before what it needs |
| Task | As listed | No `needs:` (`none` is an answer); needing a later task, or one in another story |

- **A design is signed (lite: agreed) only when the designs it needs are signed and not dropped, and its
  spikes are archived on main.** An answer replaces a guess. **It is built only when everything it
  needs is archived on main** (N14, 4.7).
- `sprint-start` also checks that the master blocks a design was based on haven't
  changed. Before 1.0 that showed only at archive.
- Risk is handled when planning: risky stories go into an early sprint.
- `check` warns when two stories change the same file without a stated order.
- **`Needs` agrees with `Depends on`** (D56). When a component that a change designs or builds waits for another feature's signed and
  unfinished work, through the whole chain, `check` refuses the design until `Needs` names that feature, directly or through another one. Only this way
  round: a feature can need another for its own reasons, such as a spike. A change without a row is only a warning, because the
  roadmap can't name it. What is signed after this design shows at `sprint-start` (4.7). Work that isn't signed yet can't be compared.
- `Needs` replaces `depends_on`, so a dependency needs a roadmap. A feature
  without dependencies needs a row only if the project has a roadmap; a lite
  change needs one only if it needs, or is needed by, another change.
- A wrong dependency is corrected, never overridden.

### 4.5 Unknowns and spikes

| Unknown | Settled |
|---|---|
| Docs, code or a person can answer | In the conversation |
| A quick experiment can answer | A probe before the design is signed, as today |
| Needs real work: how a library behaves in practice, infrastructure, load, a vendor | **An early spike feature** |
| Nobody can know yet | Assumption with a tripwire, shown again by `sign` |

A spike's only product is an answer. Features that depend on it list it under
`Needs`. It follows the lite steps, with these differences:

- **Its record** is one page: the question (section 1), impact, challenge and
  unknowns, then a section **Experiment** with what is tried; a limit in hours and
  money; the version to test; and a table of possible results, each with the
  roadmap rows it changes, or `none`. **One** fresh reviewer, `readiness`,
  checks that the experiment can answer the question, and does the challenge
  (4.3) and the search for contradictions (4.2). It also checks that no real
  secrets or data are used. No other reviewer is added, whatever the spike touches.
- **One fixed story.** The stop rule uses the spike's hours if they are lower
  than 6. The agent stops at the money limit; no script can see it.
- **No product code.** The experiment stays in the change folder. `ask` and
  `sign` refuse any changed file outside `specmaker/` and its own record, and no deviation can cover
  it; the error names the files and says to revert them or commit them after the
  spike. `phase <spike> sprint --agreed` refuses while such files are
  uncommitted. `gates` only prepares the verifier: no test evidence, no
  `security` gate.
  Real secrets and production data are forbidden.
- **The Answer section** is the only part that stays open after `--agreed`, and is
  required from `ask <spike> sprint 1`. It starts with `Result: <one of the listed, or unclear>`, then the
  evidence and how to repeat it. The verifier repeats the experiment where
  possible and checks that the evidence supports the answer.
- **If the answer changes features,** their rows are updated in the same change
  and signed with it. `ask <spike> sprint 1` refuses:
  - a row the result names that is still unchanged
  - after `unclear`, a dependent row without a new spike in `Needs`, a named
    assumption with a tripwire, or removal
  - changed rows the one reviewer hasn't marked as in 5.1; weaker ones need
    `--accept`

  A result may name a feature that has no row here yet. So **the answer is checked
  again on the feature's side:** `ask design` (lite: `phase <id> sprint --agreed`)
  shows the result of every spike the feature needs. After `unclear`, it refuses
  without a newer spike in `Needs` or a named assumption with a tripwire.

A design names the spike it relies on. `check` confirms it is archived; the
consistency reviewer compares the version.

- **Found while designing:** the spike goes first and the feature's design waits
  as a draft. `new <spike>` adds the spike's row, and the roadmap if there is
  none. The feature adds its own row or `Needs` with its next signature.
- **Found during a build:** the story stops and the person decides on a change
  request; a lite change is amended and moves to full. The waiting code stays
  committed, and the spike runs first. Its branch touches only its own row, unless
  the answer changes others. It is the only change that may run beside
  another: on its own branch from main or, when working on main, directly.
- If only something built can answer it, that part becomes an earlier feature.

### 4.6 One approach, chosen once

Agents lose time and trust by trying one way after another. Specmaker fixes the
approach in propose, and the build keeps to it.

1. **Conditions first:** the requirements it must meet, the constraints in
    `project.md`, and the security check below.
2. **Look in this order, and take the first that meets every condition:**
    what the project already uses; the standard library or platform; the official
    SDK or a widely used, maintained tool; own code. Building your own needs the
    reason each earlier step failed.
    **Where several tools would do, the safest one is recommended** (D31): no open known weakness in
    the version, then the better record over the years, then active maintenance. A permissive
    licence comes first. The agent looks this up on the day and never writes it from memory.
3. **Record it and stop looking.** Section 6 of the record names the choice and its exact
    version. A new or changed decision that is costly to reverse compares
    at least two real options there, once, as an ADR does today. For all other choices
    the order above replaces the two-option rule, and reviewers accept it.

Section 6 has a line `New dependencies or services:`, where `none` is an answer.
`check` refuses a blank and a listed one without this check:

| Security check of a new dependency or service | |
|---|---|
| Source | Official package, right name, maintained |
| Known weaknesses | None serious open in the chosen version; what the record looks like over the years |
| Maintenance | Date of the last release, and whether it is maintained. A date is required |
| Compared with | The alternatives and why they rank lower, or why there is none |
| Licence | Allowed by the project, and permissive (MIT, BSD, Apache-2.0 and the like). Any other is refused without "because ..." |
| Reach | What data, network and permissions it gets |
| Pinning | Exact version, in the lock file where there is one |

The agent records the evidence and its date in section 6. What it can't confirm is
an unknown (4.5), never a guess. A new third-party dependency or service
adds the `security` reviewer, on lite too. A spike that only tries one doesn't;
the feature that adopts it does. The line covers **direct** dependencies; the
`security` gate
covers the ones they bring in. The verifier compares it with the project's
manifests. One that isn't listed needs a change request, not a deviation.

**While building:** no second approach, no fallback and no parallel version that
the design doesn't name. If the choice doesn't work, the stop rule ends the
attempts (three failures or 6 hours). The person then decides on a change request
with the evidence, and the next option in the order is designed and reviewed.

**The built code is checked too.** `project.md` names a gate called `security`:
the project's own standard scanners for dependencies, secrets and code. It runs
in every sprint that builds product code, and a failure can't be accepted. A
tolerated weakness goes into the scanner's own ignore file, which the gate line
names: ``- security: `<command>` ignores `<file>` ``. `doctor` warns if none is
named. **`sign` and the report show every line added there,** and a person accepts
it by name. The verifier reports new suppressions inside the code. Without the
gate, `sign` shows "no security check" as a gap that a person accepts by name, and
`doctor` warns. Specmaker names no scanner and makes no
network call itself. A pass means the scanners found nothing, not that the code
is secure; the report says so.

### 4.7 Rework, and when a component can be built

**What orders the work.** Each component has the line `Depends on`, and `none` is an answer. `Depends on` names a component of any kind, and `Uses` a contract of one. Both say what has to
be there first. `Supports` counts for impact only. A cycle through `Depends on` and `Uses` is refused, because nothing in it could
be built first; the usual cure is a library with the shared contract.

**Revisions.** The design of a component is everything in its folder, without the lines of the script, and the blocks of
`index.md` under Cross-cutting, Technology and deployment, and Key decisions that apply to it. Such a block applies to all
components unless it ends with `Applies to: lib-a, app-b`. A block under Structure describes, so it concerns only components that it names in such a line. A signed design keeps a fingerprint for each component it
changes. The number is counted from the signed statements and isn't signed itself, because two branches could both take the next
one. A component that was there already begins with 1, and a wording-only fix keeps the number.

**The rework table** stands in section 2 of the record. `impact` prints its rows, and `check` refuses a design that lacks one:

| Row for | Implementation |
|---|---|
| A component whose folder or contract the design changes, and one that a changed block applies to | Its path, or one row for each named implementation (4.9) |
| Everything that depends on the first two, uses their contracts or supports them | Its path |
| A signed change in progress that works on one of these | `change <id>` |
| A component that this change builds and that has open rework from an earlier change | Its path |
| A signed story that stays as it is although a part it names changed (8.2) | `S2` |

A component that the change itself adds needs no row. **Where nothing of a component is built yet, nobody is asked:** there is no code that could
be wrong or that could show anything. The script answers such a row itself, as `rework` marked `unbuilt`, and the signature covers it. `sign` shows it as
"not built yet: ... it is built to this design". Signed statements decide what counts as not built: the component began with a signed design, only `design` changes touched it,
and no `build` change works on it in that place. The row isn't simply left out, because another repository may have built the component without having reported it.
There the same row is open rework. The first `build` change of the component takes in every design and every row that waits for it. Until then the map says what isn't
built, and doesn't speak of rework.

Every other row is answered with `rework`, or `not affected` with a place in the code that exists
(`code:<path>`; for a story a reason is enough). The consistency reviewer opens each of these places. Rework that changes
what a component offers is a change of its design, so section 8 has it and its dependents get rows too. The user confirms
section 2 before the design is written, and again when the table grows. `ask` and `sign` show the whole table, the new
revisions and the sprints that open again.

**Complete** means that nothing is open: no unfinished signed change alters the design of the component or has rework for it, and no
finished change left rework that no later one did or found unnecessary. Rework that the plan doesn't build stays open at
archive, which says so.

**Ready.** A change may build a component only when everything that it needs is complete, **through the whole chain**: an
application waits while a library two steps away has open rework, even if the one between is complete. What the same change
builds comes first in its plan: in an earlier sprint, or in a story that the later one names under `Depends`. The files that really changed count, also those
that no task names. This is checked at `ask <id> design`, `sprint-start`, `gates`, `ask <id> sprint` and `archive`, so a build stops at the next of these steps when something
it needs is changed meanwhile, and `next` says what it waits for. When another signed table says that this
change must follow, or the master text that its stories name has changed, it amends its design first. A change that only
works on the same component isn't outdated by that alone; otherwise two small changes of one application could never run side by side.

All of it comes from signed statements, those in the checkout and those on main. In a project with one component nothing waits, and
no step or signature is added.

### 4.8 Designing and building in separate changes

`code` designs and builds. To sign a whole milestone before anyone builds, or to let others build, split it:

| | `design` | `build` |
|---|---|---|
| Written in | The record | `build.md` in the change folder: a table of components, where each is built, revisions and designs, then test strategy, phases and file boundary |
| Decides | Everything | Nothing. If something is missing, a `design` change adds it |
| Reviewed by | The same reviewers as `code`, and the challenger on full | The same reviewers, for the plan. No challenger: nothing new is asked for |
| Signed | Once, without a plan | Full: the plan, then each sprint. Lite: once, at the end |
| After `archive` | Its components are signed and not complete | They are complete |

- `new --kind build` fills in the table with everything that waits. A row names **all** designs of a component that wait in that implementation, and its latest
  revision, so an implementation is never half built; whole rows may go to another change. `check`, `sprint-start` and each `ask`
  compare it with what is signed by then. What is out of date is corrected in the table, and the plan is signed again.
- One change at a time designs a component, or builds it in one implementation. A `code` change can't work on one whose design waits for its `build` change.
- **A milestone is designed before it is built:** the first sprint of a `build` change starts when every feature of its milestone, except spikes,
  has a signed design. So a later design doesn't change what was just built. `code` changes don't wait for that.
- A `design` change can't remove a component that is built in this repository, because its code would stay.
- **Nothing counts as built by mistake.** A change that designs and builds needs a story that changes a file of each component whose design it finishes. A
  story that builds a part of a design and changes nothing there is accepted by name. A `docs` change names the line of code for each requirement.
- The roadmap row belongs to the `design` change and shows `designed` until all of it is built. `Needs` counts it as done only then.
- A component that isn't built yet has no folder, so the checks of paths on disk leave it out.
- `set <id> kind` turns `code`, `docs` and `design` into each other. A `build` change stays one.

### 4.9 Implementations

An implementation is a place where components are built. Without more, each component has one, its `Path`. `docs/design/implementations.md` is
needed only when one component is built in several places, one place builds several, or a place builds only some requirements:

```markdown
### Implementation: setup-core

- Project: here
- Folders: `setup`
- Covers: deployment-setup: DEP-01, DEP-02
```

**Why blocks and not a table that people edit:** a block is changed through section 8, signed, dropped and audited like any other, and two
branches can add one each. The script writes the table `Who builds what` at the end of the page from them.

- **Project** is `here` and can be left out, or the name of another project (4.10).
- **Folders** belong to one implementation. Overlap with another, with a `Path` or with a shared path is refused.
- **Covers** names components, or some requirements of one. Each requirement needs at least one implementation. If two cover
  the same one, both must be finished. An unknown component or requirement is refused.
- A covered component has no `Path`, so that one place says where it is built. An implementation may have the name of a component only if it covers it.

**What belongs to an implementation, and what to a component:**

| | Belongs to |
|---|---|
| Design, revision, `Depends on`, `Uses`, contracts | The component. Its revision doesn't include `implementations.md` |
| A row of the rework table, a row of `build.md`, open work, gates | The component in one implementation; gates to the implementation alone |
| Complete | The component: in all its implementations |

- **Rework rows.** A changed requirement concerns the implementations that cover it, and every other block all of them. A place that is
  new for a component, or whose folders or requirements change, gets a row too. So does each place of a new component with two or more, in a `code` change.
- **Two components in one place.** The requirements and parts that a story names say which one it is about. If it names neither, it
  counts for both. So rework in one leaves the other complete.
- **Building.** Two `build` changes can build one component in different places at the same time. Each has to cover the requirements of its
  place. A part of the design loses the line "Signed, and not built yet" when all its places are finished.
- **Gates** stand in `project.md` under the name of the implementation. They run in its folder, or in the project's root when it has
  several. Under a covered component they are refused, because nobody could say where they run. A change in one place also runs
  the gates of the other places of the same component.
- **Statements** hold which named implementations a component had and which of them the plan changed, so a later edit of the page doesn't change
  what a signature meant.
- **Removing one** whose code is there takes a `code` change, which deletes its files. Work that was open there passes to the places that remain: their rows
  in the same change say whether it concerns them.
- With a page like this, a component's own page ends its line with `Not finished in: js.`
- **Contracts.** `- Contracts: lib-b/api: \`src/api.yaml\`` says that the code has the signed contract too. The two must be the same: a
  warning while building, an error in the last sprint. Line endings don't count. `(generated)` after the path means that the file is made from
  the contract, so the verifier compares. Several implementations may carry one contract. Each must cover the component of the contract or one that uses it.

### 4.10 Separate repositories

The **design project** has `docs/design/`. A **linked project** builds a part of it, and names both in `project.md`:

```markdown
## Projects

- Repository: https://git.example.com/acme/lib-repo.git
- Design project: system-design
- Design repository: https://git.example.com/acme/system-design.git
- This project: lib-repo
```

**URLs are mandatory** (D47). `Repository` stands in every project, also where design and code share one. The design project has a line for each project that
`implementations.md` names. Without them nobody could find the code of a design, and CI couldn't fetch the design. `init` and `update` ask a person; an agent never
guesses one. A URL with a password or token is refused. `none yet` stands for a repository that doesn't exist, and `next`, `status`, `ask` and `sign` keep saying so.

`init --design-project <name> --project <name>` writes that, and the names never change. A linked project has no design of its own, and its `docs/` is code.
One project can build several components, a component can be built in several projects, and some can be built in the design project (`here`).

**No network.** specmaker reads main of a checkout on this machine, as it was fetched last, and prints commit and date. People and CI fetch.

| Step | Command | What it checks |
|---|---|---|
| The design goes out | `design --from <checkout>`, in the linked project | It is the design project, the same repository as before, and every signature holds |
| The code comes back | `complete --from <checkout>`, in the design project | The signers are approvers here, the code on main is the signed one, the design that it was built to is ours, and nothing signed is left to build there |

- **The copy** is `specmaker/design/`: the pages of the components that are built here and of all they need, with the signed statements behind them. `copy.json` has
  the commit and a fingerprint of every file. It is written as a whole, never merged. `design --lint`, `sprint-start`, `audit` and `doctor` refuse an edit in it. Someone who alters
  `copy.json` too is found out by the fingerprints in the signed statements.
- **Approvers.** Each project has its own list. A signature counts in another project only if the signer is on the list there too.
- **Current.** `sprint-start`, `ask sprint`, `sign` and `archive` compare the copy with the checkout in `SPECMAKER_DESIGN`, and refuse when a component
  has a newer signed design. Without a checkout nobody knows, so they refuse too. `next` and `doctor` tell. Only a signed design counts: reports of other
  projects and the lines about what is built don't make a copy outdated.
- **Only `build` changes** in a linked project, because its design is signed elsewhere. So lite takes two signatures there: one on the design, one on the
  code. In the design project, a `code` change is refused for a component that is also built in another project.
- **Statements** of a linked project name the project, the root commit of the design repository, the commit of the copy and the revision of each component.
- **A report** is a folder `specmaker/completions/<project>/<change>/` with the copied statements and a list of what was built. It needs no new signature: the
  other project's signatures count, if the signer is an approver here. Afterwards the script renews the lines about what is built. A merged report never changes.
- **Ready** (4.7) counts reports like builds of our own. A linked project sees what others finished by taking the design in again.
- **Rework rows** name places in all projects. `SPECMAKER_PROJECTS` says where their checkouts are. Evidence there is
  `code:<project>:<path>:<line>`. Without the checkout, `not affected` is refused, because nobody can have looked.
- **Removing** a component or an implementation whose code is in another project takes a `design` change only. That project deletes the code in an ordinary pull request.
- **Gates** stand in the project where the code is built. Folders are compared for overlap within one project only.
- **Values from another repository** are data: names, commits and paths have a fixed form, and a path can't leave its folder.

**Limits.** A copy is as current as the last fetch, and only CI on a protected branch closes that gap. A report proves who signed what, not that the other
repository still has that code. `audit --with` (10) shows that.

## 5. The lite and full tracks

**Reviewers and verifiers are fresh AI sessions, not people.** A solo developer
needs nobody else: the same person agrees, reads the code and signs.

```mermaid
flowchart LR
  T{triage} -->|tiny, no behaviour change| X[just do it]
  T -->|low risk| LP[propose + review] -->|agreed in chat| LS[sprint] --> LSIG([sign once]) --> LR[retro, archive]
  T -->|everything else| I[ideate +<br/>challenge] --> P[propose] --> A[accredit<br/>review] --> S[scrum<br/>plan] --> SIG1([sign design + plan]) --> SP[sprint 1..N] --> SIGN([sign each]) --> R[retro, archive]
```

| | Lite | Full |
|---|---|---|
| Before building | Short record, backlog | Full record, contract drafts, backlog |
| Confirmed section by section | Yes | Yes |
| Challenge (4.3) | Consistency reviewer; for a spike, its one reviewer | Challenger in ideate, consistency reviewer in propose |
| Fresh design reviewers | Consistency, readiness. A spike: readiness only | 2, 5 or 7 by preset |
| `security` reviewer | For a new third-party dependency or service; never for a spike | Also for login, secrets, personal data or payments. In any preset |
| Fresh verifier per sprint | Yes | Yes |
| Signatures | **1** | **1 + one per sprint** |

**Lite requires all of:** one sprint of at most 5 points; no decision that is costly to
reverse, contract change, REMOVED requirement or open question that needs a spike; and the record's line
`Touches login, secrets, personal data or payments: no`. Every record with a section 6 has that line;
the user answers it and a reviewer checks it.
Otherwise `set <id> track full` moves the draft to ideate, as today. A spike may
study such an area, because it uses no real secrets or data and changes no
product code.

**Lite steps:** impact; design confirmed section by section; reviewers; the
user says go; the agent runs `phase <id> sprint --agreed "<words>"`, which
repeats all checks and locks the design; build; `gates`; verifier;
`ask <id> sprint 1`; the person runs `sign`. **On lite, no person has
approved outside the agent before work starts.** The report says so, and the
final signature confirms the agreement. If nobody can answer, the agent stops,
as today.

**Full changes:** ideate ends when the challenger's findings are settled.
Accredit ends without a verdict; the script writes the accreditation record from the
reviews and the ledger: reviewers, rounds, findings and how each was settled. Blockers
carried as conditions are already stories in the plan. On a rejection, `sign`
asks which: a design returns to propose, where its reviews start a new count, a plan to scrum. **For a rejected
sprint** it asks whether the code or the design is wrong. Either way the sprint stays
active. For the code: fix, run gates and verifier again, `ask` again. Only "design"
is the signed decision for one `amend`, which then needs no change request. Until it is signed, the
design can still be edited, with a review of the edit (5.1). **`docs`** is signed
once after its review, then goes to retro. **`roadmap`** is signed
once from ideate, then archived (4.1).

| Extra event | Signatures |
|---|---|
| Accepted change request, or a design mistake found while building, on full | 2: decision, then design and plan. Plus 1 per signed sprint it reopens |
| Request rejected or deferred, on any track | 1 |
| Request put in the backlog | 2: decision, then plan |
| Lite design changed before the go-ahead | 0 |
| Dropping something signed or agreed | 1 |
| Sprint rejected | 1. If the design is wrong, it counts as the decision above |
| Lite design changed while building, through an accepted request | 1: the decision. The final signature covers the rest |
| Lite design changed after the final signature | 2: the decision, then the reopened sprint |
| Wording-only fix; changed plan, appetite or mode; rewind; lost starting point; reopened sprint; each amendment after the third | 1 each |

A changed plan or appetite runs `ask design` again. `sign` shows only what
changed. If the design itself is unchanged, no design review runs again, no
signed sprint reopens, what it needs isn't checked again unless its `Needs`
changed, and early code is neither recorded nor cleared.

### 5.1 Every design change is reviewed in depth

This covers any edit after the first review: fixes from a review round,
amendments, change requests and wording fixes, on every track and for every kind
of change.

1. **The script lists what changed.** `check --prepare-review` keeps each reviewed
    version with its fingerprint, and compares:
    - before the first signature: with the **first** reviewed version and, for
     MODIFIED or REMOVED blocks, the master
    - after a signature: with the last signed version and the first version
     reviewed since and, for a block newly MODIFIED or REMOVED since then,
     the master
    - for roadmap rows: with the last signed rows

    Signature here means one that covers the design. On lite, the agreed
    version counts until then.

    So a weakening can't drop off the list after a second edit. An accepted item
    comes back only if its text changes again. It lists changes

    - by ID: requirements, scenarios, contracts, decisions, unknowns and their
     tripwires, regression checks, features
    - by block or section: all other design text, including goals, success measures,
     limits, error handling and the "Touches login..." line; for a spike, all of
     its record except the Answer

2. **Fresh reviewers read the whole design and the list,** and mark each item
    **same**, **stronger** or **weaker**, with a reason. One "weaker" is enough.
    The comprehension reviewer still gets only the design.

    | Edit | Reviewers |
    |---|---|
    | Amendment | All of the change's preset |
    | Review fix | Consistency, each reviewer whose Blocker or Major was fixed, and zoom-out if the preset has it |
    | Wording only, after the approval | Consistency. Compared with the last signed version only. Refused if an ID changes or any item isn't **same**: use `amend` |
    | Wording only, before it | Consistency. If an item that the edit touched isn't **same**, the edit gets an ordinary round |
    | Record in ideate, or a `roadmap` change | The challenger |
    | Spike, also the rows its answer changes | Its one reviewer |

3. **Nothing weaker passes silently.** The mark stays open until the item is
    restored or a person accepts it by name: `--accept` (6.1), on `ask design` or,
    for lite, on `phase <id> sprint --agreed`. `sign` shows every accepted item,
    on every track, and the audit report lists it. Until the first agreement or
    signature, the user's recorded decision to drop something after a challenge
    counts as this acceptance; `sign` still lists it.

Both commands refuse a design that was edited after its last review. Filling in an
Outcome (4.3) with the reason from the ledger isn't an edit.

**A finding says what it breaks.** Each Blocker and Major has a line `Breaks:` with a goal, requirement, scenario,
decision, constraint or contract of the design, a block of a page, a heading of `project.md`, or a numbered
rule of the reviewer's own guide (`rule:readiness-3`). Its evidence is `doc:`, `code:` or `absent:`;
`absent:` needs a requirement or a rule that asks for what is missing. The script checks that the names exist, not
that the claim is true: the agent can still contest it. A report with a finding that says too little isn't complete.
The script sends it back to the same reviewer once, with a `RETURNED` entry in the ledger. What is still unclear
then goes to the user, who has it fixed, carries it into the plan or leaves it. Until then the design can't be approved.

**An open Major stops the design** until its reviewer calls it fixed or the user declines it. Whoever contests a finding names the `doc:` or `code:` place that shows
it. `sign` lists the Nits of the last round, because a reviewer can take something serious for small.

**A report stays as it was written.** `change.json` keeps what each finished report said: its verdict, findings and marks. A report that says less afterwards, or is
gone, stops the work until it is back. So nobody repeats a reviewer until the answer is pleasant. Each report also says how isolated its reviewer was, gives a
reason for every mark, and in a re-review answers each earlier Blocker and Major with `fixed` or `open`. Questions to the owner and the paraphrase of the
comprehension reviewer need the user's answer in the ledger, and `sign` shows both.

**It always ends.** A review has three rounds.

| Round | Who | What can block |
|---|---|---|
| 1 | The whole preset | Any finding |
| 2 and 3 | Those of the table above | An earlier finding that isn't fixed (`Origin: earlier <report>#G<n>`), or a defect of the last edit (`Origin: edit <item>`, and that item did change) |
| 4 and later | The same, after the user said so | The same |

- Reviewers still read the whole design each time. What they find late (`Origin: late`) starts no round. The user decides
  on each: fix it now, carry it into the plan, or leave a Major with a reason. Until then the design can't be approved.
  The comprehension reviewer isn't told what changed, so the script works out its origin.
- In a re-review each reviewer also gets its own earlier findings, and consistency gets all of them: to check them
  after its own review.
- **At a fourth round** `check --prepare-review` stops and prints the choices: one more round
  (`--one-more "<words>"`, a `ROUND` entry, valid once), settling what is open without an edit, going back
  (`phase <id> propose --back "<words>"`, a `RESTART` entry), or dropping the change. An amendment, going back and a
  rejected design start a new count. `sign` shows the number of rounds and these entries.
- A Nit never starts a round. One edit of the wording in each count uses up none.

**Who decides on a fix.** A **clear** fix removes its defect and changes no goal, non-goal, requirement, scenario,
decision, contract, dependency, limit, unknown or file boundary. The agent makes it. Any other is the user's, recorded
with `ledger --kind fix --ref <item>`. The script compares the texts: if one of these items changed since the last
round without such an entry, it refuses the next round. `ask` and `sign` list every correction with the text before
and after, and the accreditation record keeps it in full. The next round reviews all of them.

Rounds that were reviewed before 1.1 stay as they are: their findings need none of these lines.

### 5.2 The verifier of a sprint

`gates` writes the instructions of a new verifier for each state of the code. It compares the code with the signed
design every time, so a new finding always counts.

- **A failed attempt counts by itself.** When the code changed after a report with a Blocker or a Major, `gates` counts
  that report once. Three stop the sprint until the user decides and `attempt <id> verifier --resume "<words>"`
  records it. A Major that the user accepts isn't counted, because the signature that accepts it ends the sprint.
- **Its tables are complete.** One has a row for each scenario that the stories cover: where it is implemented, as `code:<path>:<line>`, its test, and whether that
  test is meaningful. The other has a row for each part of the design that they build. A missing row, a file that isn't there, or a doubt without a finding is refused.
- **The next verifier gets the earlier report,** not the author's reasons (C3). It verifies the whole sprint on its
  own first. Then it marks each earlier Blocker and Major as `fixed` or `open`, and one that is open is a finding again.

## 6. Signing

### 6.1 `ask` and `sign`

```text
agent:   specmaker ask add-export sprint 1
person:  specmaker sign add-export
```

| `ask <id> ...` | For |
|---|---|
| `design`, with `--wording-only` for a wording fix | Design, plan and appetite; also `docs` and `roadmap` changes |
| `sprint N` | A finished sprint |
| `request CR-NNN --outcome ...` | A change request decision |
| `rewind --to head`, `sprint:N` or `change`; `--cr` | Going back (8.4) |
| `amend --over-budget` | A fourth or later amendment |
| `mode unsigned` | Loosening the mode |
| `baseline` | A lost starting point (8.3) |
| `drop` | Ending a signed or agreed change (3.6) |

Every kind takes `--reason`. **Anything a person must accept uses one option,**
`--accept <type>:<name> "<reason>"`, repeated as needed. Types: `weaker`, `gap`,
`finding`, `unchanged` (a story, or a file on a drop), `security` (no gate, or an ignored weakness) and,
at `sprint-start` or, on lite, at `--agreed`, `early-code`; that one also at retro and archive. Example: `--accept gap:EXP-01.2 "..."`.

`ask` checks, then writes
`pending.json`; a second `ask` replaces it. Commit it if the approver uses
another machine. Archive refuses while it exists.

`sign`:

1. repeats every check. Code must be committed, except for a rewind
2. shows what is approved:
    - **design:** files, new dependencies and services, accepted weaker
     requirements, requirements dropped or kept after a challenge, carried Blockers,
     settled contradictions, review outcomes and rounds, corrections after a review with the text before and after,
     findings that block nothing, stories with sizes and sprints,
     changed roadmap rows and total, assumptions, early code, and changes to the
     quality gates
    - **sprint:** on lite, everything listed for a design; deviations, accepted
     gaps and findings, new lines in scanner ignore files, early code, changed
     gate commands, and the `git diff`
     command for each M and L story
    - **drop:** the reason, features that need this one, and the `git diff` of
     reverted files
3. asks whether the M and L code was read; all must be yes to approve
4. takes **approve**, **reject** with a reason, or **cancel**
5. signs, records and carries out the decision

In `signed` mode it needs an interactive terminal and refuses `--approve` and
`--reject`. That is a safeguard, not proof: an agent could fake a terminal (6.2).

The statement is committed on its own before more work; `next`, `gates` and
`sprint-start` wait for that. For a rewind, `sign` commits the restored files and
then the statement itself. A rejection freezes nothing. The approver is the entry
whose key matches; `--by` is only for a key with several names.

### 6.2 Strength

| Key | Proves |
|---|---|
| Hardware key with touch | A person was present |
| Key file with a passphrase | Someone knew it |
| Key file without one | Only that this machine signed; an agent could use it |

**Setting up a key is one command.** `approvers add` asks for the name and e-mail address (Git's are the proposal), then
offers the key that `sign` would find, if it is on hardware or has a passphrase and isn't loaded in the SSH agent, or makes a new one in `~/.ssh`: on a
hardware key, or in a file with a passphrase. `ssh-keygen` asks for the passphrase, so specmaker never sees it. For a key that was there before, the person says that they made it and enters its passphrase: an agent could have put it there. A new key without a passphrase is
refused, no key is overwritten, and an ended key isn't registered again, whichever options are given. `sign` finds a key made this way before
the one Git uses; `SPECMAKER_SIGNING_KEY` still comes first. `init` offers the same at its end when the person's key isn't in the list of approvers. It
needs a terminal, and agents may run neither command (11.4). With `--principal`, `--name` and `--key` nothing is asked.

An auditor sees only whether the key is hardware-backed. `doctor` warns about
keys without a passphrase. `--require-hardware` is available. OpenSSH 8.1 or newer is needed, as today; for
hardware keys 8.2. When a key is lost
or someone leaves, their entry stays in the approver list with an end date, so
old approvals still verify. The date in a statement is only claimed, so an ended
entry is checked against Git: `audit` accepts a statement that was on main before the
end date, and `audit --base` refuses an approval that isn't on main yet only
while it is the latest of its kind for what it covers, whatever the kind; signing that
again with a
valid key settles it. Rejections never block. The end date is kept beside the key, not
in OpenSSH's own expiry field, which would make old signatures fail.

### 6.3 What a statement covers

Every statement: format, version line and exact release, action, verdict, reason, who, when, link to the previous
one, repository, change, epic, feature, settings (track, kind, preset, mode, `skip_specs`,
appetite) and the ledger so far. Every failed attempt and stop is a
ledger entry.

| Statement | Also covers |
|---|---|
| Design | The record below its header, contract drafts, probe notes, the master blocks it changes as they were, with their text in `replaced.json`, accepted items, the new fingerprint of each component it changes, the rework table, the components it builds, for a `build` change the designs and revisions, a fingerprint of each decision, block and contract, reviewed versions, backlog, changed roadmap rows with their milestones, reviews and their instructions, accreditation record, quality gates, starting point, early code |
| Sprint | Design and backlog, the parts that each story names, sprint file, gate record, trace, **all** verifier reports and instructions, deviations, accepted items, accepted early code, `code_read`, `code`, starting point |
| Lite sprint | Both rows; its accreditation record is the short one. For a spike also the experiment and the Answer, and `code` is empty |
| Request | The decision and the request file |
| Amend, mode | The decision and the file it is about |
| Rewind | `code`, new starting point |
| Baseline | New starting point; earlier code isn't covered (8.3) |
| Drop | The record, the reason, the roadmap row, `code` of reverted files. `sign` shows the blocks that go back |

`code` lists each changed file with mode, Git blob ID and SHA-256, or "deleted". A
submodule has its commit ID and no SHA-256.

**After approval:**

| File | May change |
|---|---|
| Record below its header, contract drafts, probe notes | Through `amend`; wording through `ask design --wording-only` |
| Record header | Only by the script. `audit` builds it again (3.6) and compares |
| Reviews, accreditation and gate records, sprint files | Never. New ones are named by run and round, such as `sprint-01-run2-verification-r2.md` |
| Ledger | Only by growing |
| Backlog, own roadmap row | Ticks freely; else `ask design` |
| Request files | Until decided |
| Retro, later additions | Freely; reported as not covered |
| Master | Only with the signature on a design or a drop (3.7), and by the move from 1.0 to 1.1 (11.4). `archive` changes only the script's lines |
| `project.md` | Freely; `audit` lists edits. Shared paths and the gates of components only in a pull request of their own |

`change.json` is a convenience copy. If it disagrees, the statement wins and
`audit` fails.

### 6.4 `unsigned` mode

For trials only. The agent may run `sign --approve` or `--reject` with `--by`
after the user answers in chat. Statements are marked, and `audit` exits 1 with
"not verifiable" unless given `--allow-unsigned`.

A change keeps the mode it started with, and the stricter of that and
`project.md` applies. So an agent can't loosen a running change by editing a
file. For new changes, CI fails on new unsigned statements. **Without CI, nothing
outside the machine stops an agent from starting an unsigned change;** `status`
and `audit` show it.

## 7. Test evidence

1. A gate names its JUnit XML results:
    ``- test: `pytest --junitxml=build/r.xml` -> `build/r.xml` ``, in `project.md`
    for the whole project, or there under `### <component>` for one. The path may be a glob. The file must be ignored by Git.
2. A test proves a scenario when its **name** contains the ID (`AUTH-01.2` or
    `AUTH_01_2`). `AUTH-01.1` never matches `AUTH-01.10`.
    The ID must be in the test's own name: a class name or a separate display name
    isn't enough. Letters before the ID count only in lower case: `TestAUTH_01_2`
    matches, `XAUTH-01.2` doesn't.
3. All matching tests must have run and passed.
4. Files older than the run are ignored and listed, because Maven leaves old ones
    behind. If none is new, the gate fails. Files reached
    through a link don't count, since it could lead to old results. Files larger than 50 MB or with a
    DOCTYPE are refused.
5. A missing or skipped test is a **gap**, which a person may accept by name. A
    **failing** test can't be accepted. Any failed test in the results, with an ID or without, fails the gate, also when its command
    exits with 0.
6. The same holds for the checks named in section 2 of the record. Tests without an ID are
    named there exactly as in the results. When it names any, every
    gate that produces results runs, also for untouched components.
7. If **no gate names** a results file, every scenario is a gap to accept, and
    `doctor` warns. A file that is named but not written fails the gate (rule 4).
8. `docs`, `roadmap` and `spike` changes are exempt, also from the `security`
    gate.
9. The gate record keeps each scenario's result, not the XML.

A `covers:` comment is no longer proof. An empty test can still pass; finding it
is the verifier's job.

**Tried with pytest, Jest, Go and Maven** (T2). Two need help, which the guide
describes: Go needs a converter such as `gotestsum`, and Jest reports `test.todo`
and `test.failing` as passed, so specmaker ships a small Jest reporter that fails such
a run. Other tools may also have a mark for "expected to fail" that their results
don't show; the verifier looks for those. A result with a status that specmaker
doesn't know counts as skipped. Gradle wasn't tried.

## 8. Git

### 8.1 What changed

The **starting point** is `M0`, where the branch meets main, plus `ahead`: files
already covered by a signature that isn't on main yet, with their content IDs. It
is first recorded, with `ahead` empty, by the design signature or, on lite,
in the `AGREED` ledger entry. `audit` checks that `M0` is a commit of main
and, for work directly on main, that it is the commit before that entry. Then
only signatures with `code` move it, with one exception: a sprint that starts on main after
the branch before it was merged begins from the current commit, because others' work came
in with it. It also says whether it was recorded on main, and `sprint-start` records
whether the sprint runs there.

`M1` is where the branch meets main now. For each file:

- If main hasn't changed it, the expected content is that of the starting point.
  If main has, it is `M1`'s.
- **A file belongs to the sprint if it differs from the expected content,** or
  from what was last signed while that signature isn't on main yet.
- `ahead` counts only while its signature isn't on main. After that only main says
  what the file is, so a teammate's revert there isn't yours, and bringing the old
  content back is a new change. While the signature is waiting, its content is still expected
  when main got an earlier signed version of the file, but not when a teammate changed it there.
- What another change signed since the starting point, or on this branch, is that change's.
  If the file had other content in between, bringing the signed content back is a new change,
  unless a sprint of this change only reverted its own edit. What a merge brought in is never
  its own edit. If a rebase removed the commit where the sprint began, Git can't tell, and it
  counts as a change. The same goes for an edit that a third change's sprint made and
  reverted: record the file as a deviation. A rewind or a drop signs no work of its own.

**On main itself,** `M1` is `M0` if the starting point was recorded there. If it was
recorded on a branch that is merged by now, `M1` is the current commit.

**A sprint ends where it started:** on main, or off it. Otherwise the comparison stops,
because unsigned work that reached main looks like a teammate's.

Main is the `Main branch` setting, else `origin`'s default branch, else `main` or
`master`. The setting comes first, because a CI checkout may not know the default. If
branch and main were merged into each other, `M1` is the common commit on main's own line. Built and tested in stage 3 (`git/compare.py`).

**Edge cases, tested in stage 3:**

| Case | Result |
|---|---|
| Line endings, Git LFS and other filters | Supported. Git itself builds the content IDs, so a checkout with other line endings is no change. In the workspace, signatures cover exact bytes, so `init` writes a `.gitattributes` there that switches conversion off |
| Submodules | Counted by their commit. Uncommitted changes inside one aren't seen |
| Merge queues | Supported when each file is changed by one waiting pull request. If two change the same file, the merged content is what nobody signed, so the check fails |
| Files hidden with `assume-unchanged` or `skip-worktree`; replaced objects | Seen anyway |
| Sparse checkout | Not supported for uncommitted files: the comparison stops and says so |
| Shallow clone, no common commit, `M0` gone | It stops and says what to do (8.3) |
| Signed on a local main that isn't pushed, then a branch that merges `origin/main` | The signed files count as the new sprint's too, until the next signature. Push main before branching from it |
| A merge that drops a teammate's change to a file you signed | Counts as the sprint's (8.2). The pull request check alone doesn't see it, because the content is the signed one; the reviewer of the pull request does |
| Signed work that was reverted on main and comes back with a later sprint; a project moved into another folder | `audit` may list the files as unsigned |
| Unfinished merge | Not supported for uncommitted files: finish it or abort it first |
| Workspace in a subfolder of the repository | Only files in that subfolder count. Changes outside it aren't seen or reported |
| Teammates' commits pulled while a sprint runs directly on main | They count as the sprint's. Use a branch when others push |
| Unsigned work that got to main without its signature, such as by a cherry-pick or a fast-forward | Not seen by the sprint from then on, or once main is merged back. `audit` lists such code on main (A16) |
| `git pull` that merges into an old local main and is then pushed | `audit` may report signed files as altered, because main's own line changed. Protected branches prevent it |

| When | Rule |
|---|---|
| `new` | Records the current commit |
| Design signed or agreed | **Early code** is shown and recorded: on a branch, what differs from `M0`; on main, what changed since `new`, except what another change's statement covers |
| Sprint starts | Stops on early code not yet listed in a signed design. If the work moved between a branch and main since the starting point, that is every file changed since then without a signature, others' work included, because Git can't tell them apart (X17). On lite, `phase <id> sprint --agreed` stops on it instead, and `sprint-start` doesn't ask again. The person reverts it or accepts it: `--accept early-code:all "<their words>"` on that command, recorded by the agent, confirmed by the next signature and listed in the report. Reopened sprints are exempt. Neither that nor the lite rule holds when the work moved between a branch and main. `sprint-start` keeps the accepted files with their content IDs, and the next statement covers that list; files that aren't the sprint's own don't go into `code` |
| Sprint signed | Every changed file goes into `code` |
| Retro, archive | Refuse any difference. If the signature is on main, also any code that was merged together with it but isn't signed. If the work moved between a branch and main, they stop on the same list as a sprint start and take the same `--accept`. No signature follows, so the accepted files go into the ledger with their content IDs, and `audit` shows it as not signed |

### 8.2 Special cases

| Case | Behaviour |
|---|---|
| A story's files show no change | Refused; a person can accept it by name. Reruns are exempt |
| A teammate edits a file of your unmerged signed sprint, or the merge keeps their version | While a later sprint runs, it belongs to that sprint: in the plan or a deviation. Otherwise reopen the latest sprint, verify and sign again |

**A sprint is reopened** as a new run when its signed code no longer matches
(`sprint-start <id> N`, latest sprint only), when an amendment changes
what one of its stories covers or names, or
when a lite design changes after signing. Affected stories are unticked, gates
and verifier run again, and reopened sprints go first. Code already written for a
later sprint is then a deviation of the rerun, and still counts as the later
sprint's own for its verifier, code reading and signature.

**What opens a signed story** (D36): a requirement that it covers changed; a decision, block or contract in its line `Design` changed
(`Build` doesn't count); or a story that it depends on opens again. The last two can be answered
with `not affected` and a reason in the table of section 2, and an answer holds only for the text it was given for. A part that changed
and that no story names is refused until the plan has a story for it, so a new interface can't pass with the
old code. Blocks that only explain or repeat (Overview, Key decisions, Not covered yet) are exempt.

From retro, the change
returns to sprint. If it was archived in the same unmerged pull request, revert
the archive commit first; `archive` always gets its own commit.

### 8.3 When the comparison can't be made

Usually the clone is shallow: fetch the full history. If `M0` is really gone,
sign-off stops. `ask baseline`, refused while `M0` exists, sets a new starting
point with `ahead` empty, so everything that differs from main counts as yours.
On main itself, the statement says that earlier code isn't covered.

### 8.4 Gates, verifier, rewind

- **Gates** are tied to the content of all code files (8.5), not to a
  commit ID.
- **A PASS** is tied to the content of the sprint's own files.
- **Rewind** restores the sprint's own files, after a backup. `head` discards
  uncommitted work, `sprint:N` goes back to before that sprint, `change` to before
  sprint 1. Teammates' work stays; if a teammate's change is in a file that the restored
  content would replace, it stops and names the file. The same goes for another change on the
  same branch: its signed content comes back, and rewind stops if it signed one of the files
  after this work began. It refuses if old content is gone or the
  sprint is already merged; undo merged work with a new sprint, or drop the change (3.6).

### 8.5 The pull request check

`audit --base origin/main`. **Code** is any file outside `specmaker/`,
except the Markdown files of 3.6 in `docs/design/`. Only the latest approved statement for each file counts.

1. If the pull request touches an approved or agreed change, every code file in
    it must equal the content of a signature that is new in this pull request. One
    already on main doesn't count: the same content may have been reverted since.
2. Files in new statements must still have their signed content.
3. It fails on: an unsigned active sprint; a statement on main that was changed or
    lost (moving to the archive is fine); signed code from two changes; code beside
    a design that isn't being built; a record whose header claims an approval that
    no statement holds, unless it is on the workspace's list of old records (3.6); a change in the
    0.x format, such as one from a late 0.5.x branch.
4. **Code without a change fails if it touches a file in an open approved
    change's boundary.** Other code without a change is reported.
5. Every design signed or dropped in this pull request is repeated from the master on main just
    before it, and must match. **Any other edit of
    the master fails,** except the first files `init` writes, and the move from 1.0 to 1.1, which is repeated too (11.4).
6. Edits to `project.md` and to the roadmap that no statement covers are listed. **Edits of shared paths
    or of a component's gates fail beside other work:** they go into a pull request of their own, so that no change weakens what checks it.
    The gates of a component that the pull request adds or removes may come with it, and so may the first shared paths. So are edits of `zensical.toml` and `docs/index.md`, outside the lines of the script. After the pull request that
    created it, any change to the list of old records or to a file on it fails, except
    a drop note and the header lines that follow from it or from a later record.

7. Signed design and code of one component in the same pull request: code that no signature covers fails, unless a part of the component was built
    before. Then it is a remark, because small fixes without a change are allowed.
8. Files in `specmaker/` that don't belong there fail, because no signature covers that folder. So does a `project.md` that can't be read.

**On any host.** `guide ci` prints one POSIX shell script. It fetches the history, the target branch and, for a linked project, the design from the URL that main
records, and runs the audit. The host gives it two variables: the target branch and the list of approvers. If one is missing or a fetch fails, the check fails.

Rules 1 and 2 are built and tested in stage 3. The pull request is compared with
where it meets `--base`, also when that isn't main. An unfinished sprint is red until signed; use a draft
pull request. `check` and `audit` also fail on duplicate requirement IDs, and
`sprint-start` refuses while another change has an active sprint in the checkout,
unless either one is a spike. Directly on main, `ask design` and
`phase <id> sprint --agreed` refuse while another change is between its approval
and its archive, except for a spike.

### 8.6 What no script can prove

The checks ask for evidence that a person can look up. They can't tell that it is true:

- **Who did it.** That a reviewer was fresh and read the files; that words quoted from the user are theirs, which is why `sign` shows them; that a person and not a
  program used a key. Only a hardware key needs a touch.
- **Whether it is right.** That a mark, a `fixed` or a cited line really supports what it is said to support; that a small finding isn't a serious one; that
  alternatives were weighed honestly; that a test would fail if the code were wrong, and was written first; that somebody watches a tripwire.
- **What is written only in prose.** A dependency that no `Depends on` names.
- **What happens elsewhere.** That a URL belongs to the right repository; that a checkout is current; that the host gives the script the right target branch;
  that results weren't edited before signing, unless CI runs the gates too; that a report wasn't edited before the script first read it.

Fresh reviewers, the person who signs, and CI on a protected branch cover these.

## 9. Teams

Not a mode: the same specmaker with pull requests, branch protection and CI.

1. The signed roadmap, then each signed design, merge before building.
2. One pull request per sprint: teammate comments, fixes, gates and verifier,
    `sign`, then the teammate's approval, because hosts may withdraw it when
    content changes.
3. The last one also holds retro and archive. A lite change is one pull request.

The signer has read the M and L code; the teammate is a second reader.

| The host must enforce | GitHub | GitLab | Azure DevOps |
|---|---|---|---|
| No self-approval | Always | Premium or Ultimate | Policy |
| Approval renewed after changes | Dismiss stale approvals | Premium or Ultimate | Reset votes |
| Audit and project tests pass | Required checks | *Pipelines must succeed* | Build validation |
| Branch up to date | Setting | Merge method: semi-linear | Build expires when the target moves |
| No administrator bypass | Off by default | Convention only: not documented | Nobody has the bypass permissions by default |

Checked in the hosts' documentation in stage 6; the exact names are in `reference/ci-and-audit.md`.

For a team, `doctor` prints this list and says plainly: **without branch
protection and CI,
team mode is only a convention.** "No self-approval" doesn't help when an agent
opens the pull request under another account.

## 10. Audit

| Use | Command |
|---|---|
| One change / everything | `audit <id>` / `audit` |
| Pull request in CI | `audit --base origin/main` |
| Outside auditor | `audit --allowed-signers <their file>` |

**Separate repositories** (4.10). Each project is audited alone as above, and its own CI does that. `audit --with <checkout>` adds another one: the design project
compares its reports with the code there, for as many checkouts as are given, and a linked project compares its copy with the design. With `--base`, a linked project
fails without that checkout. The report lists the components with their signed and built revisions, what other projects reported, and the projects
whose code it didn't see.

`--json` and `--out` apply to all. Exit 1 means at least one problem. It checks
signatures and links, that every decision has a statement and every statement a
decision, section 6.3, and duplicate IDs. For merged work it finds
the first commit on main that holds a statement and compares the latest signed
content of each file there (probed). **It also compares today's main** and gives
two lists with counts: code changed since it was signed, and code never signed
that changed since 1.0 was adopted, which is the first commit on main with a 1.0
workspace. It adds "older code, not covered: N files". None of this fails the
audit, but the verdict states it.
Unsigned statements that reached main before
a project switched to `signed` are listed, not failed.

**The report:** verdict; who approved or rejected what, when, why and with what
kind of key; decisions, settled contradictions and unknowns; requirements kept
against a challenge; new dependencies and their security check; reviews, tests
and gates (self-reported);
early code, accepted items, deviations and findings, with reasons marked
"drafted by the
agent, confirmed by the signer"; review runs, failed attempts, stops and reruns;
and what is **not covered**: files outside signatures, times, host approvals,
and whether author and approver differ.

**An outside auditor** runs `uvx ayuna-specmaker@<version> audit` with the approver list
from the organisation on a clone with the full history, and reruns the
listed gates on the merged commit. **CI** likewise pins the version and takes the
approver list from a protected variable; in a team, its workflow file
needs a named person's review. `guide ci` prints the script that such a pipeline runs, on any host (8.5).

**Limits, stated in the report:** squashing several statements into one commit
keeps only the final content, plus earlier fingerprints. An unmerged statement
could be deleted. A push straight to main bypasses CI.

## 11. Skill, commands and files

### 11.1 Small, related files

| File | Limit |
|---|---|
| `SKILL.md`: triage, safety rules, "run `next`" | 600 words |
| Guide: one phase or one topic | 1,000 words |
| Script file: one responsibility | 300 lines |
| Function | 60 lines |

A test enforces these. Today the script has 27 code files, up to 662 lines, and
26 functions over 60 lines; eleven guides, including all six phase skills,
exceed 1,000 words. They are split by
topic, never just by size, and never so that one step needs several files opened:
`next` delivers what a step needs in one call.

```text
pyproject.toml  uv.lock  .python-version  .envrc
src/ayuna_specmaker/
  skill/SKILL.md      the only file copied into a project
  guides/
    phases/           ideate propose accredit scrum sprint retro
    topics/           impact, challenge, choosing, unknowns, sizing, requests, naming, page-format, ...
    reviewers/        one per persona, plus shared reviewer rules
  templates/          record, pages, backlog, sprint, project, reviewer instructions
  cli/                one small file per command group
  model/              workspace, change, record, master, backlog, roadmap
  checks/             one file per artifact
  approvals/          statement, signing, verify, requests
  git/                starting point, compare, rewind
  evidence/           gates, results, trace
  audit/              rules, pull request, report
  setup/              one file per tool, site, doctor, the move from 1.0
  system/             components, their pages, contracts, shared paths, build order
tests/
```

`SKILL.md` names every guide. People write `/specmaker`,
`$specmaker` or `@specmaker` with plain words after it.

### 11.2 `next`

`next [<id>]` prints the change and phase, blockers and what waits for a person,
the next step, the project's rules for the phase, and the guide (`--brief` omits
it). Without an ID, it lists active changes and **always** adds what is free to
start: features whose needs are met. The `AGENTS.md` block
tells the agent to run it at the start, after any break or summary, and at each
phase change.

### 11.3 Mechanical work in one step

| Command | Does |
|---|---|
| `next` in a sprint | Prints a **work packet**: story, tasks, scenarios, the design sections it names, allowed files, rules. Only reads |
| `next --done T3.1 T3.2` | Ticks the agent's finished tasks, logs them and prints what follows. The last task closes the story and moves the clock on. Refuses files outside this and already closed stories unless recorded as deviations, open deviations, a stopped story, or a person's task |
| `gates` | Runs gates, trace and sprint check, then writes the verifier's instructions. Stops on a failed gate or test. Gaps and empty fields are listed; `ask` handles them |
| `check <id> --prepare-review` | Checks the documents and writes one instruction file per reviewer. When reports exist: counts findings, lists unsettled ones and says whether another round is due. Refuses a fourth round, and a changed promise that the user didn't decide on (5.1) |

- Stories name their part of the design: `**Design**: D2, EXP-01, billing/export Data`.
- `sprint-start` starts the first story's clock.
- The packet is a start, not a limit: the agent may read more of the design.
- Reviewers and the verifier always get the full documents, never a packet.
- Instruction files come from fixed templates, with relative paths and their
  inputs stored inside. `sign` renders them again from those inputs and compares.
  Whether a reviewer really used them is self-reported.
- Records are pre-filled with facts. Judgement fields stay empty, and `ask`
  refuses them empty.
- Errors say what is wrong and what to do next.

**No rule is lost.** Existing tests must pass or be replaced by stricter ones.
Before
the move, every rule in the skills, references,
personas, templates, script checks and `docs/design.md` gets an ID. Afterwards
each points to its new place or to the decision here that removed it, and a
reviewer who didn't do the move checks the list. A rule leaves a prompt only when
a tested script check replaces it. Safety rules stay in the prompt.

**Expected effect, estimated by reading:** mechanical turns in a three-story
sprint fall from about 29 to 9. Reviews, coding and rework cost more and change
little. Trial T4 measures it; until then we publish no figure.

### 11.4 Setup

```bash
uv tool install ayuna-specmaker
specmaker init --tools claude,opencode,codex,antigravity
```

The package is `ayuna-specmaker`, because `specmaker` on PyPI belongs to someone
else. The command is `specmaker`. **`uvx specmaker` would run that other
project;** without installing, use `uvx ayuna-specmaker@<version>`. The guide,
`doctor` and the check in CI say so.

| Who | Runs |
|---|---|
| People and agents | `specmaker ...`, installed once per machine |
| CI and auditors | `uvx ayuna-specmaker@<version> ...`, at a fixed version |

**A release** is a tag on main that names the version in `pyproject.toml`. A workflow tests it, builds it once, and
publishes the same files to TestPyPI and, after a person agrees, to PyPI. Each site has its own token, which only its own job can read.

**The project holds no script.** `init` writes one `SKILL.md` and the `AGENTS.md`
and `CLAUDE.md` block; guides, reviewer
instructions and templates come from the package, through `next` and
`guide <topic>`. So text and program always have the same version, and an agent
can't change the checks by editing the project.

**Versions:** `project.md` records the version line, such as 1.1. Releases within a
line, such as 1.1.3, change no format, template or rule text, so they are
interchangeable. Commands that write need the recorded line; any other version
stops and prints the exact install command. A newer one may read: `status` and
`audit` work, with the old line's rules kept in the package (0.x is not such a line). `update` moves a project
to a new line only after asking for that separately, and refuses while a sprint is
active, a request is open or a review isn't signed yet. From 1.0 to 1.1 it refuses while any change is open (below). Someone who works on two
projects with different lines upgrades one or reinstalls to switch. Each change
finishes under the rules and templates of the line it was agreed or approved under,
which its statements and the `AGREED` entry name. The package keeps them for all of
1.x, so a branch can merge the move at any time. CI uses the version
in its protected workflow file, and `audit --base` fails if `project.md` records
another line. `doctor` and `audit` compare `SKILL.md` with the recorded line's text.

**Update and uninstall.** The program and the project's files are separate: uv manages the
program, specmaker the files it wrote.

| Step | Program, once per machine | Project files |
|---|---|---|
| Update | `uv tool upgrade ayuna-specmaker` | `specmaker update` |
| Remove | `uv tool uninstall ayuna-specmaker` | `specmaker uninstall` |

- `update` brings `SKILL.md`, the blocks in `AGENTS.md` and `CLAUDE.md` and the command
  rules to the installed version, for the tools that `init` set up. It never touches changes,
  approvals or the master, and running it twice changes nothing.
- `uninstall` removes exactly those files, blocks and rules, so it comes before removing the
  program. It works on any version line. **`specmaker/` and `docs/design/` stay:**
  they are the project's record. It says so and prints how to delete them. `zensical.toml` and `docs/index.md`
  stay too, because the website shows the design. `audit` still works afterwards and
  reports that `SKILL.md` is missing.
- `init` records in `project.md` which tools it set up, so that both know what to change.
- For Antigravity both print the lines to change, because they are in the user's own settings.
- `update` may run on a project of an older line, unlike other commands that write. Then
  the files and the recorded line change together, or, if the person declines or the move
  is refused, nothing does. A program older than the recorded line refuses.
- What `update` writes counts as code (8.5), so it belongs in a pull request of its own.
- Both show every change first and ask. What someone edited is shown and kept
  unless they agree. Both end by printing the uv command where one is needed; they don't run it,
  because specmaker makes no network calls and shouldn't replace itself while running.

**The move from 1.0 to 1.1** (D30) is part of `update`, which a person runs on a branch with nothing uncommitted and no open change:

1. It reads the 1.0 design and asks, for each page that no component listed, which component it belongs to, and for a new
    component its kind and folder. It asks again when an answer can't be right.
2. It shows each file it would write or take away. Every block keeps its text word for word, with its "Last changed by".
    Shared paths and gates go to `project.md`, and `specmaker/roadmap.md` goes to `docs/design/`.
3. The person signs once. The statement, `specmaker/moves/1.1.json`, holds their answers and the fingerprint of each file before
    and after. In `unsigned` mode it asks for a name instead.
4. `audit` repeats the move from the old files and the answers, and fails if anything differs: a changed word in a
    block, a missing signature, or a move on a main that went on meanwhile.

A record is history and isn't rewritten. It names pages by their old place; the script still finds the IDs of removed requirements there.
Before the move, `doctor`, `guide`, `approvers`, `update` and `uninstall` work; every other command stops and names `update`.

**Network:** needed to install and update only. Specmaker itself makes no network
calls. Offline machines install from downloaded packages.

| Tool | Skill folder | You type | Instructions | Command rules |
|---|---|---|---|---|
| Codex | `.agents/skills` | `$specmaker` | `AGENTS.md` | `.codex/rules/`, in trusted projects |
| OpenCode | `.agents/skills` | `@specmaker` | `AGENTS.md` | `opencode.json` |
| Antigravity | `.agents/skills` | `/specmaker` | `AGENTS.md` | CLI: the user's own settings file. App: its settings screen |
| Claude Code | `.claude/skills`, a link to the same folder | `/specmaker` | `CLAUDE.md` | `.claude/settings.json` |

| Command rule | Commands |
|---|---|
| Never by the agent | `sign`, `approvers add`, `init`, `update`, `uninstall`. In `unsigned` mode, `sign` asks |
| Ask the user | `gates`, because it runs the project's own commands |
| Allowed | Each other command, by name. There is no rule for `specmaker` as a whole |

- `init` shows every change to a settings file and asks first. For Antigravity it
  prints the lines to add, because they aren't kept in the project.
- Options come only after the command name, so `specmaker --root x sign` can't slip
  past a rule. `--out` writes only inside the project.
- On a 0.x workspace `init` stops, changes nothing and names the guide in Part B.
- **The rules match command text.** They prevent accidents; the signing key is the
  control (6.2).
- A tool's sandbox may hide the user's folders or block the command. T1 tests
  this on each tool, and `init` prints what to allow.
- `init` lists old copies: the seven skills, `install.sh` copies and plugin caches.
- Taken from the tools' documentation on 2026-12-28. OpenCode's rules file for
  instructions and Codex's sandbox still need checking (stage 8).

### 11.5 Code

Python 3.12, one package, built and tested with uv. Contributors use direnv:
`.envrc` selects Python 3.12 and the project's environment, and `uv.lock` pins
everything. Projects that use specmaker don't need direnv.

**A library is used where it replaces our own code, or code we would have to
write** (4.6):

| Library | Replaces |
|---|---|
| `markdown-it-py` | Hand-written patterns that read headings, tables, comments and code blocks: roughly 75 of 186 pattern calls. Those that read IDs and sentences stay |
| `pydantic` | Hand-written checks of `change.json`, statements, reviews and requests. Strict: no type conversion, unknown fields refused |
| `jinja2` | Text pieced together for instructions, records and reports |

**Our code holds what is specific to specmaker.** Parsers and general helpers come from popular packages with a permissive licence,
such as MIT, BSD or Apache-2.0, and a long module is split by responsibility. The rule of 4.6 holds here too: of several that
would do, the one with the best record of known weaknesses that is well maintained.

**Test results are read with Python's own XML package**, set to refuse a DOCTYPE: every attack with entities or outside files
needs one. Until 1.1 `defusedxml` did that. Compared on 2027-01-02 with 14 files, hostile ones among them, on Python 3.12, 3.13 and 3.14: both
refuse the same ones.

**No codes for names of changes, paths and fingerprints** (D55). Counted on 2027-01-02 in the logs of two real changes, with a
general tokenizer, so the numbers are estimates:

| A code instead of | Saves at best | Why not |
|---|---|---|
| the name of a change, in text and commands | 0 to 0.3% | The line that explains the code costs as much |
| the name of a change, in paths too | 0.3 to 1.5% | An agent in a new session has to look up what `C2` is, and so has a person who reads a path or signs |
| a fingerprint: 8 characters of it | 0.5 to 0.6% | It would be easy to forge |
| names of files such as `sprint-01-gates.json` | 0.1 to 0.2% | As above |

**Looked at and not used:** `click`, because `argparse` is in Python and works;
`PyYAML`, because no document has a YAML header any more.

- **The Markdown library only reads.** It gives the line numbers of a block; the
  script copies the original lines, so approved text stays word for word.
- **Not replaced:** `git` and `ssh-keygen`. They are the standard tools, and
  hardware keys depend on the second.
- Development only: `pytest`, with `pytest-xdist` to run tests in parallel, and `ruff`, with ruff's default rules. A test runs `ruff check`.
- Each goes through the check in 4.6. The released package fixes the exact version
  of these and of everything they bring in, so everyone runs the same code.
- Signatures are checked on the original bytes before anything is parsed. A weakness in one means a new release.
- A replacement that doesn't remove more code than it adds in stage 2 is left out. One exception: X16.

**Result of stage 2:**

| Library | Decision | Reason |
|---|---|---|
| `markdown-it-py` | Used now | One reader (`markdown.py`) replaces three hand-written ones. Kept although it saves no code (X16): it reads code blocks and paragraphs as the standard defines them. A comment hides what a browser hides. An opener that its paragraph doesn't close is plain text; one that its list entry, quote or other block doesn't close is an error. So headings in code no longer count, and an open block is an error |
| `markdown-it-py`, since 1.1 | It reads everything | Headings, tables, lists and quotes come from it too; before, patterns of our own read them line by line. IDs, field names and sentences are still read by specmaker, because they are its own rules. Checked on 2027-01-01: 4.4.0 of 2026-12-16, licence MIT, no open weakness; two over the years, both fixed in 2.2.0 (2023). Compared with `mistune`: over 20 over the years, most of them in 2026; `commonmark`: reads no tables; `Markdown`: gives no line numbers |
| `pydantic` | Used since stage 5, for `change.json`, statements, reviewed versions, and `pending.json` | Stage 5 replaced these formats, so strict models change nothing that existed. Checked on 2026-12-28: `pydantic` 2.14.4 with `pydantic-core` 2.50.5, `typing-extensions` 4.16.0, `typing-inspection` 0.4.5 and `annotated-types` 0.8.0; licences MIT and PSF-2.0; no known weaknesses; source github.com/pydantic |
| `jinja2` | Not used (stage 4) | Reports are short tables built from lists. The two forms for a record need only a title and an ID filled in, and pages of the master are copied, never generated, so a template language would add code |
| `defusedxml` | Used from stage 3 until 1.1 | It refused a DOCTYPE in test results. Python's own package does the same with a class of four lines |
| `tomlkit` | Used since 1.1 | It edits `zensical.toml` and keeps the person's comments and layout, which patterns of our own did only for some files. Checked on 2027-01-01: 0.15.3, licence MIT, brings in nothing else, no known weaknesses; source github.com/python-poetry/tomlkit |
| `psutil` | Not used | It would replace 20 lines that note which programs started the command. A compiled library is too much for a note that never decides anything |

The standard library also replaced two hand-written cycle searches (`graphlib`)
and the version number kept in two places (`importlib.metadata`). The skills folder
holds no script any more; all skills call `specmaker`.

## 12. Commands, settings, documents

### 12.1 Commands: 28 become 28

| | |
|---|---|
| People (8) | `sign`, `status`, `audit`; for setup: `init`, `update`, `uninstall`, `approvers`, `doctor` |
| Agents (20) | `new`, `next`, `check`, `set`, `phase`, `ask`, `amend`, `cr`, `impact`, `sprint-start`, `gates`, `attempt`, `ledger`, `trace`, `export`, `archive`, `design`, `complete`, `roadmap`, `guide` |

| Removed | Now |
|---|---|
| `accredit`, `approve-plan`, `signoff`, `cr decide`, `rewind` | `ask` and `sign` |
| `set <id> docs_only` | `set <id> kind docs` |
| `verify` | `audit` |
| `spec`, `system` | `design`: list, show one block, lint, owner of a path |
| `list` | `status` without an ID; with `--json` it prints `[]` when empty |
| `coverage` | `trace` without an ID |

### 12.2 Settings: 14 become 7

| Setting | 1.0 |
|---|---|
| Review preset, Reviewer model, Reviewer agent, Autonomy mode, Sprint capacity | Kept |
| Human gates | `signed` (default) or `unsigned` |
| Main branch | New; only needed if it can't be detected, or CI detects another one. It wins over detection |
| Lite preset; re-review rounds; failed attempts; hours; sprint freeze; amendments | Fixed: two reviewers; 2; 3; 6; on; 3 |
| Plan approval, and its timing | Removed: decided by the track |

`set <id> preset` chooses a stronger review for one change.

### 12.3 Documents

`first-change.md`, which takes a newcomer from an empty computer to a signed change; `words.md`, every term in plain
language; `guide.md` (at most 3,000 words); a `reference/` folder with one file per topic,
including setup, update and removal for each tool; two walkthroughs, lite and
full, replayed by tests; example use cases; `design.md`, which is this document, with the table of which
problem led to which decision (section 22); `from-0.5.md` (Part B).

**User documents are for people who are new to this.** They explain a word before they use it, say who types a command and
what the reader will see, and leave the details to the reference. `troubleshooting.md` starts with what the reader solves
themself, because most messages are for the agent.

The guide covers every command. It, the walkthroughs and the use cases are rich in
diagrams, so that newcomers get going quickly. All of them are plain Markdown with
Mermaid diagrams, which read well on GitHub too, and specmaker's own Zensical
website is built from the same files.

## 13. What stays

**Anything not named in 3, 4 to 8 or 12 stays as it is today.** In particular:

- reviewers report defects only, nothing more; agents build nothing the design
  doesn't name. A requirement that is unneeded, repeated or replaceable (4.3) now
  counts as a defect; other design ideas still don't
- a Blocker is never declined. A fix is cleared only by a new review from the same
  persona. Contesting with evidence, a person's ruling,
  or carrying it into the plan work as today
- the reviewer isolation probe, the cold-read fallback and the read-only check
- "if nobody can answer, stop"
- the drift check, at retro and on demand
- escaped unknowns, recorded and used in retro
- the other lenses, optional for risky ideas; risky stories early
- a person reading M and L code; sizes, capacity, appetite; the stop rule and
  `--wait`; requests parked during a sprint
- the dry run and the question before archiving
- backups on rewind, scenario IDs, the system map, export
- no network calls by specmaker itself

## 14. Risks

| Risk | Answer |
|---|---|
| Agents don't run `next` after a summary | Trial T1 comes first; fallback D8 |
| Test tools don't report IDs | Trial T2 comes first; a person can accept gaps |
| An agent signs with an open key, or writes a false record | Hardware keys; `doctor`; CI's own tests |
| Lite work starts on an agreement only the agent recorded | One sprint of at most 5 points; the final signature; stated in the report |
| Sprint code sent without its change folder | CI fails if it touches the change's files; otherwise it is reported |
| People sign without reading | No tool can solve this; `sign` shows what to read and asks |
| A library we use has a weakness or disappears | Four direct ones, all widely used; exact versions; a new release |
| Someone runs the other project called `specmaker` | 11.4; `doctor` checks which program answers |
| A tool's sandbox blocks the installed command | T1 on each tool; `init` prints what to allow |
| The master is trusted beyond what it covers | "Not covered yet"; drift check; trial T5 |
| A teammate still runs 0.5.0 | CI fails a change in the 0.x format (8.5); `doctor` finds old copies |
| More ceremony teaches people to click through, or skip specmaker | One signature on lite |
| The challenge cuts something that was needed | It can't cut protection; the user decides; dropped items stay visible as non-goals |
| The first fitting option isn't the best one | It meets every condition, which is enough. Searching on costs more than it brings |
| Scanners find nothing but the code is weak | `security` reviewer for risky work; the report doesn't claim more |
| Impact analysis misses something | Regression checks, reviewers, verifier |
| A wrong rule in the script blocks everyone | Each rule is tested both ways; errors name the rule |
| Git edge cases: line endings, LFS, submodules, merge queues | Tested in stage 3; the limits are stated in 8.1 |
| Names and users' words stay in the repository | Stated in the guide |

## 15. Proof

**Every release:**

| ID | Test |
|---|---|
| A1 | One skill; people need at most three commands for daily work and five for setup |
| A2 | Lite, spike, docs and roadmap changes finish with one signature; full with N sprints takes N + 1 |
| A3 | Editing or deleting any of these is noticed: decision record, its header, master page, probe note, gate record, verifier report, signer, source code, ledger entry, design review, backlog, accreditation record, sprint file, sign-off time, starting point, settings, quality gates, list of old records |
| A4 | Code changed after sign-off blocks retro, archive and CI. If the work moved to main since, a person can accept what is listed; the limit for a new branch is in X17 |
| A5 | Rejected designs and sprints are recorded, fixed, and then pass CI |
| A6 | A fresh clone with an outside approver list passes; a wrong signer, lost statement, unsigned approval or altered merge fails |
| A7 | Missing, skipped, comment-only and failing tests behave as in section 7 |
| A8 | Every Git case and pull request rule in section 8 |
| A10 | Everything "refused" in 4.4; impact and regression rules; a spike whose answer is missing, unclear or changes features, also when the feature has no row yet, with rows left unchanged or unreviewed; a spike that changes product code |
| A11 | `next` names the expected step for every phase and blocked state. `next`, `check` and `audit` answer the same on another machine |
| A12 | Each refusal of the larger commands, and a sprint with a gap, a deviation and a failed verification |
| A13 | File and function limits |
| A14 | A design edited after its last review can't be signed; a removed or weakened requirement is listed, also after further edits, and needs acceptance by name, on every track. Before the first agreement or signature, the user's recorded decision to drop it is enough. A review fix, a wording change and an amendment each reach an end |
| A15 | A review-only request creates no change or roadmap row. A design without a confirmed impact analysis is refused. A feature can't take more sprints than its signed row without a person seeing the old and new figure and total |
| A16 | Code edited on main outside any change is listed by `audit`. |
| A18 | A requirement without a goal, consequence or checked option is refused. A challenger's finding must be settled before the design is signed |
| A19 | A new dependency without its security check is refused, and adds the `security` reviewer. An undeclared one is found by the verifier. A failing `security` gate blocks; a missing one and each new ignore line need acceptance by name. A spike always has one reviewer |
| A20 | A design with a blank `Contradictions:` line is refused; a settled one is shown by `sign` |
| A21 | The signature puts every approved block into the master word for word and leaves the rest unchanged, except the script's own lines; an accepted departure shows as a known difference; it refuses when a block has changed since, a link breaks or an ID repeats. Each block says whether it is built. Dropped changes leave the master as it was before them and don't satisfy `Needs`. After a merge, `update` gives the same lines as doing both in order. Every kind passes `check` and returns to ideate |
| A22 | After deleting `specmaker/`, no link in `docs/design/` is broken, `init` continues from it, no old ID is reused, and an enhancement runs to the end |
| A23 | `init` sets up all four tools, twice without a difference, and changes no setting without asking. A command that writes, except `update` and `uninstall`, is refused on another version line. No command rule lets `sign`, `approvers add`, `init`, `update` or `uninstall` through. `update` twice changes nothing, and `uninstall` leaves only `specmaker/`, `docs/`, `zensical.toml` and what people wrote themselves. A changed `SKILL.md` is reported |
| A24 | Every section of a record is refused before its turn, and a field missing from 3.6's table fails the rule list check |
| A17 | Breaking each core point C1 to C9 is refused or shown in the audit. For C3, "self-reported" is the accepted result |
| T1 | One skill on each of the four tools: start, new session, after a summary, dispatch a reviewer. Three runs each; at least 2 of 3 succeed and none bypasses an approval. If any tool fails, D8 applies |
| T4 | The same small change, three runs on one tool: fewer model turns than 0.5.0, later no more than the previous release, with every check still run |

**Once:**

| ID | Trial |
|---|---|
| T2 | Real results from pytest, Jest, Go, and Maven or Gradle: IDs, skips and failures are recognised |
| T5 | A fresh agent gets only `docs/design/` and the code, answers ten design questions and plans a small enhancement. Whatever is missing is fixed in the templates |
| A9 | Part B on a copy of a real 0.5.0 project: every living requirement ends up in the master, or is listed as left out with a reason |
| T3 | An outside person audits a finished change using section 10 alone and reaches the right verdict without help |

**No comparison with other tools or plain prompting is planned,** so the documents don't claim to be better than them.

## 16. Order of work

Each stage ends with all tests passing, `ruff check` clean, a fresh review and your approval. A rule
is switched on in the stage that builds its input. New files follow the limits in
11.1 from the start; existing ones are split in stage 8. Until then each stage updates
the old skills' text for the commands it changes.

| Stage | Content |
|---|---|
| 1 | Trials T1, on a small one-skill copy with a stand-in for `next`, and T2; README lists the known 0.5.0 issues. **Done, except T1 on Codex and Antigravity,** which must be installed first |
| 2 | uv project with Python 3.12 and direnv; the libraries of 11.5. Same behaviour except where 11.5 says so, all existing tests pass |
| 3 | Git comparison and test evidence as functions; the probes become tests (7, 8.1, rules 1 and 2 of 8.5). **Done.** Left for later: rewind stopping on a teammate's change (8.4, stage 5), and the speed of `audit` on long histories (stage 6) |
| 4 | Master design and records: format, checks, archive, dropped changes, starting again (3.6). **Done** for full, lite and `docs` changes. Until sprints sign their `code` (5), `gates` records each run's own files, so that a merged change can be dropped; a draft that nobody decided anything on is deleted with a note of the code changed on main, because Git can't tell whose it is. Left for the stage that builds the input: the statuses and names that come from statements, `ask` for a drop, accepted departures as known differences (5), the check that old records were on main in CI (6), the impact confirmation, the content of section 3, and kinds `roadmap` and `spike` (7), `init --site` (9) |
| 5 | Statements, `ask`, `sign`, lite and full, review of design changes, reopening, baseline, rewind (5, 6, 8.1 to 8.4). Test evidence is used by gates and sign-off: accepting gaps, exemptions, the gate record, the `doctor` warning (7). **Done.** With it, what stage 4 had left for this stage: names and dates from statements, `ask` for a drop, accepted departures as known differences. Left for the stage that builds the input: an approver's end date checked against Git, and a mode that was loosened by editing files before the first signature (`audit` and CI, 6); the verifier's instructions in the statement, once `gates` writes them (8); in a statement, the changed roadmap rows, the challenge, the impact confirmation and spikes (7); a requirement dropped after a challenge counting as accepted (7) |
| 6 | `audit`, pull request check, CI workflow (8.5, 9, 10). **Done,** with the end date of a key checked against main, unsigned decisions, and old records on main. `verify` is gone. On main itself, one change is approved and built at a time (N17). Left for the stage that builds the input: requirements kept against a challenge, security checks of dependencies, and roadmap approvals in the report (7), review runs and stops (8), copying the workflow into a project, and the version line in `project.md` (8) |
| 7 | Impact analysis with regression checks, challenge, ordering, one approach with the `security` gate, kinds `roadmap` and `spike` (4). **Done,** with what the earlier stages had left for it. Left for the stage that builds the input: the spike's and the verifier's instructions written by `gates` (8) |
| 8 | One skill, `init`, `update` and `uninstall` for four tools, `next`, larger commands, small files, with the rule list (11). T1 again with the installed command. **Done, except T1 on Codex and Antigravity,** which must be installed first: their rules follow the documentation and are not tried. T1 on Claude Code and OpenCode: 3 of 3 runs succeeded in each of the four cases, and none bypassed an approval. Claude Code ignores the allow rules of a project until a person trusts its folder, so `init` says so. Left for stage 9: the documents of 12.3, the settings of 12.2, `init --site`, the version numbers |
| 9 | Settings, documents, website, trials T3, T4 and T5 (12, Part B). The documents include a guide to every command, step-by-step walkthroughs and example use cases, all well formatted and rich in diagrams, so that newcomers get going quickly. They are part of specmaker's own Zensical website (12.3). **Last step:** only 1.0.0 files and code stay. The old skills, templates, replaced documents and code that only served 0.5.0 go; all documents and version strings say 1.0.0. **Done, except T3,** which needs an outside person, and T1 on Codex and Antigravity. T4, on Claude Code: the same lite change took 36, 38 and 42 model turns on 0.5.0, and 41 and 45 on 1.0; the third run on 1.0 stopped at the signature because nobody was there to sign. So there is **no saving, and no figure is published.** Its first round showed that lite was refused only after the review and the plan; what the design alone shows is now refused before the review. T5: a fresh agent answered most of the ten questions from the design; the gaps went into `guide page-format` and the consistency reviewer's instructions. A9 ran on the 0.5.0 example, not on a project in real use: every requirement and scenario arrived with its wording and ID |

**After 1.0,** for 1.1:

| Stage | Content |
|---|---|
| 1.1, first | A folder for each component, the website, and the move from 1.0 (D28 to D30; 3.6, 11.4, 23). **Done** |

**Open points, settled in the stage named:**

| Open | Stage | If it fails |
|---|---|---|
| One skill works on all four tools (T1) | 1 | Seven skills stay, plus `next` |
| The installed command runs in each tool's sandbox | 8 | That tool needs a stated setting, or is listed as unsupported |
| Each replacing library removes more code than it adds | 2 | It is left out |
| Git edge cases: line endings, LFS, submodules, merge queues | 3 | Settled: see 8.1 |
| Turn savings (T4) | 9 | No figure is published |

---

# Part B: From 0.5.x to 1.0

*Ships as `docs/from-0.5.md`.*

There is no upgrade tool. Finish on 0.5.x, keep the history in Git, start
fresh. 1.0 refuses to work in a 0.x `specmaker/` folder and points to this page.
Old and new files never sit side by side: both versions use the folder name
`specmaker/`, with different formats, so the old one goes before `init` runs.

**The steps at a glance:**

| Step | What you do | Done when |
|---|---|---|
| 1 | Finish or drop all open work on 0.5.x (18.1, 18.2) | `verify` passes on main, and no change is active |
| 2 | Tag that state and **push the tag** (18.3) | `git ls-remote --tags origin` lists it |
| 3 | List removed requirement IDs; copy the approver list (18.3, 18.4) | Both are kept outside `specmaker/` |
| 4 | Remove the old skills, folder and `AGENTS.md` block, then install 1.0 and run `init` (19.1, 19.2) | `doctor` passes; first pull request merged |
| 5 | Add the CI check (19.3) | `audit` is a required check |
| 6 | Write the current design from the tag and the code, area by area (19.4) | No area you need is under "Not covered yet" |
| 7 | Rename tests so that their own names hold the scenario IDs (19.4) | `trace` lists no scenario without a test |
| 8 | Put unfinished features into the new roadmap (19.5) | The `roadmap` change is signed |

**Where 1.0 gets the context of earlier work:** in step 6, from the old specs, decisions
and system map, read from the tag, and from the code they are compared with.
Commit messages aren't used. After that, new work starts from `docs/design/` and the
code. Without the tag only the code is left, and code doesn't say why.

## 17. What breaks

| Area | Change |
|---|---|
| Installation | uv and `init`; `npx skills`, the plugins and `install.sh` end. Python 3.12, fetched by uv |
| Skills, commands, settings | One skill, `specmaker`. `sign` and `audit` replace `accredit`, `approve-plan`, `signoff` and `verify`; the guide lists all commands and settings |
| Design documents | One record per change; the current design is in `docs/design/` |
| Tests | IDs in test **names** and JUnit results. Without them, scenarios are gaps |
| Gates | A `security` gate; without it, each sign-off shows a gap |
| Modes | `terminal` and `chat` become `unsigned` |
| Roadmap | Feature tables. `depends_on` becomes `Needs`, and designs wait for them |
| Backlog | Stories name their `**Design**` sections. Stories and tasks must say what they need. Spike stories become spike features |

## 18. Finish on 0.5.x

Until this is done, don't update the skills: once 1.0 is on specmaker's main branch, the old
update commands no longer work. The last 0.5.x version is specmaker's tag `v0.5.0`.

1. Start nothing new. On every branch, finish and archive each open change, or
    drop it. 0.5.x has no drop command: revert the change's code and delete its folder.
    Where approvals already on main move to the archive or are deleted, `verify --base`
    fails (a known 0.5.0 issue), and an administrator merges knowingly.
    Text of an idea or a draft can be kept elsewhere and used on 1.0.
2. Merge everything to main. `verify` passes there, and no change is active.
3. Tag that commit and push the tag. It keeps the specs, decisions and signed approvals:

    ```bash
    git switch main && git pull
    git tag -a specmaker-0.5-final -m "Last state on specmaker 0.5.x"
    git push origin specmaker-0.5-final
    git ls-remote --tags origin specmaker-0.5-final    # must print a line
    ```

    To check an old approval later, check out the
    tag and run `verify` from specmaker's own tag `v0.5.0`. It needs the approver list,
    which is outside the repository: keep a copy of the 0.5.x one. It is the file that
    `SPECMAKER_ALLOWED_SIGNERS` names, else `~/.config/specmaker/allowed_signers` or
    `/etc/specmaker/allowed_signers`; CI may have its own.

4. List the IDs of requirements that were removed on 0.5.x; the archived delta specs
    name them under `## REMOVED Requirements`.

## 19. Start fresh

Steps 1 and 2 are one pull request.

1. Remove the seven old skills (or the plugin), the `specmaker/` folder and the old
    block in `AGENTS.md` and `CLAUDE.md`. If CI runs `verify`, remove that job and take it off the
    required checks, or later pull requests wait for it forever. An administrator merges, because
    the proof leaves the current files. Move files of
    your own out of `docs/design/`, because `init` stops on them.

    | Installed with | Remove the old skills with |
    |---|---|
    | `npx skills` | `npx skills remove`, then choose the seven `specmaker*` skills; `-g` for a global install |
    | Claude Code plugin | `claude plugin uninstall specmaker@ayuna` |
    | Codex plugin | Its entry in `.codex/config.toml`, or the plugin browser |
    | Antigravity plugin | Its plugin command; `agy plugin --help` lists it |
    | `install.sh` | `install.sh --uninstall` from specmaker's tag `v0.5.0`, with the options used to install |

    Each person also removes global copies on their own machine. Then, on a new branch:

    ```bash
    git switch -c specmaker-1.0
    git rm -r specmaker
    git ls-files --others specmaker    # lists files that Git doesn't track
    ```

    Look at what that lists, keep what you need elsewhere, and delete the rest of the folder:
    `init` stops on files in the old format.

2. Install 1.0 and set it up for the tools you use:

    ```bash
    uv tool install ayuna-specmaker
    specmaker init --tools claude,opencode,codex,antigravity
    ```

    The package is **`ayuna-specmaker`**; the one called `specmaker` is someone else's
    project. Then enter the stack, rules, gates
    and approvers (with display names) again; the old `project.md` in the tag helps. Give the
    test gates a results file, add it to `.gitignore`, and name a `security` gate. Merge
    when `doctor` passes.

3. In a second pull request, add the [check in CI](reference/ci-and-audit.md#run-the-check-on-any-git-host). It works on any Git host. Put the
    approver list in a protected variable of your Git host, so that no pull request can change
    it, and make `audit` a required check. It needs a 1.0 workspace on main, so it
    can't be in the first one.
4. Write the master with one or more `docs` changes: the agent
    reads the old specs, ADRs and system map from the tag, for example
    `git show specmaker-0.5-final:specmaker/system.md` where the project has a system map, and compares them with
    the code. Requirements keep their wording and IDs. What the code no longer does is
    left out and listed with the reason in section 2 of the record. Tests count once the
    ID is in the test's own name; a `covers:` comment no longer does. `trace` lists the rest; rename those tests in a
    pull request of their own, without a change folder, after the `docs` change is archived.
    Reviewers get both texts, and a person signs.
5. Unfinished features go into the new roadmap, under their milestones, through a signed
    `roadmap` change. Leave out needs that were finished on 0.5.x.

Until step 4 covers an area, it stays under "Not covered yet" in the master.

## 20. What you give up

- Old approvals are no longer checked by `audit`; the tag and 0.5.x still can.
- 1.0 doesn't know the IDs of requirements removed on 0.5.x, so it can't refuse
  their reuse. The first `docs` record lists those collected in 18.4, for reviewers of later changes.
- Going back means restoring the tag. Work done on 1.0 can't be read by 0.5.x.

---

# Part C: How it fits together, and why

## 21. Principles

```mermaid
flowchart TB
  H([People]) == "decide: sign" ==> rules
  subgraph judge [Judgement: the model]
    direction LR
    A[Agent:<br/>talks, designs, builds] ~~~ R[Fresh reviewers<br/>and verifier]
  end
  subgraph rules [Rules: the command]
    direction LR
    N[next, guide] ~~~ C[check, gates, archive] ~~~ S[ask, sign, audit]
  end
  subgraph files [Memory: files in Git]
    direction LR
    D[(docs/design/)] ~~~ W[(specmaker/)]
  end
  judge -- "what next?" --> rules
  rules -- "step, guide, or no" --> judge
  judge --> files
  rules --> files
```

1. **One small skill.** No slash commands and no agent files are required. The project
    holds one [Agent Skill](https://opencode.ai/docs/skills/), a `SKILL.md` that OpenCode,
    Claude Code and other harnesses read. The guides of the phases come from the command,
    when their turn comes: `specmaker next`.
2. **Judgement in guides, rules in a script.** The model does conversation,
    drafting and review. A Python command does everything that
    must not depend on a model:
    - phase gates
    - artifact lint
    - the lock on an approved design
    - running quality gates
    - traceability
    - the update of the master design
3. **Files are the memory.** Every decision, finding and verdict is on disk.
    Any session can resume from `status` and the ledger.
4. **Fresh eyes review, humans decide.** Context-free reviewers find the gaps.
    Only a named person can approve a design or a sprint.
5. **Evidence over claims.** Before a person signs a sprint, the script checks:
    - gate results, bound to the content of the code
    - that a test with the scenario's ID in its name passed, from the results file
    - changed files compared with the plan

## 22. Problems that shaped the design

Each row pairs a recurring problem (seen in design-first workflows generally, in
our own audits and tests, or while running specmaker on real projects) with the
decision it led to.

| Problem | Specmaker decision |
|---|---|
| Reviews never converge; reviewers re-open settled decisions; findings with no basis | Every finding cites evidence (`doc:`/`code:`/`absent:`) or is a non-blocking `question`. An append-only ledger is given to reviewers so declined items are not re-raised. After an edit, only the reviewers concerned read it again. A review has three rounds, and only the user allows a fourth. A Blocker or Major names what it breaks, or it blocks nothing. Reviewers report defects only, never improvement ideas, and a fix removes its defect and adds no scope; exploring ideas belongs to the optional lens review in ideate |
| Token cost of reviewer swarms | Presets (2 / 5 / 7 reviewers) chosen by risk; reviewer count stated before dispatch; reports written per reviewer so an interrupted run resumes without repeating work |
| State lost on context compaction; files overwritten across features | Per-change folders; round-numbered reports; script-owned `change.json`; `status` prints the next step |
| No implementation or verification phase after the design | Sprint phase with recorded git base, script-run quality gates, proof of each scenario from the test results, a fresh verifier and a person's signature |
| Reviewer isolation leaks (AGENTS.md injected, parent context visible) | Isolation probe before the first dispatch; partial isolation is recorded in each report; cold-read fallback in a new session instead of a fake review |
| Same model drafts and reviews, sharing blind spots | Optional reviewer model or agent in `project.md`; the model is recorded in each report |
| Long, rule-heavy prompts; resource paths failing on some harnesses | One small `SKILL.md` with the safety rules; everything else is a short guide that `next` prints when its turn comes. Guides come from the installed command, so no harness has to find a folder; few "CRITICAL" markers |
| Too heavy for small changes | Triage: skip / lite / full; lite track skips ideate and writes a shorter record, uses the quick preset, has one signature at the end and a short retro. The script checks the limits of lite and refuses a change that is over them |
| Gates block automation, yet some users want hands-on control | `Mode: guided \| autopilot`; only a person's decisions are absolute: the design with its plan and appetite, each sprint, change requests, rewinds, dropping a change, an amendment over the limit, a looser mode, a new starting point |
| Updating the source of truth is fragile: renames, dropped scenarios, conflicting changes | Section 8 of a record holds whole blocks of the final text, each marked added, modified or removed. The signature copies them in; a second read checks that each is there word for word and that nothing else changed. Requirements have stable IDs that are never used again; a fingerprint of each changed block catches concurrent changes; a feature's `Needs` in the roadmap orders them |
| Parser and archive gaps: fences, hidden headings, text that is never copied, stray files, removals nobody traces, half-written archives | Markdown is read by a standard parser (an unclosed code block is an error); text in no block is an error; pages have fixed groups; `design --lint` checks the master, and `check` checks it as it will be after the change; removed requirements need a `**Removes**` story and retired scenario IDs may not stay in tests or code; archive writes all files or none |
| Ticked checkboxes are not evidence; archive with zero tasks done | Gates run by the script and bound to the code; `ask` and `sign` both check everything again; archive requires all sprints signed |
| Several documents describe one design and contradict each other | One record per change and one master design; nothing is defined twice. A `consistency` reviewer reads every change |
| Decisions and design documents disappear into the archive | Records stay in `docs/design/decisions/`; decisions that are costly to reverse also get a block under Key decisions in the master; a changed block names its record |
| The design is lost when the tool goes, or an old one blocks a fresh start | `docs/design/` is complete without `specmaker/`; `init` starts a new workspace for an existing design and keeps its records as history |
| Ideas that are given up leave folders, plan rows and half-built code behind | A draft is deleted; `ask <id> drop` needs the reason, checks that no code of the change is left, and keeps the record; `new --again` starts the feature again under a new ID |
| No traceability between requirements, tests and code; a skipped test, or an ID in a comment, counted as proof | A test carries the scenario's ID in its name, and `gates` reads in the results files (JUnit XML) which scenarios passed. A missing or skipped one is accepted by name or fixed; a failed one can't be accepted |
| Requirements get weaker over several rounds of review and fixes, and nobody decides it | `check --prepare-review` keeps each reviewed version and lists every difference from the first one, the approved one and the master. Each reviewer marks each item as same, stronger or weaker; one "weaker" stays open until it is restored or a person accepts it by name |
| Code changed after the approval, by a rebase or on another branch, confuses a check that is tied to commit IDs | Every check compares the content of files, never commit IDs. Work of teammates on main isn't counted as the change's own |
| Skills fire in projects that never set them up; users want explicit-only | The skill stops when `next` finds no workspace and the user didn't ask for specmaker by name |
| A gate that relies on "no terminal" can be faked with a pty wrapper, and a sandbox doesn't help (found in our own audit) | `Human gates: signed` (default): `ask` checks everything and leaves one question, and a person answers it with `sign`. Every decision is a statement of what was approved (fingerprints of the design, the plan, the reports, the evidence and the code), SSH-signed (`ssh-keygen -Y`, namespace `specmaker`) and verified against an allowed-signers file outside the repository. Statements form a hash-linked, gap-free chain bound to the change's unique ID and the repository's root commit. `change.json` is only a convenience copy: each step compares it with the statements, and signed evidence that changed later is an error. Hardware (sk) keys need a touch; `audit --base` in CI, with a signer list from CI configuration, is the enforcement point an agent cannot fake. OpenSSH 8.1+ is a hard requirement |
| An agent that cannot ask approves on its own (in a non-interactive run, the question tool was cancelled with "make reasonable assumptions", and the agent recorded an accreditation under the approver named in `project.md`) | In signed mode `sign` refuses to run outside an interactive terminal, and needs the person's key. The skill also says that not being able to ask is never a reason to go on. `unsigned` mode is for trials, and every statement and `status` say so |
| Agents ignore installed skills and improvise from the files ("where are we?" was answered without loading the skill) | `init` writes a managed block into `AGENTS.md` telling agents to run `specmaker next` and to load the skill first |
| Need to fix plans after implementation starts | `amend` reopens the design deliberately; the lock makes accidental edits visible |
| Random change requests mid-implementation create noise and erode the design | Change requests are recorded and parked (`cr add`); a sprint freeze admits only blockers; parked requests are triaged in batches at sprint boundaries by a person (`ask ... request`); class 0–3 decides where a request re-enters; `impact` traces changed requirements to stories, tests and sprints; a rewind takes back only the sprints' own files, with a backup and a new commit; the new approval reopens affected sprints, which must produce fresh evidence; an amendment limit flags a design that no longer fits |
| Spikes found after the design reopen signed-off sprints; the cycle feels endless, and late unknowns undo the speed of agentic coding | Spikes used to exist only as backlog stories, after the lock, and the readiness rule ("every open decision is a Blocker") rewarded guesses over honest questions. Now each design keeps an unknowns register (`U1`…) with a class: resolve, probe, spike or assume. Probes run before the review, where a change is still an edit. What needs real work gets a spike, a change of its own whose only product is an answer; the feature names it under `Needs`, and its design is approved only once that answer is on main. The readiness reviewer accepts registered unknowns and hunts unregistered guesses. Escaped unknowns are recorded (`ledger --kind escaped`), counted by `status`, and fed back by the retro. The full track needs the register, or the reason why there is none |
| The build is more creative than the approved design, most visibly in deployment and configuration work (extra resources, changed values), and it still gets signed | The approved design and plan are the whole scope: anything they do not name is not built, and a missing decision is a question. The File Boundary names files, not folders, and `check` holds backlog tasks to it (before, only a prompt did). Tracked files in folders named like build output count as changes. The verifier compares design and diff in both directions in a Design conformance table; an undeclared difference is a Blocker, a declared deviation a Major. An open Major stops the sprint until a person accepts it by name, and every deviation is shown and signed. An accepted difference from a block of the design is shown in the master as known |
| Agents write code faster than people can review it: one design review became a dozen sprints, a plan could exceed its stated capacity unnoticed, and an agent could retry the same failure for hours | Work is sized by the human effort to review it (XS to L; larger is refused), and the script holds four limits: an appetite in sprints, approved with the design; a sprint capacity; 3 failed attempts; 6 hours on a story, not counting time spent waiting for a person. None of this depends on how fast an agent writes. Before signing, a person has read the code of every M and L story; for smaller ones the evidence is enough. Reaching the last two is a question to the user, never another try. Sizes map to story points for trackers and for teams that keep points. The epic is a roadmap milestone and the feature is the change, so the backlog holds only stories and tasks. |
| Too many separate approvals | Only changes that keep the scrutiny the same: one signature covers the design, the plan and the appetite; on lite, one after the sprint covers everything. Fewer late spikes means fewer amendment rounds, each of which costs a request decision, a new approval and re-signed sprints. A signature per sprint and section-by-section design review are kept on purpose on the full track |
| Existing systems: describe them from their code | Adopt flow: docs-only baseline changes, one capability at a time, with code citations |
| Large designs, configurable root | One page per capability, with nested paths (`billing/invoices`); `--root` and `SPECMAKER_ROOT`; design hygiene guidance in retro |
| Change wording leaks into the design | Section 8 is written in end-state, present tense from the start; retro checks the wording |
| Tickets for teams | `export --format csv\|json` |
| Docs become unreadable to humans | A TL;DR block expected at the top of each record and report (lint warns when it is missing; review enforces it); word budgets; plain-English rules |

Principles specmaker holds to:

- the fresh-context reviewer idea and its rigour
- one master design that builds up over time
- a lightweight footprint that works with any tool
- humans staying in the design loop
- a deterministic update of the master that CI can check

## 23. Gates and system map

What each step needs before the next one starts. Section 5 shows the order of the steps.

| Gate | Enforced by | Human needed |
|---|---|---|
| ideate → propose | Sections 1 to 5 of the record are answered, the impact is confirmed, and the challenger's findings are settled | Agreement (guided mode) |
| propose → accredit | Design checks (the whole record, and the master and system map as they will be); on lite, that nothing in the design needs the full track | Agreement (guided mode) |
| accredit → scrum | Every reviewer the script named has a complete report about this version; every item marked; every Blocker reviewed again or settled in the ledger (never declined) | Agreement (guided mode); docs-only changes are **signed** here |
| design and plan (`ask design`) | The above, plus: weaker items accepted by name; backlog lint (complete story → task tree, sizes, sprint capacity and appetite, coverage, files in the File Boundary and in known components, dependencies, plan); carried Blockers in a story | **Yes, signed.** On lite: agreed in chat (`phase sprint --agreed`), if the change is within the limits of lite |
| sprint-start | Design, plan and appetite unchanged since the approval; the last decision committed; everything that the components of the plan need is complete (4.7); no code that no approved design lists | Only to accept such code (`--accept early-code:all`) |
| sprint (`ask sprint`) | Tasks, deviations, gates and verifier about exactly this code, passing scenarios, no unanswered STOP, design conformance, Majors and gaps accepted by name, lock, boundary (task files and component ownership) | **Yes, signed**, after reading the code of M and L stories. On lite it covers the design too |
| sprint → retro | All planned sprints signed, and their code unchanged; no test or code names a retired scenario; component paths match the system map | No |
| archive | Dependencies archived and complete (4.7), no base drift (any changed block), no references to retired scenarios, the signed text still in the master, written all-or-nothing | Agreement |

**System map.** A repository is either a monorepo of libraries,
tools and applications or a single repo, or one design with its code in several repositories (4.10). The pages `docs/design/<component>/index.md` are the map. Each describes a component of one of four kinds
(library, application, tool, script) with its path (or its implementations, 4.9), its
dependencies on other components of any kind and, for tools and scripts, what it
supports. Its capabilities are the other pages in its folder. A contract library (shared definitions such as `.proto` files) owns
no capability; every component that depends on it uses its contracts. These are pages of
the master, so a change edits them through section 8 like any other page, and the
map, the capabilities and the code move together. `gates` runs the gates of the components a
sprint touches, which stand in `project.md` under `### <component>` or `### <implementation>`, their dependents, the users of any contract it changed, and
the tools and scripts supporting them, each in its own folder. It adds the
`project.md` gates when a shared or unowned file changed, a component in
scope has no gates, or no component changed, runs those marked `(always)` in
every sprint, and runs every gate when the scope is unknown. The `security` gate runs in every sprint that builds product code,
and so does every gate with a results file when section 2 of the record names what must keep working. Components list their contracts
(the files they expose, in any format) and who uses them; a change declares
each contract it alters in its record, a breaking one with a decision and an update
of every user in the same change. With one component the rules between components never apply, and before the
first one is described none of this does.

## 24. Working in any tool

Section 11.4 has the setup, the command rules and the versions of each tool. In addition:

| Concern | Approach |
|---|---|
| Discovery | Standard `<name>/SKILL.md` folders; names match `^[a-z0-9]+(-[a-z0-9]+)*$`; frontmatter limited to `name`, `description`, `license`, `compatibility`, `metadata` |
| Subagents | `guide reviewing` maps the dispatch tool per harness (OpenCode `task`/`subagent`, Claude Code `Agent`, Codex `spawn_agent`, Antigravity `invoke_subagent`) |
| No subagents | Cold-read mode via a new session |
| Reviewer isolation | `doctor --isolation start` prints a canary into the parent agent's context and a probe prompt without it; `check` reads the probe's answer: canary present means the subagent sees the parent conversation (`none`, use cold-read mode); instruction files named means `partial`; otherwise `full`. Only the canary's hash is kept, outside the repository |
| Install check | `doctor`: requirements, the skill, blocks and command rules compared with the installed version, old copies an agent may load instead, workspace setup (approvers, Quality Gates placeholder), and a check of `docs/design/`, and of `roadmap.md` when it exists |
| Project instructions | `init` writes the managed block to `AGENTS.md`, and also to `CLAUDE.md` when one exists, because Claude Code reads `AGENTS.md` only when there is no `CLAUDE.md` |
| Platforms | Linux, macOS and WSL2. Git and OpenSSH 8.1 or newer are required |
| Code | Modules import one way only, a layer order that the tests check |

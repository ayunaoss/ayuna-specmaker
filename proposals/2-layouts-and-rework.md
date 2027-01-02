# Proposal 2: one design site, one or many repositories

> **TL;DR** The design and its implementations can share one repository, or live in independent ones. The rules are
> the same: the design is signed first, a component is built only when everything it needs is complete and up to
> date, and a design change names all rework before anyone signs it. Components and implementations are
> many-to-many. The whole design is in `docs/design/`, with a folder for each component. `docs/` is a Zensical website, and
> `docs/index.md` is its landing page.

- Status: approved, 2027-01-01. All five stages are built, on 2027-01-01 and 2027-01-02 (D28 to D30 and D32 to D40 in `docs/design.md`)
- Replaces D10, and changes D22, D25 and N14 (section 10)
- The three open questions are settled (section 12)
- `docs/design.md` and the other documents change with each stage, so that they always describe what is built

## 1. The problem

| Needed | Today |
|---|---|
| The design in one repository, the code in others | Refused: a component's path must exist in the design's own project |
| One component built in several places, or one place that builds several components | Refused: one path for each component, one component for each path |
| A common part, such as a deployment setup, that others depend on | Only a library can be depended on |
| All component designs signed before building | A design is approved only when what it needs is built |
| Build only on dependencies that are up to date | Any finished version counts, also while its signed rework isn't built |
| A design change names all rework | An interface or a decision that changed reopened nothing. Dependent stories and finished features weren't named. A reopened sprint was listed only after the signature |
| `docs/` as one website, with a landing page that leads to the design | The website is an extra, and shows only `docs/design/` |
| The design of one component in one place | Spread: its block is in `components.md`, its behaviour in `areas/`, its draft contracts in `specmaker/` |
| The design stands on its own | The roadmap and the draft contracts are in `specmaker/` |

## 2. Goals and non-goals

- G1: Both layouts are equal. One set of rules, and the same states, signatures and words.
- G2: Nothing is built on a dependency that is unfinished or out of date.
- G3: Every affected component and implementation is named and decided before a design change is signed.
- G4: `docs/design/` is the one place for the signed design of the whole solution and of each component, in the order it is built.
  The website in `docs/` gives access to both.
- G5: Work in one repository gets no extra step or signature.

**Not goals:** publishing the website, a server, network calls by specmaker, creating or managing repositories, or a design spread over several
repositories. There is one design project.

## 3. Words

| Word | Meaning |
|---|---|
| **Project** | A repository, or a folder in one, with its own `specmaker/` |
| **Design project** | The one that holds `docs/design/` |
| **Component** | A designed part of the solution: an application, library, tool or script |
| **Implementation** | A place where components are built: a project and its folders. It covers one or more components |
| **Revision** | The version of a component's signed design, such as `lib-a r3` |
| **Complete** | Every implementation of a component is signed off against its latest revision |
| **Ready** | Everything that a component needs, directly or not, is complete |

## 4. The design

### 4.1 The design in `docs/design/`, the website in `docs/`

```text
zensical.toml                    the website: title, look, and the navigation
docs/                            the complete website
  index.md                       landing page: your own text, and the list of components
  design/                        everything that is designed and signed
    index.md                     the overall design
    roadmap.md                   milestones, features, spikes and their order    (moved from specmaker/)
    implementations.md           which project builds what                       (new, optional)
    lib-a/
      index.md                   the component: purpose, kind, needs, contracts, structure, state
      parsing.md                 one page per capability: requirements, data, interfaces, flows
      contracts/api.yaml         signed interface files                          (moved from specmaker/)
    deployment-setup/
      index.md
    app-b/
      index.md
      import.md
    decisions/<change>.md        one record per change
  handbook/                      your own pages, if any
specmaker/                       plans, reviews, ledger, approvals, completion records
```

One line separates the two: **specmaker owns `docs/design/`, and the rest of `docs/` is yours.** What is signed is never mixed with what isn't.

**The overall design is `docs/design/index.md`.** It replaces `README.md` there, and keeps its groups: overview, structure, cross-cutting,
technology and deployment, key decisions, and what isn't covered yet. In place of the list of pages it has a table that the script writes, in build order:

```markdown
| Component | Needs | Signed | Built |
|---|---|---|---|
| [lib-a](lib-a/index.md) | none | r3 | r2, rework open |
| [deployment-setup](deployment-setup/index.md) | none | r1 | r1 |
| [app-b](app-b/index.md) | lib-a, deployment-setup | r1 | not yet |
```

**`docs/design/<component>/` is everything about one component.** Its `index.md` takes the component's block from `components.md`, and its other
pages are today's area pages. Every capability belongs to a component. A project with one component has one such folder.

**Decision records stay together** in `docs/design/decisions/`, because one change can touch several components. Each component's `index.md`
links to the records that changed it, and each record links to its components.

**`docs/index.md` is the landing page, and it is yours.** Between two comment lines the script keeps the same table, with links into `design/`, and a link
to the overall design. The text around it can change at any time without a signature. The page isn't part of the design, so nothing in
`docs/design/` links to it. `init` writes a short one if there is none. If there is one, it shows the lines it would add, and asks.

**Rules**

- **Names:** a component can't be called `decisions`, `roadmap`, `implementations` or `index`. All other names are free.
- **Code details leave the design.** The gates of each component and the shared paths are about a repository, so they move to
  `project.md` of the project that holds the code.
- Probe notes stay in `specmaker/`, because they are evidence. The answer itself must be in section 4 of the record.
  `check` refuses one that only points to a note.
- If `specmaker/` is deleted, the design, its order and its contracts are still complete, and so is the website. Plans and proof are lost, as today.

**The website**

- `init` writes `zensical.toml`, and `uvx zensical@<version> serve` shows the site. `--site` goes away.
- **The navigation follows the build order.** Zensical's own order is by name, which puts `app-b` before the `lib-a` that it needs. So the
  script writes the entry "Design" of `nav` between two comment lines. The entries around it, the title and the look are yours. If a
  `zensical.toml` is there already, `init` shows its change and asks.
- **The pages stay plain Markdown.** They can be read on any Git host, and no check, signature or build needs Zensical. Its version is fixed, as today.
- `check` tests the links and the navigation of the design itself. A project can add `zensical build --strict` to its CI, which fails on a broken link anywhere on the site.
- Nothing is published by specmaker. Where the site is hosted is the project's choice.

*Tried on 2027-01-01 with Zensical 0.1.8, which is still a beta:* a sample with this structure builds in strict mode, and the navigation is in build order, with own
entries around it. A contract file in a component's folder is served with the site and can be linked. The comment lines don't show on the page.

**The alternative, `docs/<component>/`,** was considered. Its addresses are shorter. But it mixes signed pages with others, component names could clash with own
pages and with folders of the website, and every rule that protects `docs/design/` today would have to change.

### 4.2 The master shows the latest signed design

"Up to date with the latest signed design" needs one place where that design is. Today the master shows only what is built.

| Option | For | Against |
|---|---|---|
| **A. The master changes when a design is signed,** and each part says if it isn't built yet | One current text. It shows the whole planned solution. Other projects need only one source | Changes D22. Dropping a signed design must put the old text back |
| B. The master changes when the work is archived, as today, and signed designs wait in their records | D22 stays | The latest design has to be put together from several records, in every project |

**Decided: A.** The `index.md` of a component has a line that only the script writes:

```markdown
# lib-a

Signed: r3. Built: r2. Rework: libs
```

- A block that isn't built yet says so, with a link to its record. The text that is still running is in the record of the
  change that built it.
- The master's update, which is checked word for word today, moves from `archive` to the design signature. `archive`
  then only changes the state.
- `ask <id> drop` puts the earlier blocks back, refuses if a later design changed them, and computes rework like any
  other design change.

### 4.3 Dependencies between components

- **`Depends on` may name any kind of component,** so an application can depend on a deployment setup.
- `Uses` names a contract, as today. Both decide the build order.
- `Supports` stays for tools that follow other components. It counts for impact, and not for the order.
- A cycle in `Depends on` and `Uses` together is refused, because no order could satisfy it. The usual cure is a contract library
  that both sides depend on.

### 4.4 Revisions

A component's revision covers its folder, `docs/design/<component>/`, without the lines that the script writes, and the blocks in `docs/design/index.md` that
apply to it. Blocks under Cross-cutting, Technology and deployment, and Key decisions get a line
`Applies to: all` or a list of components; without the line, it is all.

The script counts revisions and keeps the fingerprint of each. A wording-only change keeps the number.

## 5. Implementations

`docs/design/implementations.md` is needed only when a component isn't simply one folder of the same project:

```markdown
| Implementation | Project | Folders | Covers |
|---|---|---|---|
| libs | libs-repo | `libs/lib-a`, `libs/lib-b` | lib-a, lib-b |
| setup-core | infra-repo | `setup` | deployment-setup: DEP-01, DEP-02 |
| setup-app-b | app-b-repo | `deploy` | deployment-setup: DEP-03 |
| app-b | app-b-repo | `src`, `tests` | app-b |
```

- `here` names the design project itself.
- `Covers` names a component, or some of its requirements. Each requirement of a component with a row needs at least one
  implementation. If two cover the same one, both must be finished.
- In a project, a folder belongs to one implementation. That replaces "a path belongs to exactly one component".
- Without the file, each component's `Path` is its one implementation, as in 1.0.

## 6. From design to code

```mermaid
flowchart LR
  subgraph design [Design project]
    R[Roadmap:<br/>components, order, spikes] --> K[Spikes<br/>answered] --> D[Component designs,<br/>reviewed] --> S([Designs signed])
  end
  S --> Q{Everything it needs<br/>complete and<br/>up to date?}
  Q -->|no| W[Wait]
  W --> Q
  Q -->|yes| B[Plan and build<br/>in each implementation] --> V([Sprints signed])
  V --> C[Complete] --> Q
```

### 6.1 Kinds of changes

| Kind | Does | Where |
|---|---|---|
| `code` | Designs and builds, as today | The design and its code are in one project |
| `design` (new) | Designs components that are built later. Signed once, after its review | The design project |
| `build` (new) | Builds a signed design, and decides nothing about it | The project with the code |
| `docs`, `roadmap`, `spike` | As today | The design project |

One repository can use `code` for everything, where each component is designed and built in turn, or `design` and `build` to sign the whole solution first. Separate
repositories use `design` and `build`.

**A `build` change** has a short build file in its change folder: the components and revisions, the file boundary, the test strategy and the
phases, and then its backlog. It has no decisions. If one is missing, the build stops and a change request goes to the design
project. On full, the plan is signed and then each sprint; on lite, one signature at the end.

### 6.2 When something may be signed or built

| Step | Refused unless |
|---|---|
| Sign a design | The designs it needs are signed, or are signed with it. Its spikes are answered |
| Start any sprint | The component is ready. For a `build` change, also: all designs of its milestone are signed (question 2) |
| Ask for a sprint signature, or archive | The component is still ready, and the revision is still the latest |

**Ready is checked through the whole chain.** If app-b needs lib-b and lib-b needs lib-a, app-b waits while lib-a has open
rework, also if lib-b is complete.

**If a dependency changes during a build,** the work stops at the next of these steps. `next` says what it waits for. It goes on
when the rework is done. If the component's own revision changed too, its change is amended first.

### 6.3 Separate repositories

Specmaker makes no network calls. People and CI fetch repositories, and specmaker reads the checkouts.

1. **Connect.** `project.md` of the implementation project names its design project. The place of the checkout on this
   machine comes from `SPECMAKER_DESIGN`, because it differs between people.
2. **Take in the design.** `specmaker design --from <checkout>` copies what this project needs into `specmaker/design/`:
   the overall design, the folders of its components and of what they need, and the signatures. It checks the signatures and records the commit. The copy
   is locked, and it is never a second source. The `docs/` of an implementation project stays its own.
3. **Check that it is current.** The steps in 6.2 compare the copy with the main branch of the checkout, and refuse if there is no
   checkout. Specmaker can't know of commits that nobody has fetched, so it prints the date of the last one it sees.
4. **Build, verify and sign** in the implementation project. The sprint statement also names the components and their revisions.
5. **Report completion.** In the design project, `specmaker complete --from <checkout>` reads the finished change from the main
   branch of that checkout. It checks the signatures, the implementation and the revisions, and copies the statements to
   `specmaker/completions/`. That goes in through a pull request, and needs no new signature.

CI of an implementation project checks out both repositories, and fails if the design moved on. This is the check that counts when
someone's checkout is old.

**In one repository** steps 1 to 3 and 5 don't exist. The script reads the same facts from the archived changes.

### 6.4 Contracts

The signed file in `docs/design/<component>/contracts/` is the one that counts. An implementation names the file that carries it. If that is a copy, the
gates compare the two. If it is generated or in another form, the verifier compares them, and a project can add its own gate.

### 6.5 Existing code in other repositories

Impact analysis and the codebase reviewer get the list of checkouts. Evidence then names the project: `code:app-b-repo:src/session.py:42`.
What can't be read because a checkout is missing is an unknown, never a guess.

## 7. Impact and rework

### 7.1 Between components

When a design change touches a component, the script lists:

- each implementation of that component
- each component that depends on it or uses its contracts, and its implementations
- each component that a changed cross-cutting block, technology or key decision applies to
- changes in progress that build any of these

Section 2 of the record gets a table, and **each row needs an answer:**

| Component | Implementation | Because | Outcome | What, or why not |
|---|---|---|---|---|
| lib-a | libs | its contract `api` changes | rework | New error field |
| app-b | app-b | uses `lib-a/api` | rework | Read the new field |
| tool-c | tools | uses `lib-a/api` | not affected | It ignores unknown fields: code:tools-repo:tool/read.py:30 |

- `not affected` needs evidence. The consistency reviewer checks each one.
- If rework changes what a dependent component offers to others, that one's dependents are added too.
- The user confirms the table before anything is designed, as today. If the design later touches more, it is extended and confirmed again.
- **`ask` and `sign` show the whole table before the decision,** with the sprints and components that open again.

After the signature each `rework` row is open until its implementation is signed off against the new revision. A `not affected` row carries
the earlier completion over to the new revision. The signature covers both.

### 7.2 Inside a change

After an amendment, a signed sprint opens again if one of its stories

- covers a changed requirement, as today
- names a changed decision, block or contract in its `Design` line
- depends on a story that opens again, directly or not

The last two can be answered with `not affected` and the reason. A changed item that no story names is refused until the plan has a
story for it. So a new interface can't pass with the old code.

## 8. Signatures

| Work | One repository | Separate repositories |
|---|---|---|
| Small change, lite | 1, as today | 2: the design, and the build |
| Larger change, full | 1, and 1 for each sprint, as today | 1 for the design, and for each build 1 for its plan and 1 for each sprint |
| Rework in several implementations | As today | The design once, and then each build as above |

The second signature on lite can't be avoided: they are decisions about different repositories, and nothing in one can lock the other.

**Who may sign** is decided by the approver list of each project. The design project accepts a completion only if its signer is on the
design project's own list.

## 9. Audit

- Each project is audited on its own, as today.
- The audit of the design project checks the completion records, and says that the code itself wasn't checked there.
- `audit --with <checkout>`, which can be repeated, also compares each record with the commit it names.
- The report lists components that are complete, those with open rework, and the `not affected` answers with their reasons.

## 10. Earlier decisions that this changes

| ID | Today | Approved |
|---|---|---|
| D2 | Lite has one external sign-off | Stays in one repository. Two across repositories |
| D10 | Monorepo or single repository only | Both layouts. Replaced by your decision of 2027-01-01 |
| D22 | One master in `docs/design/` always shows the built design | It shows the latest signed design, and what isn't built yet |
| D25 | A website for projects that want it, showing `docs/design/` | `docs/` is the website of every design project. Reading and signing still don't need it |
| N14 | A design is signed only when everything it needs is archived on main | It is **signed** when the designs it needs are signed. It is **built** when everything it needs is complete and up to date, which is stricter than today |
| System map | Only a library can be depended on | Any component can |
| System map | A path belongs to one component | A folder belongs to one implementation |
| 8.5, rule 5 | Only an archived change may change the master | A signed design may |

D1, D3, D11, D13 to D15, D18, D21 and D23 stay: `docs/design/` is complete on its own, now with the roadmap and the contracts. N15 stays too: a spike comes first and gives only an answer.

## 11. Limits, and moving from 1.0

- Separate repositories are as current as the last fetch. Only CI on a protected branch closes that gap.
- A completion record proves who signed what. It doesn't prove that the other repository still has that code; `audit --with` does.
- `Needs` in the roadmap and `Depends on` in the components could disagree. `check` refuses that.
- The landing page can say something else than the design, because nobody signs its text. Only its table comes from the script.
- Zensical is a beta. If it changes or ends, the pages remain readable, and only `zensical.toml` has to be replaced.
- The more components share a broad block, the longer the rework table. `Applies to` keeps it short.

**Moving a project:** this needs a new version line, 1.1, because statements get new fields. `update` shows every move and asks first. An open change is
finished before.

| From | To |
|---|---|
| `docs/design/README.md` | `docs/design/index.md` |
| A component in `docs/design/components.md` | `docs/design/<component>/index.md`; its gates and the shared paths go to `project.md` |
| `docs/design/areas/<capability>.md` | `docs/design/<component>/<capability>.md`. Without an owner, a person names the component |
| `docs/design/decisions/` | Stays |
| `specmaker/roadmap.md` | `docs/design/roadmap.md` |
| `docs_dir = "docs/design"` in an existing `zensical.toml` | `docs_dir = "docs"`, with the marked entry in the navigation |

The approved text doesn't change, only its place, and one signature confirms the move. Built components start at `r1`, complete. Old statements stay valid.
Where `Uses` has a cycle today, `update` names it, and it must be resolved before the next design is signed.

**Order of work.** Each stage is useful alone, and needs your approval:

1. **Built.** A folder for each component, the website, and the move from 1.0 (4.1). First, because revisions follow the folders.
   Settled while building: `areas` is a reserved name too; until stage 3 the table shows Component, Kind and Needs; a draft in
   `contracts/` belongs to a contract that its component lists; shared paths and the gates of components still go into a pull request of their own
2. **Built.** Rework (section 7), and ready and up to date (6.2), in one repository.
   Settled while building: a change is outdated when a part that it changes or names changed, or when another signed table says that it must
   follow, and not by every new revision of its component, because two small changes of one application must be able to run side by side (G5, L15);
   revision numbers are counted and not signed; work in progress has rows too; a part that changed and has no story is refused only after
   an amendment. Left for later stages: the check that `Needs` and `Depends on` agree, and the columns Signed and Built of the table
3. **Built.** The signed design on the site, and `design` and `build` changes (4.2 and 6.1).
   Settled while building: on lite the one signature writes the design too; the text from before is kept in `replaced.json`, which the statement
   covers; a `build` change names all designs of a component that wait, or leaves the component to another change; a `code` change can't work on a
   component whose design waits for its `build` change; a `design` change can't remove a component that is built; a drop is refused
   when a later design changed the same text; `update` writes the lines about what is built again after a merge; the table shows Component,
   Needs, Signed and Built. Left for stage 4: `Rework:` names the change that it comes from, and not yet the implementation
4. **Built.** Implementations, many-to-many, in one repository (5).
   Settled while building: the page holds one block for each implementation, because section 8, signing, dropping and the audit work on blocks, and
   the script writes the table of section 5 from them; a covered component has no `Path`; gates belong to the implementation; the table in
   `build.md` has a column Implementation, and two `build` changes can build one component in different places; a story says by
   the requirements and parts that it names which of several components it is about; open work in a removed implementation passes to those that remain.
   Only `here` is accepted under Project. Left for stage 5: other projects, and who carries a contract that several
   implementations share. Still missing: the check that `Needs` and `Depends on` agree
5. **Built.** Separate repositories and their audit (6.3 to 6.5, and 9).
   Settled while building: two variables say where the checkouts are, `SPECMAKER_DESIGN` and `SPECMAKER_PROJECTS`; a copy is outdated only by a newer signed
   design, not by reports; a linked project has only `build` changes, and a `code` change is refused for a component that another project also builds;
   a line `Contracts` in an implementation says where the code has a copy, or a file made from it; a report is refused as a whole while signed work is
   left at the same place. Still missing: the check that `Needs` and `Depends on` agree

## 12. Questions, settled on 2027-01-01

| # | Question | Decided |
|---|---|---|
| 1 | May the master show the latest **signed** design, with a mark on what isn't built? It changes D22 | Yes: option A in 4.2 |
| 2 | When may building start: after all designs of the **whole solution** are signed, or of one **milestone**? | The milestone. A solution that must be signed as a whole has one milestone |
| 3 | May a project mix the layouts, with some components beside the design and others in their own repositories? | Yes. It needs no rule of its own, because `here` is just another project |

## 13. Proof

| ID | Test |
|---|---|
| L1 | The same sample solution, built in one repository and in three, ends with the same states and the same master |
| L2 | lib-a has signed rework that isn't built: app-b can't start a sprint. It can once the rework is complete |
| L3 | The same through a component between them |
| L4 | The rework is signed while app-b is being built: its next `ask` and `sprint-start` refuse |
| L5 | An interface and a decision change after a sprint is signed: the sprint opens again, or the plan is refused |
| L6 | A dependent story and a finished dependent component are in the table before the signature |
| L7 | A row without an outcome, or `not affected` without evidence, is refused |
| L8 | One component in two projects: it is complete only when both are |
| L9 | One implementation of two components, where only one has rework: the other stays complete |
| L10 | An application depends on a deployment setup. A cycle through `Uses` is refused |
| L11 | A completion for an old revision, from an unlisted project, or by an unknown signer is refused |
| L12 | No checkout, or an old copy of the design: no sprint starts, and CI fails |
| L13 | `specmaker/` is deleted in every project: design, order and contracts are complete, and the code and its tests are unchanged |
| L14 | A signed design is dropped: the master has its old text, and dependents are listed |
| L15 | After the move, a project in one repository has no new step or signature for a `code` change |
| L16 | The sample solution builds with `zensical build --strict`, and its navigation is in build order, also after a dependency changed |
| L17 | Own pages in `docs/`, and the text outside the marked lines of `docs/index.md` and `zensical.toml`, are the same after every command |
| L18 | A component with a reserved name is refused. `init` changes an existing `docs/index.md` or `zensical.toml` only after a yes |
| L19 | The move from 1.0 keeps every approved block word for word, and no link is broken |
| L20 | An edit of the landing page needs no signature, reopens nothing, and changes no revision |

## 14. What has to change with it

Everything that names `README.md`, `components.md` or `areas/` in `docs/design/`: the code, the CI check and the documents. In detail: `docs/design.md`; `docs/reference/` (`system-map`, `roadmap`, `requests`, `phases`, `tracks`, `project`, `setup`, `existing-code`,
`ci-and-audit`, `commands`, `troubleshooting`); `README.md`, `docs/index.md`, `docs/guide.md`, `docs/words.md`, the walkthroughs and a new use case with separate
repositories; the guides `system-map`, `system-map-page`, `roadmap`, `record`, `impact`, `amending`, `adopting`, `drift`, `page-format`, `stories` and those of the phases;
the skill, the templates and the example project.

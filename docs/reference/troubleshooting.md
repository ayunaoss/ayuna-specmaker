# Troubleshooting

**Most messages are for your agent, not for you.** A check that says `ERROR` or `FAIL` isn't an accident: it found something
that must be settled first. The agent reads the message and corrects its work. That happens several times in every change.

**Stuck? Try this, in this order:**

1. Ask your agent: `/specmaker where are we, and what blocks us?`
2. Run `specmaker status` yourself. It names the next step.
3. Run `specmaker doctor`. It checks the installation, and each line that isn't `PASS` says what to do.
4. Look for the message below. Press Ctrl+F (Cmd+F on a Mac) and search for a few of its words. `...` stands for names that differ.

`<id>` is the name of your change, such as `idle-session-timeout`.

**These you solve yourself**, because the agent may not:

| You see | Do this |
|---|---|
| `a person runs this in a terminal of their own` | Open a normal terminal in the project, and run the command there |
| `no approver is registered`, `is not the key of an approver` | `specmaker approvers add`. If it prints a line for an administrator, that person adds it to the list. If `SPECMAKER_SIGNING_KEY` names another key, unset it |
| You forgot your passphrase | [Replace the key](project.md#a-lost-key-or-passphrase) |
| `command not found` | [Install the command](setup.md#the-command) |
| `STOP: ... has reached its limit` | The agent tried several times without success. Tell it how to go on, or to stop |

## Installation and setup

| Message | Meaning and fix |
|---|---|
| `specmaker: command not found` | Install the command ([setup](setup.md)). If it is installed, run `uv tool update-shell` and start your terminal and agent again |
| `no workspace found` | A person runs `specmaker init` in the project root, or pass `--root path/to/specmaker` |
| `the URL of this project's repository is missing` / `project.md doesn't say where this project's repository is` | It is mandatory. A person gives it with `specmaker init` or `specmaker update`, or writes the line `- Repository: <URL>` under `## Projects` in `project.md`. `none yet` is fine until there is one ([every repository says where it is](repositories.md#every-repository-says-where-it-is)) |
| `OpenSSH ... is too old` / `OpenSSH (ssh-keygen) is required` | Install OpenSSH 8.1+ (`openssh-client` on Linux/WSL2) |
| `the design is laid out as in 1.0` / `the move to the new layout is signed here` | A person runs `specmaker update` in their terminal and signs the move ([from 1.0 to 1.1](setup.md#from-10-to-11)) |
| `project.md records no version line` / `this project is on the version line ...` | The project and the program are of different version lines: run the command that the message names ([update](setup.md#update)) |
| The skill doesn't trigger | Name it (`/specmaker`, in OpenCode `@specmaker`, in Codex `$specmaker`), and run `specmaker doctor`: it compares the skill, the block and the rules with the installed version ([your project](setup.md#your-project)) |

## Signing and approvals

| Message | Meaning and fix |
|---|---|
| `changed after it was approved` | Put the text back, `specmaker amend` to reopen the design on purpose, or for a pure wording fix `specmaker ask <id> design --wording-only` ([accredit](phases.md#accredit)) |
| `the design is not approved` / `the plan changed after it was approved` | `specmaker ask <id> design`, then a person runs `specmaker sign <id>` ([signing](signing.md)) |
| `the user hasn't agreed to the design` | Lite: the user says yes in chat, and the agent runs `specmaker phase <id> sprint --agreed "<their words>"` ([lite track](tracks.md#lite)) |
| `commit the last decision first` | Commit the statement on its own, with the command `sign` printed |
| `nothing was signed, and everything is as it was` | The signature failed, for example because the key was not touched. Run `specmaker sign <id>` again |
| `a person runs this in a terminal of their own` (exit 3) | Working as intended: run `specmaker sign <id>` yourself. Agents must not retry it |
| `decisions are signed here, but no approver is registered` (exit 3) | Set up your key once, in your own terminal: `specmaker approvers add` ([project](project.md)) |
| `belongs to several approvers` | Your key is registered under several names: add `--by <one of them>` |
| `is not the key of an approver` | The key that signs isn't in the allowed signers file: `specmaker approvers list` shows who is; `SPECMAKER_SIGNING_KEY` chooses another key |
| `it was edited by hand` / `was changed after ..., which covers it` | `change.json`, a statement or signed evidence was edited. Restore it from Git; if the decision really changed, ask for a new one |
| `is gone, but ... decided it` / `change.json names ..., which is no valid statement` | A decision was deleted. Restore it from Git; statements are append-only |
| `changed after sprint N, which covers it, was signed` | The signature no longer describes the sprint: run it again, and sign it |
| `a signature was interrupted` / `this is signed already` | The terminal was closed while `sign` ran. A person runs `sign <id>` again: it clears away what was left and asks again, or names what to commit |

## The design and its record

| Message | Meaning and fix |
|---|---|
| `the user hasn't confirmed the impact (section 2)` | Settle section 2 first, then `specmaker impact <id> --confirm "<your words>"` ([ideate](phases.md#ideate)) |
| `section 2 (Impact) doesn't name ...` | The design touches more than you confirmed: extend section 2 and confirm it again |
| `'...' was used before, and an ID is used once` | Give the new change another ID, or start a dropped one again with `specmaker new <id> --again` |
| `requirement header needs an ID` | Write `### Requirement: [AREA-01] Title`. IDs are required |
| `still uses the template prefix AREA` | Replace `AREA` with the capability's prefix from `project.md` Spec Areas |
| `'...' is in ... already: mark it 'Change: modified'` | The block exists in the master: mark it modified, or give it another name |
| `'...' is not in ... under '...', so it can't be modified` | The block's heading must match the master's: a requirement by its ID, anything else by its name |
| `[X-01] was removed by <id>, and its ID is never used again` | Give the requirement a new ID |
| `section N has content, but ideate isn't finished` | Settle sections 1 to 5 with the user first, and move the text aside |
| `contracts/ has drafts, but ideate isn't finished` | The same for drafts of contracts: move them aside until sections 1 to 5 are settled |
| `leaves something open: '...'` / `which leaves the choice to whoever builds it` | Words such as `TBD`, `as needed` or `an appropriate library` leave a decision to the builder. Decide it, or make it an unknown of section 4 |
| `an agent decides nothing; ask the user, and name them` | "Decided by" names the person who decided |
| `needs '- Depends on: <components>', or none` | Each component says what it needs. `none` is an answer |
| `needs the line of the code that does this already` | A change of kind `docs` describes what is there. So each requirement points at the code: `<!-- code:src/session.py:41 -->`. What isn't built yet needs another kind of change |
| `doesn't say where its answer comes from` / `is assumed without a tripwire` | An unknown needs the source of its answer; an assumption, what would show that it is wrong, and who watches that |
| `section 5 needs the line 'No behaviour change: <why>'` | The change says that nobody will see a difference, so it says why. You see it when you sign |
| `no requirement serves G1` | Nothing in the design reaches this goal. Add the requirement, or write why the goal needs none |
| `doesn't say under Because: ...` | The design changed since this row of the rework table was written. Look at the row again: is the answer still right? |
| `docs/design/ must be complete without the folder specmaker/` | The text points at a file in `specmaker/`. Write here what it says |
| `the title and the table under it are written only by the script` | Restore the record's header from Git, or run `specmaker set <id> title "..."`, which writes it again |
| `D1 is costly to reverse: ...` | Compare two options in the record, and add a block that names `<id>/D1` under Key decisions |
| `has the relative link '...'` | A block is read in the record and in the master: name the page, ID or decision in words |
| `belongs to no change of this workspace and is not on the list of old records` | A record was copied or its change folder removed by hand: restore the folder from Git |
| `scenario X has an empty **THEN** step` | Fill in every step; template comments do not count |
| `section N (...) is empty` / `says 'none' without the reason` | Write content, or `none` with the reason |
| `section 8 doesn't answer '<topic>'` | Add a block, or the line `- <Topic>: N/A: <reason>` before the first page |
| `... a docs-only change builds nothing, so it can't retire IDs that tests or code name` | Make it a code change (`specmaker set <id> kind code`); its sprint updates the tests |
| `'Purpose' of ... must be under 'Overview' and have at least 50 characters` | The page of a new capability starts with what the capability is for |
| `heading ... would be hidden from checks` / `code block is never closed` | Use only `#### Scenario:` headings inside a requirement; close every fence |
| `'...' on ... changed since the design was approved` | The design of another change was signed first: `cr add`, `ask <id> request ... --outcome amend`, `amend --cr ...`, update section 8 against the current text, and have it reviewed and approved again ([two changes](requests.md#two-changes-that-touch-the-same-requirement)) |
| `is no permissive licence` | A new library's licence isn't one of the free kind (MIT, BSD, Apache-2.0 and the like). The agent picks another library, or writes the reason in the table: `SSPL-1.0, because ...`. You see the reason before you sign |
| `needs the date of its last release` | The security check of a new library has to show that it is still maintained. The agent looks the date up and writes it under **Maintenance** |

## Reviews

| Message | Meaning and fix |
|---|---|
| `the design was edited after its last review` | Every edit is reviewed: `specmaker check <id> design --prepare-review` names who reviews it |
| `marks '...' as weaker` | Restore the item, or accept it by name: `--accept "weaker:<item>" "<reason>"` ([findings](reviews.md#handle-findings)) |
| `doesn't mark ...` / `must say which version it reviewed` | The reviewer's report is unfinished or about an older version: dispatch a new reviewer |
| `<report> is incomplete (no 'Verdict:' line or no '## Findings')` | The reviewer did not finish: dispatch a new one, or use cold-read mode ([isolation](reviews.md#without-subagents)) |
| `Blocker <report>#G1 is unresolved` | Fix it and have the same reviewer read it again, contest or escalate it in the ledger (`--kind contested\|escalated --ref <report>#G1`), or carry it into the plan (`--kind condition`) |
| `<report> is incomplete: G1 ...`, `goes back to its reviewer` | The finding doesn't say what it breaks, or where it comes from. The same reviewer corrects it once. If it is still unclear then, you decide what becomes of it ([findings](reviews.md#handle-findings)) |
| `Major <report>#G1 is open` | Fix it, and the same reviewer reads it again. Or you leave it with a reason, which the agent records |
| `still says too little about what it breaks, and the user decides` | The reviewer corrected it once, and it is still unclear. Say whether to fix it, carry it into the plan or leave it |
| `put the report back as its reviewer wrote it` / `was taken away` | A report of a reviewer was edited or deleted. Restore it from Git, or undo the edit. A finding ends by a fix or by an entry in the ledger, never in its report |
| `needs its line 'Isolation: full \| partial \| cold-read'` / `its reviewer wasn't a fresh one` | The report doesn't show that its reviewer started without your conversation. A new session writes it again ([isolation](reviews.md#without-subagents)) |
| `... asks the owner: ...` / `the user hasn't said whether the paraphrase ...` | A reviewer has a question for you, or said in its own words what the design proposes. Answer in chat; the agent writes it down |
| `marks ... without a reason` | The reviewer adds a reason for each item in its table |
| `contest a finding with its proof` | The agent thinks that the reviewer is wrong. It has to name the place that shows it |
| `<report>#G1 was found late, and the user decides` | It was there before the last edit, and nobody saw it. Say whether to fix it now, carry it into the plan or, a Major only, leave it ([three rounds](reviews.md#three-rounds-then-you-decide)) |
| `<report>#G1 is to be fixed now` | You decided so. The agent fixes it, and the same reviewer reads it again |
| `no new round yet: only the user changes what the design promises` | The agent edited a goal, requirement, decision or limit. Tell it whether that is right; it records your answer with `ledger --kind fix`, or puts the text back |
| `STOP: this review used its 3 rounds` | Choose one of the printed ways to go on ([three rounds](reviews.md#three-rounds-then-you-decide)) |
| `the last edit isn't about the wording alone` | It changed the meaning of something. `check <id> --prepare-review`, without `--wording-only`, gives it an ordinary round |
| `must say under '## Earlier findings' whether each is fixed or open` | The verifier's report skips findings of the report before. The same verifier adds them |
| `... turns down Blocker ...` | A Blocker is never declined. Fix it, contest it with evidence, or carry it into the plan |
| `is missing: ... writes the verifier's instructions` / `was changed` about a file in `reviews/instructions/` | The script writes these files and compares them. Run the command that the message names, and use a new reviewer |

## The plan: backlog, stories, limits

| Message | Meaning and fix |
|---|---|
| `scenario ... is not covered by any story` | Add the ID to a story's `**Covers**` |
| `size XS is too small for ... file(s)` | Give the story a larger size, or split it. The size says how much there is to review |
| `S2 builds 'app-b', which needs 'lib-a', and S1 builds that` | Plan S1 in an earlier sprint, or write `S1` under **Depends** of S2 |
| `no story changes a file of '...', and this change would mark its design as built` | Add the story that builds it, or design it in a change of its own ([design first](system-map.md#design-first-build-later)) |
| `D1 is new or changed, and no story names it` | The story that builds it names it in its line **Design** |
| `sprint 1 lists S4, which is marked Won't` | Take it out of the plan, or give it another priority |
| `task has no 'files:' boundary` | End the task line with `- files: path/a, path/b` |
| `lite isn't enough, because ...` | The change has something that needs the full track: `specmaker set <id> track full`. After the go-ahead, take it in as a request first (`cr add`, `ask <id> request ... --outcome amend`, `amend --cr ...`), and then set the track |
| `epic E2 (...) has no features` / `feature F3 (...) has no stories` | Complete the tree, or remove the empty epic or feature |
| `XL (8 points) is too large to review safely` | Split the story: by scenario, by layer, or enabler first |
| `sprint 2 holds 11 points, and its capacity is 8` | Move or split stories, or raise `Sprint capacity` in `project.md` if you can really review that much |
| `the plan has 5 sprints, and the agreed appetite is 3` | Cut the plan, or decide the change is worth more: `specmaker set <id> appetite 5` |
| `'<path>' is not in the approved File boundary (section 7 of the record)` | Plan only files the record lists. If the file is needed, add it to the design (`amend` once approved) |
| `File boundary names the folder ...` / `names no file` / `cannot read the File boundary entry ...` | List exact files, each entry opening with the path in backticks; a pattern only for generated output |
| `CR-NNN must be applied first` | A request decided as `amend` is waiting: `amend --cr CR-NNN`, have the design reviewed and approved again, then start the sprint |
| `... amendments are the limit` | Stop and discuss: start again as a new change, or a person signs one more (`ask <id> amend --over-budget --reason "..."`) |
| `removed requirement [X-01] ... has no story` / `**Removes** [X-01], which section 8 of the record does not remove` | Add a story with `**Removes**: X-01` whose tasks delete the code and tests; list only removed IDs |

## Code, sprints and tests

| Message | Meaning and fix |
|---|---|
| `these files differ from what they would be without the change` | Dropping: rewind the sprints, put the files back, or accept one by name ([existing code](existing-code.md)) |
| `the code changed since the gates ran` / `needs the line '- Code: ...'` | Commit, run `specmaker gates <id> N` again, then a new verifier round: the evidence must be about the code being signed |
| `Git can't tell what changed` | Usually a shallow clone: `git fetch --unshallow`. If the starting point is really gone: `specmaker ask <id> baseline --reason "..."`, and sign |
| `STOP: S3 has reached its limit`, or `gates`, or `verifier` | The agent must ask you. Tell it how to go on; it records that with `attempt <id> S3 --resume "..."` |
| `this code was changed, and no signature covers it` | Revert work done ahead of the sprint (or stash unrelated work). If it should stay, accept it: `--accept early-code:all "<reason>"`. `ask design`, `sprint-start` and `archive` all ask this. A `design`, `roadmap` or `spike` change can't accept it |
| `no gate run that can be read is recorded` | Run `specmaker gates <id> N` before asking |
| `gate '<component>/<name>' was not run` / `ran ... but is now ...` | The sprint's scope or a gate command changed since the run (a shared file, a new component file, an edited gate): run `specmaker gates <id> N` again |
| `<file> changed but is outside the sprint's task files` | Revert it, or record it under `## Deviations`. Generated output in `build/`, `dist/` and similar folders belongs in `.gitignore` |
| `Deviations has text outside a bullet` / `cannot read the finding ...` | Use the formats shown in the message: the person who signs would miss text in another form |
| `G1: ... Correct it, or the user accepts it` | Fix the Major and run a new verifier round, or accept it: `--accept finding:G1 "<reason>"` |
| `has no '## Design conformance' table` / `row(s) that do not match the design` | Run a new verifier round with the current persona: it lists what the design fixes and reports every difference as a finding |
| `has no row for ...` / `has no row whose Source is ...` | The verifier skipped a scenario or a part of the design. Run a new verifier round |
| `'Implemented at' must name code that is there` | The verifier names the place as `code:<path>:<line>`, and the file must exist |
| `no test is named, or it isn't called meaningful` | The verifier found no good test, and didn't report that as a finding. Run a new verifier round, after the test is better |
| `N test(s) failed: ...` | A test in the results file failed, so the gate fails, also if its command said that all is well. Fix the code or the test |
| `changed, and in no task of the plan` | For your eyes before you sign: this file changed although no task names it |
| `its test is missing` / `its test was skipped` | Add a test with the ID in its name ([tests](tests.md)), check that the gate names its results file ([project](project.md)), or accept it: `--accept gap:<ID> "<reason>"` |
| `has a failing test; that can't be accepted` | Fix the code or the test |
| `sprint N is active: ... can only be rejected or deferred now` | Working as intended: park the request; triage it at the sprint boundary, or mark it `--blocker` only if continuing would build something wrong |
| `X-01.2 ([X-01] is removed) is still referenced by ...` | Delete or rewrite the listed tests and code; `specmaker trace <id>` shows the Removals table |
| `still empty: ...` | Fill in the fields of the sprint file or the retro; `none` is an answer |

## Several repositories

[One design, several repositories](repositories.md) explains the words. These messages appear only there.

| Message | Meaning and fix |
|---|---|
| `the design moved on since the copy was made` | The design project has a newer signed design. Fetch it, run `specmaker design --from <its folder>` here, and commit |
| `no checkout of it is known here` | specmaker doesn't know where the other repository lies on this computer. Set `SPECMAKER_DESIGN` in a linked project, or `SPECMAKER_PROJECTS` in the design project |
| `the repository of '...' is missing` | The design says that another project builds something, and nobody can find its code. Tell your agent the URL; it adds the line `- <name>: <URL>` under `## Projects` in `project.md` |
| `this project builds the design of '...', so a design change starts there` | This repository only builds. Make the change in the design project |
| `is also built in ..., and a code change builds only here` | Use `--kind design` for it. After your signature each repository builds its part |
| `has built r1 in '...', and r2 is signed` | The design changed before that code was reported. Build the newer design there first; then `complete` reports both |
| `no finished design waits to be built here` | Everything is built, or it belongs to another repository. In a linked project, take in the latest design first |
| `is a copy that only the script writes, and it was edited` | Somebody edited `specmaker/design/`. Restore it from Git, and change the text in the design project |
| `this project has no copy of the design yet` | Run `specmaker design --from <folder of the design project>`, and commit |
| `no implementation in implementations.md of '...' names the project '...'` | The design doesn't say yet that something is built here. A change in the design project adds it. Also check the name after `This project:` in `project.md` |
| `isn't the signed contract '...'` | The copy in the code isn't what you signed. Correct the copy, or change the contract in the design project |
| `is another repository than the one that the copy of the design comes from` or `one name stands for one project` | The checkout has a different history than the one used before. Check the folder that you gave |

## Components, contracts and roadmap

| Message | Meaning and fix |
|---|---|
| `needs at least one capability: a page <component>/<capability>.md` | An application or library says what it does on a page of its own. Add one in the same change ([components](system-map.md)) |
| `has the page of a capability, and no <component>/index.md` or `needs the block '### Component: ...'` | The first page of a component comes with the page that describes it. The agent adds it to section 8 |
| `has gates of '...', which is no component` | A heading under Quality Gates in `project.md` names a component that isn't there. That is fine until the change that adds it is archived; otherwise correct the name |
| `has a Path, and implementations.md says that it is built in ...` | Only one place says where a component is built. The agent takes the line `Path` out of the component's page, in the same change ([several places](system-map.md#when-a-component-isnt-simply-one-folder)) |
| `... is built nowhere: name it under Covers of an implementation` | `implementations.md` gives each of its implementations only some requirements of this component, and this one is missing. Add it to one of them |
| `... overlap: a path belongs to exactly one implementation` | Two places claim the same folder. Give each its own, or let one implementation cover both components |
| `has gates of '...', which is built in ...: gates belong to the implementation` | Move the gates in `project.md` under a heading with the name of the implementation, in a pull request of its own |
| `removed implementation '...' still exists at ...` | The design no longer has this place, and its files are still there. A sprint deletes them |
| `has nothing that waits to be built in '...'. Its rows are: ...` | The column Implementation of `build.md` is wrong. The agent takes the rows that the message prints |
| `no story about '...' changes a file in '...', and the build file says that it is built there` | The plan leaves out a place that `build.md` promises. Add a story for it, or take that row out |
| `the lines about what is built are out of date` or `the list at its end is not up to date` | Two branches were merged, and each knew only its own signatures. Run `specmaker update`, which writes these lines again, and commit |
| `differs from what the signed designs say` or `isn't the text that '...' signed` | Somebody edited `docs/design/` by hand, or a merge took the wrong side. Restore the page from Git; a change of the text needs a signed design |
| `replaced a design that main has changed since` | Main got another design of the same text. Merge main, and take its text in with `amend` ([two changes](requests.md#two-changes-that-touch-the-same-requirement)) |
| `a later design changed what this one signed` | Dropping can't put the old text back, because newer text stands there. A new change writes the design that is right now, and then this one can be dropped ([drop a change](existing-code.md#drop-a-change)) |
| `replaced.json: isn't what the last signed design covers` | This file in the change folder holds the text from before the design, and only specmaker writes it. Restore it from Git |
| `the list of components in docs/index.md is not up to date` | Somebody edited specmaker's lines in `docs/index.md` or `zensical.toml`. `specmaker update` writes them again; your own text stays |
| `project.md: shared paths ...: edited beside other work; that goes into a pull request of its own` | Shared paths and the gates of a component decide what is checked, so nobody may loosen them together with the work that they check. Take that edit out, and open a second pull request with only it. The name in the message says which part was edited |
| `project.md: its shared paths or the gates of components differ from those in components.md before the move` | During the move from 1.0 to 1.1 someone also edited them. Undo that edit, and make it after the move is merged |
| `... belongs to no component and no shared path` | A file outside every component changed. If it is a new part, `amend` and add its page `<component>/index.md` in section 8 of the record; if it belongs to no part (CI, a README), a person adds it under `## Shared Paths` in `project.md` |
| `(not part of this change: fix it with a change of its own ...)` | A warning: the system map has a problem with a component this change does not touch, so the change is not blocked. Fix the map with a change that modifies or removes that component; `doctor` and `design --lint` report it as an error until then |
| `'Changes' in milestone ... is not read` | A milestone in `roadmap.md` has a `- Goal:` bullet and one table of features ([roadmap](roadmap.md)) |
| `'...' isn't archived yet, and its real result replaces a guess` | The change needs a feature that isn't on main yet. Its design can be signed once that feature's design is signed, but not built. Finish that one first, or correct `Needs` |
| `'app-b' needs 'lib-a', and '...' changes that: name '...' under` `Needs` | A component of this feature waits for another feature, and the roadmap doesn't say so. The agent adds that feature to `Needs` in the row, or adds the row; your signature of the design covers it ([roadmap](roadmap.md)) |
| `... It has no row, so the order of the roadmap doesn't show that ...` | A warning: the other change isn't in the roadmap. You can go on designing; building waits until it is finished |
| `... has a row in roadmap.md that nobody signed` (or `that differs from the one that was signed`) | A `roadmap` change signs it, or the row goes and the feature brings its own |
| `change '...' is active while earlier milestone '...' is open` | A warning: work runs ahead of the plan. Fine if intended; if the earlier work was dropped, take its row out |
| `...: these components need each other through Depends on and Uses, so none could be built first` | A circle of components ([components](system-map.md)). Move what they share, often a contract, into a library that both depend on. After the move from 1.0 this can appear for a circle that was allowed before; a change that takes one direction out comes first |
| `section 2: the table of components lacks ... row(s)` | The design could make finished code wrong in a place that section 2 doesn't name. The message prints the rows; the agent fills in the outcome, and you confirm section 2 again ([rework](system-map.md#rework-when-a-design-changes-and-the-code-is-there-already)) |
| `says 'not affected' without evidence` | The last column must name a file that exists and shows it: `code:<path>:<line>` |
| `not ready: 'app-b' needs 'lib-a' ...` | Something that this component needs isn't complete, so building waits ([when a component can be built](system-map.md#when-a-component-can-be-built)). Finish what the message names, and run the same command again |
| `the design '...' of '...' isn't built yet` | This part has a signed design that waits. A change of kind `build` comes first ([design first](system-map.md#design-first-build-later)) |
| `milestone '...' isn't designed completely` | Building starts when every feature of the milestone has a signed design. Sign the ones that the message names, or move their rows to a later milestone with a `roadmap` change |
| `no finished design waits to be built` | A `build` change needs the signed design of a finished `design` change. To design and build in one, use `--kind code` |
| `the row of '...' isn't its latest signed design` or `has no finished design that waits to be built` | The table in `build.md` is out of date. The agent takes the row that the message prints, or takes the row out |
| `a build file has no section ...` | A `build` change decides nothing. What is missing goes into a change of kind `design` |
| `out of date: '...' changed a design that this change relies on` or `left rework for ...` | Another change was signed since, and this one has to follow: a change request, `amend`, and a new approval ([change requests](requests.md)) |
| `... changed since the last signature, and no story names it in its line **Design**` | After an amendment the plan must build what changed. Name that part in the story that does it, or add one |
| `'...', which a story names, changed in the master since the design was approved` | Another change was archived and altered a text that this plan builds on. Take it in with a change request and `amend` |
| `'...' applies to '...', which is no component` | The line `Applies to:` of a block in `index.md` has a name that isn't there. Correct it, or write `all` |
| `contract '<c>/<k>' changed, but the record does not declare it` / `S1 changes contract ...` | `amend` the design: add `- <c>/<k>: compatible` or `breaking (D<n>)` under Contracts in section 7 |
| `'<user>' uses '<contract>', which this change breaks, but no task changes '<user>'` | Add a story whose tasks update that component in this change |

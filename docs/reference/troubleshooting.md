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
| `OpenSSH ... is too old` / `OpenSSH (ssh-keygen) is required` | Install OpenSSH 8.1+ (`openssh-client` on Linux/WSL2) |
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
| `the title and the table under it are written only by the script` | Restore the record's header from Git, or run `specmaker set <id> title "..."`, which writes it again |
| `D1 is costly to reverse: ...` | Compare two options in the record, and add a block that names `<id>/D1` under Key decisions |
| `has the relative link '...'` | A block is read in the record and in the master: name the page, ID or decision in words |
| `belongs to no change of this workspace and is not on the list of old records` | A record was copied or its change folder removed by hand: restore the folder from Git |
| `scenario X has an empty **THEN** step` | Fill in every step; template comments do not count |
| `section N (...) is empty` / `says 'none' without the reason` | Write content, or `none` with the reason |
| `section 8 doesn't answer '<topic>'` | Add a block, or the line `- <Topic>: N/A: <reason>` before the first page |
| `... a docs-only change builds nothing, so it can't retire IDs that tests or code name` | Make it a code change (`specmaker set <id> kind code`); its sprint updates the tests |
| `'Purpose' of ... must be under 'Overview' and have at least 50 characters` | A new area page starts with what the capability is for |
| `heading ... would be hidden from checks` / `code block is never closed` | Use only `#### Scenario:` headings inside a requirement; close every fence |
| `'...' on ... changed since the design was approved` | Another change was archived first: `cr add`, `ask <id> request ... --outcome amend`, `amend --cr ...`, update section 8 against the current text, and have it reviewed and approved again ([two changes](requests.md#two-changes-that-touch-the-same-requirement)) |

## Reviews

| Message | Meaning and fix |
|---|---|
| `the design was edited after its last review` | Every edit is reviewed: `specmaker check <id> design --prepare-review` names who reviews it |
| `marks '...' as weaker` | Restore the item, or accept it by name: `--accept "weaker:<item>" "<reason>"` ([findings](reviews.md#handle-findings)) |
| `doesn't mark ...` / `must say which version it reviewed` | The reviewer's report is unfinished or about an older version: dispatch a new reviewer |
| `<report> is incomplete (no 'Verdict:' line or no '## Findings')` | The reviewer did not finish: dispatch a new one, or use cold-read mode ([isolation](reviews.md#without-subagents)) |
| `Blocker <report>#G1 is unresolved` | Fix it and have the same reviewer read it again, contest or escalate it in the ledger (`--kind contested\|escalated --ref <report>#G1`), or carry it into the plan (`--kind condition`) |
| `L-00N declines Blocker ...` | A Blocker is never declined. Fix it, contest it with evidence, or carry it into the plan |
| `is missing: ... writes the verifier's instructions` / `was changed` about a file in `reviews/instructions/` | The script writes these files and compares them. Run the command that the message names, and use a new reviewer |

## The plan: backlog, stories, limits

| Message | Meaning and fix |
|---|---|
| `scenario ... is not covered by any story` | Add the ID to a story's `**Covers**` |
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
| `STOP: S3 has reached its limit` | The agent must ask you. Tell it how to go on; it records that with `attempt <id> S3 --resume "..."` |
| `this code was changed, and no signature covers it` | Revert work done ahead of the sprint (or stash unrelated work). If it should stay, accept it: `--accept early-code:all "<reason>"` |
| `no gate run that can be read is recorded` | Run `specmaker gates <id> N` before asking |
| `gate '<component>/<name>' was not run` / `ran ... but is now ...` | The sprint's scope or a gate command changed since the run (a shared file, a new component file, an edited gate): run `specmaker gates <id> N` again |
| `<file> changed but is outside the sprint's task files` | Revert it, or record it under `## Deviations`. Generated output in `build/`, `dist/` and similar folders belongs in `.gitignore` |
| `Deviations has text outside a bullet` / `cannot read the finding ...` | Use the formats shown in the message: the person who signs would miss text in another form |
| `G1: ... Correct it, or the user accepts it` | Fix the Major and run a new verifier round, or accept it: `--accept finding:G1 "<reason>"` |
| `has no '## Design conformance' table` / `row(s) that do not match the design` | Run a new verifier round with the current persona: it lists what the design fixes and reports every difference as a finding |
| `its test is missing` / `its test was skipped` | Add a test with the ID in its name ([tests](tests.md)), check that the gate names its results file ([project](project.md)), or accept it: `--accept gap:<ID> "<reason>"` |
| `has a failing test; that can't be accepted` | Fix the code or the test |
| `sprint N is active: ... can only be rejected or deferred now` | Working as intended: park the request; triage it at the sprint boundary, or mark it `--blocker` only if continuing would build something wrong |
| `X-01.2 ([X-01] is removed) is still referenced by ...` | Delete or rewrite the listed tests and code; `specmaker trace <id>` shows the Removals table |
| `still empty: ...` | Fill in the fields of the sprint file or the retro; `none` is an answer |

## System map, contracts and roadmap

| Message | Meaning and fix |
|---|---|
| `... belongs to no component and no shared path` | A file outside the system map changed. If it is a new part, `amend` and add it to `components.md` in section 8 of the record; if it belongs to no part (docs, CI), add it to the block Shared paths there |
| `(not part of this change: fix it with a change of its own ...)` | A warning: the system map has a problem with a component this change does not touch, so the change is not blocked. Fix the map with a change that modifies or removes that component; `doctor` and `design --lint` report it as an error until then |
| `'Changes' in milestone ... is not read` | A milestone in `roadmap.md` has a `- Goal:` bullet and one table of features ([roadmap](roadmap.md)) |
| `'...' isn't archived yet, and its real result replaces a guess` | The design needs a feature that isn't on main yet. Finish that one first, or correct `Needs` |
| `... has a row in roadmap.md that nobody signed` (or `that differs from the one that was signed`) | A `roadmap` change signs it, or the row goes and the feature brings its own |
| `change '...' is active while earlier milestone '...' is open` | A warning: work runs ahead of the plan. Fine if intended; if the earlier work was dropped, take its row out |
| `only libraries can be code dependencies` | **Depends on** names an application, tool or script. Move the shared code into a library, or use **Supports** for a tool or script |
| `contract '<c>/<k>' changed, but the record does not declare it` / `S1 changes contract ...` | `amend` the design: add `- <c>/<k>: compatible` or `breaking (D<n>)` under Contracts in section 7 |
| `'<user>' uses '<contract>', which this change breaks, but no task changes '<user>'` | Add a story whose tasks update that component in this change |

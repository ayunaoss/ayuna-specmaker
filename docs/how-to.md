# Specmaker HOW-TO

Task-oriented recipes. Each one gives:

- what to type to your coding agent
- what the agent does, and which script commands it runs
- what you get

All examples come from the worked example in
[`examples/acme-notes`](../examples/acme-notes). The
[walkthrough](walkthrough.md) tells the same story as a narrative. The
[tracks walkthrough](walkthrough-tracks.md) shows how one day's requests take
the skip, lite and full tracks, the
[unknowns walkthrough](walkthrough-unknowns.md) follows a full-track change
whose unknowns are settled by a probe and a spike before the approval (§4.3, §19), and the
[system walkthrough](walkthrough-system.md) continues as Acme Notes grows into
several parts with a roadmap (§18, §19).

In the commands below, `S` stands for the `specmaker` command. To paste them as
they are, set:

```bash
S=specmaker
```

- [1. Install](#1-install)
- [2. Talk to specmaker](#2-talk-to-specmaker)
- [3. Set up a project](#3-set-up-a-project)
- [4. Build a feature, end to end (full track)](#4-build-a-feature-end-to-end-full-track)
- [5. Small change (lite track)](#5-small-change-lite-track)
- [6. Tiny fix (skip specmaker)](#6-tiny-fix-skip-specmaker)
- [7. Adopt specmaker in an existing codebase](#7-adopt-specmaker-in-an-existing-codebase)
- [8. Resume after a break or in a new session](#8-resume-after-a-break-or-in-a-new-session)
- [9. Handle review findings](#9-handle-review-findings)
- [10. Control review cost and reviewer model](#10-control-review-cost-and-reviewer-model)
- [11. Review without subagents (cold-read mode)](#11-review-without-subagents-cold-read-mode)
- [12. Tag tests with scenario IDs](#12-tag-tests-with-scenario-ids)
- [13. Handle deviations and change requests](#13-handle-deviations-and-change-requests)
- [14. Human-only tasks](#14-human-only-tasks)
- [15. Export the backlog to Jira, GitHub or Linear](#15-export-the-backlog-to-jira-github-or-linear)
- [16. Check the design against code (drift)](#16-check-the-design-against-code-drift)
- [17. Two changes touching the same requirement](#17-two-changes-touching-the-same-requirement)
- [18. Grow into a system: the system map](#18-grow-into-a-system-the-system-map)
- [19. Plan milestones: the roadmap](#19-plan-milestones-the-roadmap)
- [20. Run specmaker checks in CI](#20-run-specmaker-checks-in-ci)
- [21. Autopilot mode](#21-autopilot-mode)
- [22. Troubleshooting](#22-troubleshooting)
- [23. Command reference](#23-command-reference)

---

## 1. Install

Specmaker has two parts: a command that checks and records, and seven skill
folders that your agent reads.

**Requirements:**

- Linux, macOS or WSL2
- [uv](https://docs.astral.sh/uv/), which installs the command and fetches
  Python 3.12 if you don't have it
- **OpenSSH 8.1+** (`ssh-keygen -Y`), which signs and verifies human approvals.
  macOS ships it; on Linux and WSL2 install `openssh-client`. The installer
  refuses to continue without it.
- Git: specmaker compares Git states to tell which code belongs to a change

**Install the command first**, once per computer, whichever way you add the skills:

```bash
uv tool install git+https://github.com/ayunaoss/ayuna-specmaker
```

If your shell then can't find `specmaker`, run `uv tool update-shell` and
open a new terminal. Use the full name when you install: `specmaker` on PyPI is
an unrelated project.

**Then the skills.** Install **all seven**: every phase skill needs the core
`specmaker` skill beside it. The repository is
[github.com/ayunaoss/ayuna-specmaker](https://github.com/ayunaoss/ayuna-specmaker).

### 1a. With the skills CLI (any agent)

[`npx skills`](https://skills.sh) works for OpenCode, Claude Code, Codex,
Cursor and many more. `bunx skills` also works if you use Bun.

```bash
npx skills add ayunaoss/ayuna-specmaker --skill '*' -a opencode -a claude-code
```

What you get (verified with skills 1.9.0):

```text
.agents/skills/specmaker ... specmaker-sprint     <- real folders (OpenCode, Codex, Cursor read these)
.claude/skills/specmaker -> ../../.agents/skills/specmaker   <- symlinks for Claude Code
skills-lock.json                                  <- lets `npx skills update` / `check` track versions
```

- Without `--skill '*'` the CLI asks which skills to install. Pick all seven;
  `--skill '*'` installs them all.
- Add `-g` for a global install.
- To move to a new release, see [1g](#1g-update); to uninstall, see
  [1f](#1f-uninstall).

### 1b. As a Claude Code plugin

```bash
claude plugin marketplace add ayunaoss/ayuna-specmaker
```

```bash
claude plugin install specmaker@ayuna
```

In a session, use `/plugin marketplace add ayunaoss/ayuna-specmaker`, then
`/plugin install specmaker@ayuna`. The repository root is both the plugin and a
one-plugin marketplace named `ayuna`. `claude plugin validate .` passes on it.

### 1c. As a Codex plugin

The repository is a Codex plugin (`.codex-plugin/plugin.json`) and a
one-plugin marketplace (`.agents/plugins/marketplace.json`):

```bash
codex plugin marketplace add ayunaoss/ayuna-specmaker
```

Then install `specmaker` from the `ayuna` marketplace in the Codex plugin
browser, or enable it per project in `.codex/config.toml`:

```toml
[plugins."specmaker@ayuna"]
enabled = true
```

Codex also reads the plain skills in `.agents/skills/`, so 1a or 1e works
without the plugin.

### 1d. As an Antigravity plugin

The repository is an Antigravity plugin (`.antigravity-plugin/plugin.json`):

```bash
agy plugin install https://github.com/ayunaoss/ayuna-specmaker
```

From a clone, `agy plugin install ../ayuna-specmaker` works too. Antigravity
also reads `.agents/skills/` in the workspace, and `~/.gemini/config/skills/`
globally (1e, `--agent antigravity --global`).

### 1e. From a clone, with install.sh (no Node needed)

```bash
git clone https://github.com/ayunaoss/ayuna-specmaker.git
cd your-project
```

Then pick the line for your agent:

```bash
../ayuna-specmaker/install.sh                             # -> .agents/skills/ (default: OpenCode, Codex, Cursor and others)
```

```bash
../ayuna-specmaker/install.sh --global                    # -> ~/.agents/skills/
```

```bash
../ayuna-specmaker/install.sh --agent claude              # -> .claude/skills/
```

```bash
../ayuna-specmaker/install.sh --agent opencode            # -> .opencode/skills/ (OpenCode-only folder)
```

```bash
../ayuna-specmaker/install.sh --agent antigravity --global  # -> ~/.gemini/config/skills/
```

Useful options:

| Option | Effect |
|---|---|
| `--link` | Symlink instead of copying, so `git pull` in the specmaker repo updates you |
| `--explicit-only` | The agent loads specmaker skills only when you name them; they never auto-trigger. In Claude Code this also stops the core skill from loading a phase skill for you, so name each phase yourself (`/specmaker-propose` and so on) |
| `--dry-run` | Show what would be installed |
| `--uninstall` | Remove the seven specmaker skill folders from the target; other skills in the folder are left alone |

Check the result, whichever way you installed:

```bash
specmaker doctor
```

```text
PASS  python        3.12.16
PASS  openssh       9.6
PASS  git           found
PASS  command       specmaker 0.5.0
PASS  skills        in /home/alex/shop/.agents/skills
WARN  copies        /home/alex/.claude/skills/specmaker is version 0.0.9; an agent may load it instead of 0.5.0: update or remove it
WARN  workspace     no specmaker/project.md here: run `init` in the project root
...
0 failure(s), 2 warning(s)
```

`doctor` checks the requirements, that all seven skills sit side by side at
one version, and other installed copies an agent might load instead. After
`init` it also checks the workspace: approvers for signed gates, the
`AGENTS.md`/`CLAUDE.md` block, and the Quality Gates placeholder. It exits 1 on
any FAIL.

The skills must stay **side by side** in the same folder. The phase skills reach
the shared references through the `specmaker` folder next to them.

Some harnesses, OpenCode 2.x included, hand a skill's text to the agent without
saying where its folder is. Each specmaker skill therefore starts with a short
command that looks in these standard locations, in order:

- `$SPECMAKER_HOME`
- the project's `.opencode/skills`, `.agents/skills` or `.claude/skills`
- the global `~/.config/opencode/skills`, `~/.agents/skills`,
  `~/.claude/skills` or `~/.gemini/config/skills`
- plugin installs: Claude Code, Codex and Antigravity plugin folders

If you install somewhere else (`--target DIR`), set
`SPECMAKER_HOME=/abs/path/to/skills/specmaker` in the environment you start
your agent from.

### 1f. Uninstall

Remove the skills the way you installed them:

| Installed with | Uninstall |
|---|---|
| 1a, the skills CLI | `npx skills remove`, then choose the seven `specmaker*` skills (add `-g` for a global install). `npx skills remove --all` removes every skill the CLI manages, not only these |
| 1b, a Claude Code plugin | `claude plugin uninstall specmaker@ayuna`, and optionally `claude plugin marketplace remove ayuna` |
| 1c, a Codex plugin | Remove the `[plugins."specmaker@ayuna"]` entry from `.codex/config.toml`, or uninstall it in the plugin browser |
| 1d, an Antigravity plugin | Uninstall it with Antigravity's plugin command (`agy plugin --help` lists it) |
| 1e, `install.sh` | `../ayuna-specmaker/install.sh --uninstall`, with the same `--agent`, `--global` or `--target` you installed with; add `--dry-run` to see what it would remove |

`install.sh --uninstall` removes only the seven specmaker folders (copied or
linked), plus links into the specmaker repository that a `git pull` left
dangling. Other skills in the same folder are left alone. If the skills folder
is then empty, it is removed too, along with the default `.agents/` around it.

**What an uninstall leaves, on purpose:**

- **The project's `docs/design/` folder:** the design and every decision record.
  It is ordinary documentation and stays useful without specmaker.
- **The project's `specmaker/` folder:** changes, approvals and the archive.
  Nothing in an uninstall touches it. Remove it yourself
  (`git rm -r specmaker`) only if you are dropping specmaker for good.
- **The block in `AGENTS.md` and `CLAUDE.md`:** delete the lines from
  `<!-- specmaker:start -->` to `<!-- specmaker:end -->`. Without the skills,
  that block tells agents to load a skill that is not there.
- **Two things outside the repository:** the signer list for signed gates
  (`~/.config/specmaker/allowed_signers`, `/etc/specmaker/allowed_signers`, or
  the file named by `SPECMAKER_ALLOWED_SIGNERS`) and the reviewer-isolation
  state in `~/.cache/specmaker/`. Keep the signer list if you may reinstall,
  because it is what verifies signed history. The cache can be deleted freely.

- **The command:** remove it with `uv tool uninstall ayuna-specmaker`.

**Reinstalling** is the same as installing (1a to 1e). Changes made with
this version carry on where they were.
Run `doctor`, then `status`, to confirm.

### 1g. Update

You don't need to uninstall to move to a new release. Coming from 0.5.0 or older,
install the command first (section 1); later, `uv tool upgrade ayuna-specmaker`
updates it. Then update the skills the way you installed them. `doctor` reports it if the two are at different versions.

| Installed with | Harnesses | Update |
|---|---|---|
| 1a, the skills CLI | OpenCode, Claude Code, Codex, Cursor and others | `npx skills update --source ayunaoss/ayuna-specmaker` (add `-g` for a global install). Plain `npx skills update` updates every skill the CLI manages. `npx skills check` shows what is out of date without changing anything |
| 1b, a Claude Code plugin | Claude Code | `claude plugin marketplace update ayuna`, then `claude plugin update specmaker@ayuna` |
| 1c, a Codex plugin | Codex | `codex plugin marketplace upgrade ayuna`, then check the version (below) |
| 1d, an Antigravity plugin | Antigravity | No update command is documented: run `agy plugin install https://github.com/ayunaoss/ayuna-specmaker` again, then check the version (below) |
| 1e, `install.sh` | Any | `git -C ../ayuna-specmaker pull`, then the same install command with `--force`. With `--link`, the pull alone is enough |

Then, for every harness:

1. Start a new agent session, so that it loads the new skill text. In a running
   Claude Code session, `/reload-plugins` does the same for the plugin.
2. Ask the agent to run `doctor`. Its `command` and `skills` lines show what
   is in use, and it warns about an older copy in another folder that an agent might load
   instead.
3. If the skills are committed in your repository, commit the updated folders
   (and `skills-lock.json`), so that the whole team moves together.

Notes per harness:

- **Claude Code:** automatic updates are off by default for third-party
  marketplaces. Turn them on for `ayuna` under `/plugin` → Marketplaces if you
  want them.
- **Codex:** its documentation does not say whether the upgrade also refreshes a
  plugin that is already installed. If `doctor` still shows the old version, run
  `codex plugin add specmaker@ayuna`.
- **Antigravity:** its documentation does not say whether installing again
  replaces the old version. If `doctor` still shows it, uninstall the plugin
  (1f) and install it again.
- **`install.sh`:** `--force` replaces only the seven specmaker folders,
  including any edits you made in them. Pass the options you installed with
  again (`--agent`, `--global`, `--target`, `--explicit-only`).

**What an update leaves alone:** your project's `docs/design/` and `specmaker/`
folders, `AGENTS.md` and `CLAUDE.md`, and the signer list. There is no need to
run `init` again. **Coming from 0.5.0 or older, first finish your open changes
with that version:** this one can't read them, and it doesn't convert their specs. `doctor` names anything that needs a hand, for example a pending
cold-read prompt written by an older version.

## 2. Talk to specmaker

There are no slash commands. You talk to the agent, and it loads the right skill:

- **By name** (most reliable):
  - OpenCode: write `@specmaker` (or `@specmaker-sprint` and so on) in your
    message.
  - Claude Code with skills in `.claude/skills`: `/specmaker`,
    `/specmaker-sprint` and so on.
  - Claude Code with the plugin: `/specmaker:specmaker`,
    `/specmaker:specmaker-sprint` and so on (plugin skills are namespaced).
- **By intent:** the skill descriptions make the agent pick them up when you say
  things like "let's design this feature with specmaker" or "where are we on the
  session change?". If you installed with `--explicit-only`, use names.

Good opening messages:

```text
@specmaker I want to add idle session timeouts to Acme Notes. Tokens never expire today.
@specmaker where are we?
@specmaker-sprint start sprint 2 of idle-session-timeout
@specmaker-retro check identity/session for drift
```

## 3. Set up a project

```text
@specmaker set this project up
```

The agent runs `S init`, which creates:

```text
AGENTS.md        <- a short marked block telling any agent to load the specmaker skill first
docs/design/
  README.md      <- the master design: how the system is now, and the list of its pages
  decisions/     <- one decision record per change: why it is so
specmaker/
  project.md     <- charter template
  changes/  archive/
```

The **master design** in `docs/design/` describes the system as built. Each
capability gets its page under `areas/`, and `components.md` holds the optional
system map (§18). Nobody edits these pages by hand: a change proposes the exact new text
in its record, you approve it, and `archive` copies it in. The format is in
[`record-format.md`](../skills/specmaker/references/record-format.md).
If `docs/design/` already holds other files, `init` lists them and stops: move
them elsewhere first.

The `AGENTS.md` block matters. Without it, agents often answer questions about
`specmaker/` by reading the files directly and skip the skills, and with them
the rules and the script. We observed this in testing with OpenCode. If the
project also has a `CLAUDE.md`, the block is written to both files: Claude Code
reads `AGENTS.md` only when there is no `CLAUDE.md`.
Re-running `init` refreshes the block and never touches the rest of the file.
Use `--no-agents-md` to skip it.

It then fills in `project.md` with you. The section that matters most is
**Quality Gates**: commands that must exit 0 before any sprint can be signed.
The script runs them itself; the agent does not just claim they passed. At least one
of them writes its test results as a JUnit XML file, named after the arrow. The script
reads there which scenarios passed (§12).

```markdown
## Quality Gates

- unit tests: `PYTHONPATH=src python3 -m pytest -q --junitxml=build/tests.xml tests` -> `build/tests.xml`
- byte-compile: `python3 -m compileall -q src`
```

Gate examples for other stacks:

| Stack | Gates |
|---|---|
| Node/TypeScript (Vitest) | ``- test: `npx vitest run --reporter=junit --outputFile=build/tests.xml` -> `build/tests.xml` `` · ``- types: `npx tsc --noEmit` `` · ``- lint: `npx eslint .` `` |
| Python (pytest) | ``- test: `pytest -q --junitxml=build/tests.xml` -> `build/tests.xml` `` · ``- lint: `ruff check .` `` · ``- types: `mypy src` `` |
| Go (gotestsum) | ``- test: `gotestsum --junitfile build/tests.xml ./...` -> `build/tests.xml` `` · ``- vet: `go vet ./...` `` |
| Java (Maven) | ``- verify: `mvn -q verify` -> `target/surefire-reports/*.xml` `` |
| Rust (cargo-nextest) | ``- test: `cargo nextest run --profile ci` -> `target/nextest/ci/junit.xml` `` · ``- clippy: `cargo clippy -- -D warnings` `` |

Keep the results file out of Git (`.gitignore`).

**Register approvers.** Human decisions are SSH-signed by default
(`Human gates: signed`). Each person who may approve designs and
sprints, decide change requests or authorise rewinds registers a public key
once, in their own terminal. The agent never runs this command, or the `sudo`
command below:

```bash
S approvers add --principal alex@example.com --name "Alex Chen" --key ~/.ssh/id_ed25519_sk.pub
```

The design shows the **name**; the e-mail address stays in the signer list and the
signed statement.

Use a **hardware-backed key** where you can (`ssh-keygen -t ed25519-sk`). The
agent may be able to read a normal key file, or use your SSH agent; a
hardware key needs a physical touch for every signature. Then check where the
signer list lives, and protect it:

```bash
S approvers check
```

```text
OpenSSH: 10.0 (need 8.1+)
search order: /etc/specmaker/allowed_signers, /home/alex/.config/specmaker/allowed_signers
allowed signers: /home/alex/.config/specmaker/allowed_signers  [USER-WRITABLE (...)]
  alex@example.com                 Alex Chen                sk-ssh-ed25519@openssh.com   hardware-backed
a person, not the agent, protects it: sudo install -d -m 755 /etc/specmaker && sudo install -m 644 ... /etc/specmaker/allowed_signers
```

A signer list your user can write is a list an agent running as you could add
its own key to. `/etc/specmaker/allowed_signers`, owned by root, is the
protected location. CI should use its own copy (§20).
When a key is lost or someone leaves, end the entry instead of deleting it. It signs
nothing from that day on, and earlier decisions still verify:

```bash
S approvers end --principal alex@example.com --date 2026-12-01
```

`SPECMAKER_ALLOWED_SIGNERS` overrides the search, and
`SPECMAKER_SIGNING_KEY` (or `git config user.signingkey`) selects the private
key used to sign.

Also fill in **Spec Areas** (one requirement-ID prefix per capability, such as
`- SESS: identity/session`), **Review Policy** and **Approvers**. See the filled
example: [`examples/acme-notes/specmaker/project.md`](../examples/acme-notes/specmaker/project.md).

Commit `docs/design/` and `specmaker/`. They are meant to live in the repository
next to the code.

**Naming.** Every phase names things by the specmaker naming guide,
[`skills/specmaker/references/naming.md`](../skills/specmaker/references/naming.md):

- English names, in each language's standard casing
- short, descriptive names without abbreviations
- no repeating the surrounding context
- names that state their result
- functions named `action + context` (`getUserMessages`, `get_user_messages`)
- singular and plural matched

It has a casing table and examples for TypeScript, Python, Go, Java, Kotlin,
C#, Rust, Swift, C++, Ruby, PHP and SQL. Your repository's own rules win. List
the exceptions under `project.md` → Conventions:

```markdown
## Conventions

- Database columns stay camelCase (legacy schema shared with the billing service).
- React components use PascalCase file names (`UserCard.tsx`).
```

The record fixes every new public name, and the sprint uses those names exactly.
The sprint verifier treats a different name as a departure from the design. The
critic reviewer and the verifier flag other naming breaks as Nit, or as Major
when a public API or contract is affected.

## 4. Build a feature, end to end (full track)

### 4.1 Start and triage

```text
@specmaker Tokens in Acme Notes never expire. Security found five-week-old tokens on a
shared laptop that still work. I want sessions to time out.
```

The agent recommends a track and says why: here, **full**, because this changes
security behaviour for every request. It then runs:

```bash
S new idle-session-timeout --title "Idle session timeout"
```

### 4.2 Ideate → sections 1 to 5 of the record

The agent asks **one question at a time** and pushes back on weak points.
Expect questions like these:

```text
Agent: Before choosing a timeout: what is the company's screen-lock policy? If laptops
       lock after 30 minutes but sessions live for 8 hours, the lock is the weaker control.
You:   30 minutes. Security confirmed they want the same.
Agent: Then an idle timeout alone still lets an always-busy token live for weeks if a script
       replays it. Do you also want an absolute lifetime? I'd suggest 12 hours (one working day).
You:   Yes, 12 hours.
```

Decisions go straight into the ledger:

```bash
S ledger idle-session-timeout --kind decision "Idle timeout is 30 minutes ... Absolute lifetime 12 hours."
```

`new` created the change's **decision record**,
`docs/design/decisions/idle-session-timeout.md`. When the shape is clear, the
agent fills its first five sections:

| Section | Holds |
|---|---|
| 1. Why | problem, users, goals, non-goals, success measures, constraints and assumptions |
| 2. Impact | which requirements, contracts and files change, and what must keep working. **You confirm it first** |
| 3. Challenge | every goal, feature and requirement: what happens without it, what simpler option was checked, and whether it stays; `Contradictions:` |
| 4. Unknowns and risks | what is not known yet (`U1`, `U2`…), and what could go wrong |
| 5. Approach | the chosen approach, and the alternatives with why not |

**The impact comes first.** Before anything else is written, the agent shows you what the
change would touch, and puts your answer on record:

```bash
S impact idle-session-timeout --confirm "Yes. Support knows that everyone signs in again."
```

If the design later touches more, `check` names it, section 2 is extended, and you confirm it again.
The tests of what must keep working have to pass in every sprint.

**Then a fresh reviewer, the challenger, argues against what you asked for:** does each goal need to
exist, and is there something simpler? You decide what is dropped and what stays; what you keep goes
into the ledger with your reason (`--kind kept`). For a risky idea, the agent offers more **lenses** (cost,
security, migration and so on).

Sections 6 to 8 stay empty until this is settled: `check` refuses content there.
`S check idle-session-timeout record` checks the rest.

You say "the approach looks right", and the agent runs:

```bash
S phase idle-session-timeout propose
```

### 4.3 Propose → decisions, build plan, changes to the design

```text
@specmaker-propose
```

The agent works in this order:

1. **Section plan:** which pages and requirements change (here, modify `SESS-02`
   and add `SESS-03`), which decisions are open, and whether contracts are needed.
   You confirm the plan.
   **Unknowns, then probes:** before anything that depends on them, the agent
   completes the table in section 4 and recommends a class for each unknown:
   `resolve` (read or ask now), `probe` (a time-boxed experiment now, written to
   `probes/U<n>-<slug>.md`), `spike` (it needs real work: a small change of its own, §19) or `assume`
   (with a tripwire). Probes run before the review and need no approval, so
   their answers shape the design while changing it is still an edit.
   `check <id> design` fails a row without a class or an answer, and a probe
   without an answered note. Details:
   [unknowns.md](../skills/specmaker/references/unknowns.md); a replayed example:
   [the unknowns walkthrough](walkthrough-unknowns.md).
2. **Decisions (section 6):** `D1`, `D2`… with why, who decided and the
   consequences. One that is costly to reverse, here server-side records versus
   self-expiring tokens, compares at least two options and also gets a block under Key
   decisions in the master. You choose. For everything else the agent takes the first
   that fits: what the project uses, the standard library, a maintained tool, own code. A new
   dependency or service is listed with its **security check**: source, known weaknesses, licence,
   reach, pinned version.
3. **Changes to the design (section 8):** the exact new text for the master, block
   by block, pausing for your go-ahead. This includes exact values (30 minutes,
   inclusive bounds) and reason codes. Every requirement has scenarios:

```markdown
## Page: areas/identity/session.md

## Requirements

### Requirement: [SESS-02] Session validity
Change: modified

The system SHALL accept a session token only until the user signs out or the session has
been idle for 30 minutes, and every accepted request SHALL restart the idle period.

#### Scenario: [SESS-02.3] Idle session expires
- **GIVEN** a user whose last request was 30 minutes ago or more
- **WHEN** a request arrives with their token
- **THEN** it is rejected with 401 and reason `session_expired`
```

   Topics this change leaves alone (structure, data, interfaces, flows,
   cross-cutting, technology and deployment) get one line saying so, with the reason.
4. **Build plan (section 7):** the phases, the tests, contracts, rollout, and the
   File Boundary, the list of files the sprints may touch.
5. **Self-consistency pass**, then `S check idle-session-timeout design` and
   `S phase idle-session-timeout accredit`.

Result: [the record](../examples/acme-notes/docs/design/decisions/idle-session-timeout.md)

### 4.4 Accredit → reviews

```text
@specmaker-accredit
```

1. The agent runs `S check idle-session-timeout design --prepare-review`. The script
   keeps this version of the design with its fingerprint, writes a list of
   everything the change alters, and names the reviewers:

   ```text
   round 1, version 9f0c…: 4 item(s) to mark
   list: specmaker/changes/idle-session-timeout/reviews/design-r1-changes.md
     reviewer consistency -> reviews/accredit-r1-consistency.md
     reviewer readiness -> reviews/accredit-r1-readiness.md
     reviewer security -> reviews/accredit-r1-security.md
   ```

2. It tells you how many reviewers will run, and spawns them. They are **fresh
   sessions**: they see only the files, the ledger and the charter, never your
   conversation.
3. Each reviewer reads the whole design and marks every item on the list as **same**,
   **stronger** or **weaker**. That way no requirement gets softer unnoticed, not even
   in the third round of fixes. One "weaker" stays open until the item is
   restored or you accept it by name.
4. The agent walks you through each Blocker or Major, one at a time (see
   [§9](#9-handle-review-findings)). Any edit after a review gets reviewed again.

There is no verdict in this phase. When every finding is settled, the change moves
on, and you decide on the design and the plan together:

```bash
S phase idle-session-timeout scrum
```

A wording fix in a design that is approved already needs one reviewer and one
signature, and no sprint runs again: `S check <id> design --prepare-review --wording-only`,
then `S ask <id> design --wording-only`.

Results: [`reviews/`](../examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/),
[`ledger.md`](../examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/ledger.md)

### 4.5 Scrum → `backlog.md`

```text
@specmaker-scrum sprints are 2 days, capacity about 5 points
```

The agent turns the record's phases into stories. The epic is the roadmap milestone
(§19) and the feature is the change itself, so a backlog needs neither; a large
one may still group its stories under `## E1` and `### F1` headings. Each story
lists the scenario IDs it **covers**, and each task lists its **files**:

```markdown
#### S1 - As a team member, I want idle sessions to end, so that a token left on a shared laptop stops working
- **Covers**: SESS-02.1, SESS-02.2, SESS-02.3
- **Size**: M
- **Priority**: Must
- **Depends**: S3
- [ ] T1.1 Write failing tests for SESS-02.1, SESS-02.2, SESS-02.3 - files: tests/test_session.py - needs: none
- [ ] T1.2 Add `created_at`/`last_seen` ...; implement idle check ... - files: src/notes/session.py - needs: T1.1

## Sprint Plan

| Sprint | Goal | Stories | Points |
|---|---|---|---|
| 1 | Idle sessions expire; active ones keep working | S3, S1 | 4 |
| 2 | No session outlives 12 hours | S2 | 2 |
```

`S check idle-session-timeout backlog` refuses a backlog that:

- isn't a complete tree: a story with no tasks, or an empty group
- has a story larger than L, a sprint over its capacity, or more sprints than
  the appetite
- leaves a scenario uncovered
- has a task without files
- has a story without a `**Depends**` line or a task without `needs:` (`none` is an answer)
- has a dependency cycle, or a dependency planned in a later sprint

**Sizes and limits.** A size is the human effort to review and verify a story,
not the time to write it. Each size has a number of points, so capacity can be
summed and trackers get the number they expect. A team that keeps points writes
`**Points**` instead of `**Size**`.

| Size | XS | S | M | L | XL |
|---|---|---|---|---|---|
| Review effort (a guide) | 2 hours | half a day | a day | two days | more |
| Points | 1 | 2 | 3 | 5 | 8 or 13: refused, split it |

| Limit | Default | Change it |
|---|---|---|
| Appetite: the most sprints a change is worth | 3 (full), 1 (lite) | `S set <id> appetite 4`; signed again once the design is approved |
| Capacity of a sprint | 8 points; 5 on lite | `project.md` → `Sprint capacity`; a backlog may state less |
| Failed attempts at one problem | 3 | `project.md` → `Max failed attempts` |
| Hours of work on one story | 6, without the time spent waiting for a person | `project.md` → `Max hours per story` |

The limits do not depend on how fast the agent writes. They are starting points:
adjust them from what your retros show. Points leave out the effort of writing
code, so if people write much of it, set a capacity that allows for that.

Details: [sizing.md](../skills/specmaker/references/sizing.md).

**One decision starts the build.** Nothing is built until you approve the design, the
complete plan and the appetite, all in one signature. The agent asks:

```bash
S ask idle-session-timeout design
```

```text
To decide: the design and plan of idle-session-timeout
  new or changed: design, plan, appetite
  design file: record
  changes in areas/identity/session.md: modified SESS-02
  ...
  reviews: 1 round(s), preset quick, 4 report(s) in the last one
  sprint 1: S3 (XS, 3 file(s)) Enabler: injectable UTC clock for the session store
  sprint 1: S1 (M, 2 file(s)) As a team member, I want idle sessions to end, ...
  sprint 2: S2 (S, 2 file(s)) As a security officer, I want every session to end ...
  appetite: at most 3 sprint(s)
waiting in specmaker/changes/idle-session-timeout/pending.json: a person runs `specmaker sign idle-session-timeout`
```

`ask` repeats every check first and refuses while anything is open. Something you accept
although a check objects is named, with your reason:
`--accept weaker:SESS-02.1 "29 minutes is enough"`.

You answer in **your own terminal**:

```bash
specmaker sign idle-session-timeout
```

`sign` runs the checks once more, shows the same list, and asks: approve, reject or
cancel. On approve, touch your security key when it blinks. On reject, you say what is
wrong, the design or the plan, and why; the change goes back to that phase.

From then on the design is **locked**. An edit of the record, a probe note or a contract
draft stops the work until it is put back or the design is reopened on purpose (`amend`).
Ticking tasks doesn't count as a plan change. Adding, removing or editing stories, tasks
or the sprint plan does: `ask design` and `sign` again. That shows only what changed, and
no design review runs again.

Each decision is **committed on its own**, before any other work. `sign` prints the
command.

### What a signature covers

`approvals/001-design.json` is a statement of exactly what you approved:

- the fingerprint of every design file, of the plan, and of each reviewer's report
- the appetite, the quality gates, everything you accepted by name
- your name and the time, the change, the repository, and the hash of the statement
  before it

`001-design.json.sig` is your signature over it. Each later step checks the chain:
no gaps, every signature valid, `change.json` equal to what the statements say, no
covered file changed. So editing `change.json`, removing a statement, copying one in from
another change, or replacing a report after you signed is reported as an error.

**Why signatures?** In testing, an agent that could not ask its question (a
non-interactive OpenCode run) approved the design itself, using the name in
`project.md`'s Approvers list. Asking for a typed name at a terminal doesn't
fix that, because any program running under your account can fake a terminal.
Running inside a sandbox doesn't fix it either: fake terminals work inside
sandboxes, and the approval record lives in the project folder the agent may
write. What an agent cannot produce is a signature from a key it can't use.

| You sign | With |
|---|---|
| A design with its plan and appetite; a docs-only change | `ask <id> design` |
| Each sprint (on lite, this one also covers the design) | `ask <id> sprint N` |
| A decision on change requests | `ask <id> request CR-001 --outcome ...` |
| Taking back code | `ask <id> rewind --to ...` |
| Ending a change that was signed or agreed | `ask <id> drop` |
| An amendment over the limit, a looser mode, a lost starting point | `ask <id> amend --over-budget`, `mode unsigned`, `baseline` |

| `Human gates:` | What a decision needs | Can an agent fake it? |
|---|---|---|
| `signed` (default) | `sign` in a terminal, with an SSH key from the allowed signers file | Not with a hardware key (needs a touch). With a software key, only if the agent can read the key or use your SSH agent. In CI against a signer list the agent can't change: no |
| `unsigned` (for trials) | The agent runs `sign --approve --by "<name>"` or `sign --reject "<reason>" --wrong <what> --by "<name>"` after you answered in chat | Yes; it relies on the model obeying. Each statement and `status` say so |

**Where enforcement happens.** On your machine the agent can edit files, so
local checks catch mistakes and detect tampering, but a determined agent
could also edit the signer list if your user can write it. Protect it
(§3), and let **CI be the place that enforces**: `audit --base origin/main`,
run against a signer list that lives in CI configuration (§20).

**Changing modes.** If the `Human gates` line is missing or unreadable, the
script uses `signed`. The stricter of `project.md` and the mode a change started
with applies. Loosening a change is itself a signed decision:
`S ask <id> mode unsigned --reason "..."`.

**Order.** In a sprint, stories are built by their needs, then priority, then their place in the plan;
`sprint-start` prints the order. `check` warns when two stories change the same file and neither
says that it comes second.

Result: [`backlog.md`](../examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/backlog.md)

### 4.6 Sprint → code, evidence, signature

```text
@specmaker-sprint start sprint 1
```

```bash
S sprint-start idle-session-timeout 1    # records where the code stood
```

`sprint-start` refuses if code changed since the last signature that no approved
design lists. Work of teammates that is on main doesn't count.
Code written before its sprint is unplanned work:

```text
specmaker: this code was changed, and no signature covers it:
    src/session.py
  Revert it, or the user accepts it: `sprint-start idle-session-timeout 1 --accept early-code:all "<their words>"`
```

For each story, the agent:

1. writes failing tests with the scenario IDs in their names
2. implements the code
3. runs the tests
4. ticks the tasks
5. logs progress in `sprints/sprint-01.md`

When the same problem has failed three times, or the agent has worked on a story
for six hours (time spent waiting for you does not count), it stops and asks you
instead of trying again (`S attempt <id> S1 --failed "..."`; `gates` counts by itself). Answer with a
hint, a smaller story or a design change; it records your answer with
`--resume` and carries on.

It builds what the approved design names, with the same values, and nothing
else: no extra resource, setting, dependency or option. It changes only the
files the tasks name. If another file must change it asks you first, and
records a deviation (see [§13](#13-handle-deviations-and-change-requests)).

Then it collects evidence:

```bash
S gates idle-session-timeout 1     # runs the Quality Gates and reads which scenarios passed
S trace idle-session-timeout       # scenario -> story -> result -> test
```

A **fresh-context verifier** compares the record with the diff and
the tests, in both directions: is everything the design fixes built with the
same values, and does the design ask for everything that was built? It writes
`reviews/sprint-01-verification.md`, ending with `Verdict: PASS`, and names the code it looked at
(`- Code: <fingerprint>`, printed by `gates`). Code that changes afterwards needs new gates and
a new report. Then the agent asks:

```bash
S ask idle-session-timeout sprint 1
```

```text
To decide: sprint 1 of idle-session-timeout
  stories: S3, S1
  changed files: 3
  a person reads the code of S1 (M): git diff 34a5171959 -- src/notes/session.py tests/test_session.py
```

**Read the code of every M and L story before you sign**, with the `git diff` command
that `ask` prints. `sign` asks for each one whether you did, and without a yes it can't be
approved. For XS and S stories the evidence is enough.

`ask` refuses if:

- a task is open, or a deviation is unresolved
- a gate failed, or the code changed since the gates or the verifier ran
- the verifier said FAIL, or its report has no Design conformance table
- the design was edited, or a file outside the plan changed without being recorded
- a test of a covered scenario failed

and until you accept it by name, with your reason, also if:

| Open | Accept it with |
|---|---|
| a covered scenario whose test is missing or was skipped | `--accept gap:SESS-02.3 "checked by hand on ..."` |
| a Major finding of the verifier | `--accept finding:G1 "..."` |
| a finished story none of whose files changed | `--accept unchanged:S2 "..."` |
| `project.md` names no gate `security` | `--accept security:no-gate "..."` |
| a new line in the ignore file of your scanner | `--accept security:".trivyignore: CVE-2026-1234" "..."` |

`sign` shows all of that, every deviation, and new lines in the ignore files of scanners. It
becomes part of what you sign. If you **reject**, say whether the code or the design is wrong. The
sprint stays active: the code is corrected and checked again, or the design is reopened with
one `amend`.

Results: [`sprints/`](../examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/sprints/),
[`sprint-01-gates.json`](../examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/sprint-01-gates.json),
[`approvals/`](../examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/approvals/),
[`sprint-01-trace.md`](../examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/reviews/sprint-01-trace.md)

### 4.7 Retro → lessons, archive

```text
@specmaker-retro
```

The agent:

1. gathers metrics (points, appetite, wrong sizes, stops, review findings, deviations, gate failures)
2. asks what helped and what hurt
3. proposes exact `project.md` rule edits for you to accept
4. runs `S phase idle-session-timeout retro`, then

```bash
S archive idle-session-timeout --dry-run
# added    README.md: Time
# added    README.md: Sessions live on the server
# modified areas/identity/session.md: Requirement: [SESS-02] Session validity
# added    areas/identity/session.md: Requirement: [SESS-03] Absolute session lifetime
# modified areas/identity/session.md: Session
# modified areas/identity/session.md: SessionStore
# added    areas/identity/session.md: Validating a token
# dry run: nothing written
S archive idle-session-timeout
```

Archive copies the approved blocks of section 8 into the master, then reads it
again: every block must be there word for word, and nothing else may have changed.
The record's header says Built, and the change folder moves to
`specmaker/archive/2026-11-13-idle-session-timeout/`.

Result: [`retro.md`](../examples/acme-notes/specmaker/archive/2026-11-13-idle-session-timeout/retro.md)

## 5. Small change (lite track)

```text
@specmaker Add a "copy link" button to notes. Small change, one component.
```

The agent recommends **lite** and runs `S new copy-note-link --track lite`.
Differences from the full track:

| Full | Lite |
|---|---|
| ideate settles sections 1 to 5 first | skipped; a few questions fill them in propose |
| the record: all fields, and all six topics in section 8 | the same eight sections with fewer fields; structure and interfaces are answered, the other topics when they change |
| 2, 5 or 7 reviewers by preset; `security` also for login, secrets, personal data or payments | consistency and readiness; `security` for a new dependency or service |
| appetite: 3 sprints by default | 1 sprint of at most 5 points |
| you sign the design with its plan, then each sprint | you say yes in chat, and sign **once**, after the sprint |
| retro: metrics table, what helped and hurt, lessons | a short `retro-lite.md`: what shipped, drift, one lesson (or `none: <why>`) |

Before the build, the agent shows you the design, the review and the plan, and asks. Your
answer goes on record in your words:

```bash
S phase copy-note-link sprint --agreed "Yes, build it"
```

That command repeats every check and locks the design. It refuses, and names
`S set copy-note-link track full`, when the change needs more than one sprint of 5
points, has an open question that needs a spike, has a decision that is costly to reverse, changes a contract,
removes a requirement, or touches login, secrets, personal data or payments.

Everything else is unchanged: requirements with IDs, every task naming its files,
gates, test evidence, a fresh verifier and a person who signs. A lite change that
modifies a requirement covers all of that requirement's scenarios in its
backlog, not only the one that changed.

[Skip, lite or full](walkthrough-tracks.md) walks through one day's requests,
one per track, with real output.

## 6. Tiny fix (skip specmaker)

```text
@specmaker typo in the sign-in error message
```

The agent should tell you this does not need a change folder and just fix it.
If the fix changes behaviour the master design describes, the agent says which
requirement and opens a lite change instead. The master changes only through
`archive`.

A skip fix committed while a change waits to start its next sprint makes that
`sprint-start` stop: no design lists that code. Accept it
(`--accept early-code:all "<reason>"`), or revert it. The
[tracks walkthrough](walkthrough-tracks.md) shows both cases.

## 7. Adopt specmaker in an existing codebase

Don't try to describe the whole system at once. Start with the area you are about to
change.

```text
@specmaker we want to start using specmaker. First capture how sessions work today.
```

The agent:

1. runs `S init` and fills `project.md` from what it can see (CI config, test
   command, stack), asking about anything it cannot verify
2. runs `S new baseline-session --track lite --kind docs`: a change of the design that
   builds nothing
3. fills the record. Section 8 adds a page whose requirements describe **current**
   behaviour, citing code in comments:

```markdown
### Requirement: [SESS-02] Session validity
Change: added

The system SHALL accept a session token until the user signs out.
<!-- code:src/notes/session.py:41 -->
```

4. runs the two reviewers and `S ask baseline-session design`; with your signature you
   confirm "yes, that is really how it behaves"
5. goes straight to retro (`S phase baseline-session retro`), then archives

Now `docs/design/areas/identity/session.md` exists, and the next real change
can modify it. The example's page was made this way:
[`baseline-session`](../examples/acme-notes/docs/design/decisions/baseline-session.md).

### Drop a change

**A draft**, on which nobody signed or agreed anything, is deleted with its record, and
the ID is free again. The agent asks you first:

```bash
S archive share-by-mail --dry-run --dropped "Customers use the existing export"
S archive share-by-mail --dropped "Customers use the existing export"
```

**After that**, ending it is a decision that you sign. The record stays, marked Dropped,
and the folder moves to the archive:

```bash
S ask share-by-mail rewind --to change                                 # only if a sprint started: takes its code back; you sign
S ask share-by-mail drop --reason "Customers use the existing export"  # you sign
```

`ask drop` lists files that still differ from what they would be without the change. If one
is a teammate's or another change's work, or others need it, accept it by name:
`--accept unchanged:src/export.py "the fix for the empty file is needed anyway"`.

The master is untouched. If the idea returns later, `S new share-by-mail --again`
starts it as `share-by-mail-2`; its row of the roadmap follows the newest
attempt.

### Start again without `specmaker/`

`docs/design/` is complete without the `specmaker/` folder. If that folder is
gone, `S init` keeps the design as it is and creates a new, empty workspace:

- The records that are there become history. They must be on your main branch
  unchanged. `init` lists them in `specmaker/old-records.json`; don't edit
  that file or the records.
- Records that were never built (neither Built, Settled nor Dropped) are printed. Drop each one
  (`S archive <id> --dropped "<reason>"`) or start it again (`S new <id> --again`).
- Fill in `project.md` again; approvals and backlogs of the old workspace are gone,
  except in the Git history.

This works for a design in the current format only. Older workspaces have no
`docs/design/`, so finish their open changes with the version that made them.

## 8. Resume after a break or in a new session

Everything lives in files, so a fresh session can pick up where the last one
stopped:

```text
@specmaker where are we?
```

```bash
S status
# idle-session-timeout - Idle session timeout
#   track full, phase SPRINT, decisions: signed
#   artifacts: record, backlog.md, retro.md (missing), 2 requirement(s), 3 decision(s), 9 review(s)
#   design: approved by Alex Chen at 2026-11-06T... (approvals/001-design.json)
#   backlog: 2/3 stories, 4/6 tasks, 2 sprint(s) planned
#   appetite: at most 3 sprint(s), 5 points each
#   sprint 1: signed-off by Alex Chen
#   sprint 2: active
#   next: Continue sprint 2 (skill: specmaker-sprint); ...
```

The agent also reads `ledger.md`, so it knows what was decided. A half-written
record keeps its open questions in section 4, and the next session starts from
those.

## 9. Handle review findings

Every finding must cite **evidence**: `doc:`, `code:`, `absent:`, or it is
filed as a `question`. Questions never block. The agent goes through the
Blockers and Majors one at a time, with a recommendation for each:

```text
Agent: Finding 1 of 1 (Major, raised by comprehension and consistency):
       "When both limits pass, the client gets session_lifetime_exceeded, but no
       scenario says so." Evidence:
       doc:docs/design/decisions/idle-session-timeout.md#8.
       Options: FIX (add a scenario to SESS-03), CONTEST, DECLINE (accept the trade-off), ESCALATE.
       I'd FIX it: reason codes are part of the client contract (goal G3).
You:   Decline. Clients do the same thing for both codes.
```

```bash
S ledger idle-session-timeout --kind declined \
  --ref "accredit-r1-comprehension#G1, accredit-r1-consistency#G1" \
  "Precedence stays in the validation flow only: both reasons trigger the same client action."
```

Declined and decided items are in the ledger, and every reviewer reads the
ledger, so the next round won't re-raise them. After an edit,
`check <id> design --prepare-review` names who reviews it: consistency, each reviewer whose
Blocker or Major was fixed, and zoom-out if the preset has it. New defects are hunted
for two re-review rounds at most (`project.md`). What is still open then, you have fixed or
carry into the plan, and `sign` shows it.

**A Blocker is never declined.** Until it is fixed and reviewed again, or settled in the ledger,
the change doesn't move on: `--kind contested` with evidence, `escalated` with your ruling, or
`condition`, which carries it into the plan as a story that names the entry (`L-NNN`). The
ledger is append-only, so the latest entry for a finding stands. The script also refuses
incomplete reports (no `Verdict:` line or no `## Findings`), a report about another version,
one that leaves an item unmarked, and one whose verdict disagrees with its findings.

**"Weaker" is a finding of its own.** When a reviewer marks an item as weaker, restore it, or
accept it by name at the approval: `--accept weaker:SESS-02.1 "<your reason>"`. It stays
on the list until then, however often the text is edited.

## 10. Control review cost and reviewer model

| Preset | Reviewers | Typical use |
|---|---|---|
| quick | consistency, readiness | lite track, docs-only baselines |
| standard | zoom-out, comprehension, critic, consistency, readiness | most full-track changes |
| deep | standard + security + codebase | auth, payments, personal data, migrations, public APIs |

Set the default in `project.md`:

```markdown
## Review Policy
- Default preset: standard
- Max re-review rounds: 2
- Reviewer model: a different model family from the drafting model, when available
```

Lite changes always start with `quick`. For one change, ask for a **stronger** preset:
"use the deep preset for this one" (`S set <id> preset deep`). A weaker one than the
project's default is refused. The script adds `security` to any preset when the record
names a new dependency or service and, on full, when it says that login, secrets,
personal data or payments are touched. The agent always states the reviewer count before
dispatching. Check that number before you say yes.

**What the skills cost in context.** Only the short descriptions of the seven
skills are always loaded, about 1,100 tokens in all. A phase then loads its own
`SKILL.md` plus the shared rules it names first: `conventions.md`, and
`review-protocol.md` for the review phases. No phase loads more than about
6,500 tokens, once. Reviewers load their
own persona file, in their own fresh context. A test holds a ceiling on each
phase's load, so a skill that grows past it gets noticed.

**Different reviewer model in OpenCode (optional).** Define a subagent and tell
specmaker to use it. Create `.opencode/agents/reviewer.md`:

```markdown
---
description: Fresh-context specmaker reviewer. Reads only the files it is given and writes one report.
mode: subagent
model: <provider>/<model>
---
You are a fresh-context reviewer. Follow the persona and rules files named in your prompt exactly.
```

Then add this line to `project.md` under Review Policy:
`- Reviewer agent: reviewer`. OpenCode's permission syntax differs between
versions, so check its agents documentation before adding edit or shell
restrictions. The verifier needs read-only shell access for `git diff`.

## 11. Review without subagents (cold-read mode)

Before the first review in a session, the agent checks that its subagents
really start fresh:

```bash
S doctor --isolation start
```

This prints a random canary (now in the agent's context) and a probe prompt
without it. The agent sends the prompt to one fresh subagent, which writes
what it can see to a file. Then:

```bash
S doctor --isolation check
```

```text
isolation: partial (instruction files visible: AGENTS.md)
Write it into each report header: Isolation: partial
```

If the probe repeats the canary, it sees the parent conversation: the result
is `NONE` (exit 1), and reviews use cold-read mode. Only the canary's hash is
stored, outside the repository, so a reviewer reading files cannot find it.

If your agent cannot spawn subagents, or the isolation probe finds that a
"fresh" reviewer can see your chat, the agent will not review the design in its
own context. Instead it writes the reviewer prompt to a file and asks you to run
it in a new session:

```text
Agent: I can't run an isolated reviewer here. Open a NEW session in this project and send:
       Run the reviewer prompt in specmaker/changes/idle-session-timeout/reviews/pending/accredit-r1-readiness.prompt.md
       Tell me when the report exists.
```

## 12. Tag tests with scenario IDs

A scenario counts as proven when a test **with its ID in the name** passed in the results
file of a quality gate (§3). Write `SESS-02.3`, or `SESS_02_3` where the language allows no
other characters. An ID in a comment or docstring proves nothing, and a skipped test
doesn't either.

```python
def test_idle_session_expires__SESS_02_3(self):
```

```ts
// vitest / jest
it("SESS-02.3 idle session expires", () => { /* ... */ });
```

```java
@Test
void idleSessionExpires_SESS_02_3() { }     // the method's name counts, a @DisplayName may not reach the report
```

```go
func TestIdleSessionExpires_SESS_02_3(t *testing.T) { }
```

```gherkin
Scenario: SESS-02.3 Idle session expires
  # the ID goes into the name: a tag doesn't reach the results file
```

A scenario that only a person can check is accepted by name when the sprint is asked for
approval: `--accept gap:SESS-02.3 "<how it was checked, and by whom>"`.

Before the tests run, `trace` and `coverage` look for the IDs in test files: files whose path
contains `test/`, `tests/`, `__tests__/`, `spec/`, `specs/`, `e2e/`, `it/` or `integration/`, whose name
starts with `test_`, or ends in `test`, `tests`, `spec` or `steps` after a `.`, `_` or `-`, or in `Test` or `Tests`, and `.feature` files:

```bash
S trace idle-session-timeout              # this change's scenarios
S coverage --capability identity/session  # all scenarios of the master
```

## 13. Handle deviations and change requests

**During a sprint, a file outside the plan must change** (for example, a shared
fixture). The agent asks you, then adds it under `## Deviations` in the sprint
file before editing it. `sign` shows you each one, and it becomes part of what you sign:

```markdown
## Deviations
- [x] `tests/conftest.py` - shared FakeClock fixture also used by test_notes.py (L-007)
```

If an undeclared file changed, `ask` refuses:

```text
ERROR   boundary: src/unplanned.py changed but is outside the sprint's task files; revert it
        or record it under '## Deviations' in sprints/sprint-01.md
```

**The build needs a design decision the record did not make.**

- If it is invisible from outside (a private helper's name, the order of internal
  steps), the agent decides and records it as `- [x]`. In deployment,
  configuration and pipeline files no setting counts as invisible.
- If anything is observable, or it contradicts the record or the master, the
  agent stops, records `- [ ] <question>`, and asks you. An open `- [ ]`
  deviation blocks the signature.

### Change requests: when someone asks for something different

Requests that arrive mid-implementation and edit the design straight away are
the main reason spec-driven projects drift. Specmaker handles them in four
steps: **record**, **freeze**, **batch**, and **apply deliberately**. The full
strategy is in
[`skills/specmaker/references/change-requests.md`](../skills/specmaker/references/change-requests.md).

**1. Record it.** It is parked, and nothing else changes.

```text
You:   Support says night-shift teams get signed out mid-shift. The 12-hour lifetime should be
       configurable per team.
Agent: Recorded as CR-001 (parked). Sprint 2 is active and frozen, so it will be triaged with
       the other requests at the sprint boundary. Continuing with T2.2.
```

```bash
S cr add idle-session-timeout --title "Lifetime configurable per team" --by "Support (Priya)" \
  --reason "Night-shift teams get signed out mid-shift"
# CR-001 recorded as PARKED: requests/CR-001.md
# sprint 2 is active and frozen: this request waits for the sprint boundary. Keep building.
```

Mark a request `--blocker` only when continuing would build something known to
be wrong (a legal or security finding, or a requirement that contradicts reality).
Blockers are triaged at once. Everything else waits. During a sprint, the
script refuses to accept a non-blocker into the backlog or design:

```text
ERROR   request: sprint 2 is active: CR-001 can only be rejected or deferred now. ...
```

**2. Triage together at the sprint boundary.** After the signature, the agent goes
through all parked requests (`S cr list`). For each one it fills
`requests/CR-NNN.md`:

- goal fit
- the two questions: does it change observable behaviour, and is it needed
  for the current goals?
- the **class**:
  - 0: implementation detail
  - 1: plan change → backlog
  - 2: design change → amend
  - 3: new scope → defer to a new change
- impact, options, and a recommendation

```bash
S impact idle-session-timeout --reqs SESS-03
```

```text
| Requirement | Scenarios | Stories (sprint: status) | Files (from tasks) | Tests |
|---|---|---|---|---|
| SESS-03 | SESS-03.1 | S2 (S2: signed-off) | src/notes/session.py<br>tests/test_session.py | tests/test_session.py |
...
```

You decide each request: reject, defer, backlog or amend. Several requests
with the same outcome go in one question, which you sign:

```bash
S ask idle-session-timeout request CR-001 --outcome amend --class 2 --reason "Serves G2; night shift exceeds 12h"
```

**3. Take back work the change makes wrong (optional).** You sign that too.

| `ask <id> rewind --to` | Takes back |
|---|---|
| `head` | uncommitted changes only |
| `sprint:N` | sprint N and every later one |
| `change` | all sprints |

`ask` lists each file it restores or deletes. Only files of these sprints are touched:
`specmaker/`, `docs/design/` and teammates' work stay. `sign` first saves everything as it is,
uncommitted work included, in a branch `specmaker-backup/<change>/<timestamp>`. Then it restores
the files and commits. History is not rewritten, and the tasks of these sprints are open again.
A file that another change signed on the same branch goes back to what that change signed.

```bash
S ask idle-session-timeout rewind --to sprint:2 --cr CR-001 --reason "The lifetime is per team now"
specmaker sign idle-session-timeout
# backup branch: specmaker-backup/idle-session-timeout/20261125-083000 (`git checkout <branch> -- <file>` brings a file back)
# sprint 2 is taken back; the tasks are open again
```

It refuses when the sprint is merged already, when another change has signed one of the files
since this work began, or when a teammate changed one of the files on
main. Skip the rewind when existing code can be adapted: the new approval reopens the
affected sprints anyway.

**4. Apply through the design, then approve again.**

```bash
S amend idle-session-timeout --cr CR-001 --to propose --reason "CR-001: per-team lifetime"
```

- Use `--to ideate` when the request changes goals, scope or the solution's
  shape (sections 1 to 5).
- Use `--to propose` for behaviour, interfaces or data inside the same shape
  (sections 6 to 8).

The agent then works through the usual phases:

1. Update only the affected design sections.
2. All reviewers of the preset read the design again, with a list of what changed since
   the approved version.
3. Re-plan the affected stories (`S impact idle-session-timeout` shows what changed).
4. `ask design`, and you sign. On lite, you say yes in chat again.

The approval compares the requirements with the ones that were approved before, and reopens
each signed sprint whose stories cover a changed one. A reopened sprint runs again **before**
any later one, with fresh gates, a new verifier round and a new signature. Its files are
named after the run, such as `sprint-02-run2-gates.json`; the signed ones never change.

A mistake in the design that shows up while you review a sprint needs no request: reject the
sprint, say that the design is wrong, and that decision allows one `amend`.

**Guard rails that keep noise down**

These are in `project.md` → Change Control:

| Setting | Default | Effect |
|---|---|---|
| `Sprint freeze` | `on` | Mid-sprint, only blockers can be accepted |
| `Max amendments per change` | `3` | Beyond it, you sign each one (`ask <id> amend --over-budget --reason "..."`). Repeated amendments usually mean the approach was wrong; consider a new change from ideate |

The script also blocks a few things outright:

- a new sprint while a request decided as `amend` is not yet applied
- retro while any request is still parked or unapplied
- an amendment that neither names its accepted requests (`--cr`) nor follows a rejected
  sprint or design

Retro reports request counts by outcome and source, so you can see where the
churn comes from.

## 14. Human-only tasks

Some tasks need a person: creating a vendor account, rotating a credential, or a
manual accessibility check. Mark them in the backlog:

```markdown
- [ ] T4.3 Create the SSO app registration in the IdP console - files: docs/sso-setup.md - owner: human
```

The agent never ticks these. It asks you to do the task and tick it.

## 15. Export the backlog to Jira, GitHub or Linear

```bash
S export idle-session-timeout --format csv > backlog.csv
```

The first rows (epic and feature come first, then each story followed by its tasks):

```text
id,type,title,parent,points,priority,sprint,covers,depends,status,change,size
E1,Epic,Sessions end when they should,,,,,,,,idle-session-timeout,
F1,Feature,Idle expiry,E1,,,,,,,idle-session-timeout,
F2,Feature,Absolute lifetime,E1,,,,,,,idle-session-timeout,
S3,Enabler,Enabler: injectable UTC clock for the session store,F1,1,Must,1,,,Done,idle-session-timeout,XS
T3.1,Task,Add `Clock` type and `utc_now()` - files: src/notes/clock.py,S3,,,1,,,Done,idle-session-timeout,
...
```

Import the CSV with the tracker's own importer, mapping `parent` to the
epic/parent link. When the backlog has no epic or feature headings, the export
adds the roadmap milestone as the Epic and
the change as the Feature.

| Tracker | `points` go to | `size` goes to |
|---|---|---|
| Azure DevOps | Story Points (Agile), Effort (Scrum) or Size (CMMI) | a tag or custom field |
| GitHub Projects | a number field, such as Estimate | a single-select field, such as Size |
| Jira | Story Points | a label or custom field |

Use `--format json` for scripts. `backlog.md` stays the
source of truth.

## 16. Check the design against code (drift)

Run this when code may have changed outside specmaker: hotfixes, other teams, or
months later.

```text
@specmaker-retro check identity/session for drift
```

1. A cheap signal: `S coverage --capability identity/session` lists
   scenarios of the master that no test names.
2. The agent then reads each area page and its code, one at a time, and
   writes `specmaker/drift-YYYY-MM-DD.md` listing only the differences, with
   `code:path:line` evidence.
3. For each difference, you decide: is the **code** wrong (fix it) or the
   **design** outdated (open a lite or docs-only change)?

The master is never edited directly.

## 17. Two changes touching the same requirement

`S check <id> design` warns you:

```text
WARN    record: [SESS-02] is also touched by open change(s) other-change;
        agree an order (`Needs` in the roadmap) before both are archived
```

Choose an order:

```markdown
| other-change | ... | Must | idle-session-timeout | Changes the same requirement | Low | 1 |
```

The design of `other-change` is then approved only when `idle-session-timeout` is archived. If it
was approved before, `sprint-start` and `archive` refuse it because of **base drift**: the block it
modifies changed underneath it. The agent then records that as a change
request (`cr add`), you decide it as `amend`, and the agent runs `amend --cr`, updates section 8
against the current text, and has it reviewed and approved again. Nothing is lost silently.

**Working in parallel** needs branches, one for each change. Directly on main, a second design
isn't approved while another change is approved and not archived, and no sprint starts while
another change has an active one.

## 18. Grow into a system: the system map

A repository often starts as one library and grows into many libraries,
tools and applications that together make one system. The optional
**system map**, the page `docs/design/components.md`, names those parts (**components**), so
every change shows which parts it touches and no code lands outside a known
part. Without the file, the whole project is one component and nothing in this
section applies. The full rules are in
`skills/specmaker/references/system-map.md`.

| Kind | What it is | Path |
|---|---|---|
| `library` | Reusable code that others import or link | folder |
| `application` | A runnable or deployable product | folder |
| `tool` | A folder of supporting code: setup, configuration, deployment, operation | folder |
| `script` | One file that does one supporting job (`.sh`, `.py`, `.mjs`, `.mts`) | file |

Applications own at least one capability, and so do libraries, except a
contract library (shared definitions, below). Only libraries can
be under **Depends on** (code dependencies). Tools and scripts list the
components they set up or deploy under **Supports**.

**Start a map** in an existing repository with a docs-only change (§7) that
describes what exists. If it adds no requirement, set `S set <id> skip_specs true`. Section 8 of its record holds the page:

```markdown
## Page: components.md

## Shared paths

### Shared paths
Change: added

- `README.md`
- `.github/`

## Components

### Component: lib-a
Change: added

- Kind: library
- Path: libs/lib-a
- Capabilities: area-x/core
- Depends on: none
- Gates:
  - test: `gotestsum --junitfile build/tests.xml ./...` -> `build/tests.xml`

### Component: app-b
Change: added

- Kind: application
- Path: apps/app-b
- Capabilities: area-x/api
- Depends on: lib-a
- Contracts:
  - http: `apps/app-b/openapi.yaml`

### Component: script-d
Change: added

- Kind: script
- Path: scripts/seed.sh
- Supports: app-b
- Uses: app-b/http
```

After `archive`:

```bash
S system --lint
S system --owner libs/lib-a/client.go docs/guide.md
```

```text
== system map: PASS (0 error(s), 0 warning(s))
libs/lib-a/client.go: lib-a
docs/guide.md: UNOWNED
```

**Add a part through a change.** In propose, the agent adds it to section 8 of the
record, next to the other pages:

```markdown
## Page: components.md

## Components

### Component: tool-c
Change: added

- Kind: tool
- Path: tools/tool-c
- Supports: app-b
```

Your approval locks it with the design. `check <id> system` shows the map as
it will be; `impact <id>` adds a Components section (touched components,
those that depend on them, and the tools and scripts supporting them). Every
task file in the backlog and every file a sprint changes must lie in a
component or a shared path, so a new folder needs its component first. Retro
checks the paths exist, and `archive` writes the page
together with the others, all or nothing.

**Gates per component.** `gates <id> N` runs the gates of the components the
sprint's changed files touch, of the users of any contract they change, of
the components that depend on them, and of the tools and scripts that support
them. A folder component's gates run inside its folder, so `./...`
tests only that component, and its results file is looked for there; a script's gates run from the project root. The
`project.md` gates run as well when a shared path or a file outside every
component changed, or a component in scope has no gates of its own. A
whole-repo check that must run in every sprint (a dependency guard, a licence
scan) is a `project.md` gate marked `(always)`:
``- guard (always): `<command>` ``. When the
scope is unknown (no git base, or a component change that does not fit the map), every
gate runs. A component whose folder a later sprint creates is skipped until
then:

```text
note: components in scope: app-b, lib-a, script-d
note: project.md gates run too: no gates of their own: app-b, script-d
--> test: make test
--> lib-a/test: gotestsum --junitfile build/tests.xml ./... (in libs/lib-a)
```

The signature needs a passing run of exactly these gates.

**Contracts.** `Contracts` lists the files a component exposes to others
(an OpenAPI file, a `.proto`, a header, an exports file); specmaker knows only
their paths. Its users are the components that list it under `Uses`, plus a
library's code dependents. A change that alters a contract declares it in
section 7 of its record:

```markdown
### Contracts

- app-b/http: breaking (D3)
```

A breaking contract needs that decision in section 6, and the backlog must update
every user (here `script-d`) in the same change. A backlog task or a sprint
that edits `apps/app-b/openapi.yaml` without that line fails its check (`amend`
the design); a contract the change adds needs no declaration.
`impact <id>` lists each changed contract with its users, and the users' gates
run with the sprint's. Whether a "compatible" change really is compatible is
for review to judge, or for a format-aware tool you add as a gate.

Shared definitions with no behaviour of their own, such as a folder of
`.proto` files and the code generated from them, form a **contract library**:
a library with `Capabilities: none` that lists each definition under
`Contracts`. Components that import the generated code list it under
`Depends on`, which makes them users of every contract in it:

```markdown
### Component: proto
- Kind: library
- Path: proto
- Capabilities: none
- Contracts:
  - greeting: `proto/acme/v1/greeting.proto`
- Gates:
  - breaking: `buf breaking --against '../.git#branch=main,subdir=proto'`
```

The gate runs inside `proto/`, so the git input points one level up and
names the module folder; use your default branch's name.

A breaking edit to `greeting.proto` then needs a decision and a backlog task for
each importer, and the importers' gates run with the sprint's.

[The system walkthrough](walkthrough-system.md) grows Acme Notes from one
service into a library, a contract library, two applications and a tool, with
every step's real output.

A **single repo** works the same way: leave the map out, or list folders
inside it as components when you want those boundaries checked.

## 19. Plan milestones: the roadmap

When an idea takes several changes, or one change needs another, `specmaker/roadmap.md`
says what is built and in which order. A milestone is the epic, and each row a feature:
one change. It works with or without a system map.

```text
@specmaker we want to import files from customers: large ones too, with a report
```

The agent sees that this is more than one feature and, with your yes, starts a change of
kind `roadmap`:

```bash
S new plan-import --kind roadmap --title "Import files"
```

You settle what the features share in sections 1 to 5 of its record, impact first (§4.2),
and agree on the rows:

```markdown
# Roadmap

## Milestone: m1-import
- Goal: files can be imported and checked.

| Feature | What it gives | Priority | Needs | Because | Risk | Sprints |
|---|---|---|---|---|---|---|
| spike-parser-limits | Spike: does the parser stream files over 1 GB? | Must | none | | High | 1 |
| file-import | Import a file | Must | spike-parser-limits | Decides how files are read | Low | 2 |
| import-report | Show what was imported | Should | file-import | Reports on its results | Low | 1 |
```

A fresh reviewer, the challenger, argues against each row. What stays, you sign: `S ask
plan-import design` shows the features, their order and the total number of sprints. After
`S archive plan-import`, `S new spike-parser-limits --kind spike` starts the first one.

**Order.** `S roadmap` works it out from the rows: by milestone, then needs, priority, higher risk
and position. A design can be drafted early, but it is approved only when everything it needs is
archived on main. A need can't be overridden; if it is wrong, the row is corrected.

**Changes** go by signature. A feature's own signature covers its own row, so a new feature may
bring its row along, and one that grew raises its number of sprints; `sign` shows the old and the
new total. The answer of a spike may change the rows that wait for it. Everything else takes
another `roadmap` change, also taking out the rows of a signed `roadmap` change that you drop.
An edit after the signature is refused until it is put back.

`S roadmap` also shows the progress. A milestone is done when all its features are archived. A
warning tells you when work runs ahead of an open milestone; it blocks nothing. The rules are in
[roadmap.md](../skills/specmaker/references/roadmap.md), and the
[system walkthrough](walkthrough-system.md) uses a roadmap from start to end.

### Spikes: a question that needs real work

How does the library behave with your data? Does the vendor's limit hold? When neither reading
nor an hour's probe can tell, a small change of kind `spike` comes first:

```bash
S new spike-parser-limits --kind spike --title "Does the parser stream files over 1 GB?"
```

Its record names what is tried, a limit in hours and money, the exact version, and what each
possible result would change. You say yes in chat, the experiment stays in the change's own folder,
and you sign the answer once. It changes no product code and no page of
the design, and uses no real secrets or customer data.
[The unknowns walkthrough](walkthrough-unknowns.md) shows one.

## 20. Run specmaker checks in CI

Local checks catch mistakes. **CI is where the rules are enforced**, because an agent can't
change the version, the command or the list of approvers there. The job runs one command:

```bash
S audit --base origin/main --allowed-signers <list of approvers>
```

It fails the pull request when, for example:

| Finding | What to do |
|---|---|
| Code differs from what was signed, or no new signature covers it | Run the sprint again in this pull request: `sprint-start <id> <n>`, gates, verifier, `ask` and `sign` |
| A sprint is started and not signed | Finish and sign it |
| A statement on main was changed or lost, or an approved change is gone | Restore the files; statements are never edited |
| Signed code of two changes | One pull request for each |
| Code beside a design that nobody approved yet | Approve the design first, or move the code out |
| Code without a change that touches the files of an open approved change | Do it in that change, or after it |
| The master differs from what `archive` writes | Undo the edit. After a merge of main: revert the archive commit, merge main and archive again |
| Shared paths or gates in `components.md` were edited beside other work | A pull request of their own |
| A new decision is unsigned or signed with a key that ended | Sign it with a valid key |

A checkout may convert line endings (`core.autocrlf`, common on Windows). Signatures cover exact
bytes, so `init` writes `specmaker/.gitattributes`, which switches that off for the workspace. Commit it.

Code without any change, and edits of `project.md` and `roadmap.md`, are listed and don't fail.
Read that list: loosening `project.md` shows there.

**GitHub.** Save this as `.github/workflows/specmaker.yml`:

```yaml
# .github/workflows/specmaker.yml - checks every pull request; make the job "audit" a required check
name: specmaker
on:
  pull_request:
    types: [opened, synchronize, reopened, edited]      # edited: also when the target branch changes
  merge_group:            # only needed with a merge queue
permissions:
  contents: read
jobs:
  audit:
    runs-on: ubuntu-latest
    environment: specmaker        # holds the list of approvers: only administrators edit an environment
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0          # the audit compares with main's history
          persist-credentials: false
      - uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2
      - name: Audit the pull request
        env:
          APPROVERS: ${{ vars.SPECMAKER_APPROVERS }}
          BASE: ${{ github.event.merge_group.base_sha || format('origin/{0}', github.base_ref) }}
        run: |
          printf '%s\n' "$APPROVERS" > "$RUNNER_TEMP/approvers"
          uvx ayuna-specmaker@1.0.0 audit --base "$BASE" --allowed-signers "$RUNNER_TEMP/approvers"
```

1. In the repository's settings, create the environment `specmaker` with the variable
   `SPECMAKER_APPROVERS`, and paste the content of your `allowed_signers` file. Everyone with
   write access can edit an ordinary repository variable of an organization, but only
   administrators edit an environment. Where your plan has no environments, use a variable of the organization.
2. Make the job `audit` a required check, next to the job that runs your tests and gates.
3. A pull request could change the workflow file itself, so let `CODEOWNERS` name a person for
   `.github/`, and require the review of code owners.

**Other hosts** run the same command, with the whole history (`git fetch --unshallow` if the
clone is shallow) and the target branch as `--base`. On GitLab, use a merge request
pipeline and a project variable, which only maintainers edit. Don't mark it as protected: a
pipeline of an unprotected branch wouldn't get it.

**Options.** With a workspace in a subfolder, write `specmaker --root <folder>/specmaker audit ...`.
`--require-hardware` insists on hardware keys. `--allow-unsigned` is for trials with
`Human gates: unsigned`. To also check the documents and that every scenario has a test, add
`specmaker spec --lint && specmaker coverage --strict`.

**What the host must enforce.** specmaker can't stop a push straight to main, or a person who
approves their own pull request:

| Setting | GitHub | GitLab | Azure DevOps |
|---|---|---|---|
| No self-approval | Always so | *Prevent approval by merge request creator* (Premium, Ultimate) | Leave *Allow requestors to approve their own changes* off |
| Approval renewed after changes | *Dismiss stale pull request approvals when new commits are pushed* | *Remove all approvals when commits are added to the source branch* (Premium, Ultimate) | *Reset all code reviewer votes* |
| Audit and tests pass | *Require status checks to pass before merging* | *Pipelines must succeed* | Required build validation |
| Branch up to date | *Require branches to be up to date before merging* | Merge method *Merge commit with semi-linear history* | Build expiration *Immediately when `<branch>` is updated* |
| No administrator bypass | *Do not allow bypassing the above settings* (off by default) | Only a convention | Give nobody the two *Bypass policies ...* permissions |

Squash, rebase and merge commits all work. Avoid a fast-forward merge of a branch that had main
merged into it: Git then can't tell what was on main before, and the audit may blame the wrong merge.

`doctor` prints this list when there are several approvers. **Without branch protection and CI,
team mode is only a convention.** Agents that open pull requests under another account can still
have them approved by "someone else", so the names of the approvers matter.

### Audit a project

Anyone with a clone of the whole history can check what was decided, without trusting the team:

```bash
S audit --allowed-signers their_approvers --out audit.md
```

```text
# specmaker audit: PASS - 1 change(s), every decision holds

specmaker 1.0.0, commit 843bee339c8b, approvers: their_approvers

## Code on main today

- code changed since it was signed: 0
- code never signed that changed since 1.0 was adopted (9b4fadb81bc0): 0
- older code, not covered: 2 files

## session-expiry: Session expiry

Approved, full code change, specmaker/changes/session-expiry/

### Decisions of people

- approvals/001-design.json: design approved by Alex Doe (alex@example.com) at 2026-12-28T21:03:57+05:30; ED25519 key; on main since 2026-12-28; the design and plan of session-expiry
- approvals/002-sprint.json: sprint approved by Alex Doe (alex@example.com) at 2026-12-28T21:03:58+05:30; ED25519 key; on main since 2026-12-28; sprint 1 of session-expiry

### Design decisions

- D1: Keep last-seen in the session cookie store; decided by Ravi
...
```

`audit <id>` reports one change. The report names who approved or rejected what, when, why and with
which kind of key, and says what it can't prove. It also compares today's main with the
signatures: code that changed since it was signed, and code that changed without ever being signed.
Both are listed and don't fail, because small fixes without a change are allowed.

A statement that main once had must stay there. So don't take back a merged change with
`git revert`, which removes its statements and fails the audit: use `ask <id> rewind` or
`ask <id> drop`. If a trial is thrown away as a whole, with `specmaker/` and `docs/design/`, the
report of the next workspace only lists the statements that went with it.

## 21. Autopilot mode

In `project.md`:

```markdown
## Autonomy
- Mode: autopilot
```

The agent then advances through phase gates on its own whenever the script's
checks pass: ideate → propose, propose → accredit, accredit → scrum, and from one
sprint to the next. It still stops for **your decisions**: the design with its plan, each
sprint, change requests, rewinds and dropping a change. Keep `Human gates: signed` with
autopilot: the stop then needs a signature, not just the model obeying a rule.

**Non-interactive runs** (`opencode run`, CI): the agent cannot ask anything.
Specmaker skills tell it to record design assumptions in the ledger and carry
on within the phase. At any guided-mode phase gate, decision of a person, or
irreversible step, it ends the run with its question written out. Continue
with `opencode run -s <session-id> "<your answer>"`.

## 22. Troubleshooting

| Message | Meaning and fix |
|---|---|
| `specmaker: command not found` | Install the command (§1). If it is installed, run `uv tool update-shell` and start your terminal and agent again |
| `no workspace found` | Run `S init` in the project root, or pass `--root path/to/specmaker` |
| `... belongs to no component and no shared path` | A file outside the system map changed. If it is a new part, `amend` and add it to `components.md` in section 8 of the record; if it belongs to no part (docs, CI), add it to the block Shared paths there |
| `(not part of this change: fix it with a change of its own ...)` | A warning: the system map has a problem with a component this change does not touch, so the change is not blocked. Fix the map with a change that modifies or removes that component; `doctor` and `system --lint` report it as an error until then |
| `'Changes' in milestone ... is not read` | A milestone in `roadmap.md` has a `- Goal:` bullet and one table of features (§19) |
| `the user hasn't confirmed the impact (section 2)` | Settle section 2 first, then `S impact <id> --confirm "<your words>"` (§4.2) |
| `section 2 (Impact) doesn't name ...` | The design touches more than you confirmed: extend section 2 and confirm it again |
| `'...' isn't archived yet, and its real result replaces a guess` | The design needs a feature that isn't on main yet. Finish that one first, or correct `Needs` |
| `... has a row in roadmap.md that nobody signed` (or `that differs from the one that was signed`) | A `roadmap` change signs it, or the row goes and the feature brings its own |
| `'...' was used before, and an ID is used once` | Give the new change another ID, or start a dropped one again with `S new <id> --again` |
| `change '...' is active while earlier milestone '...' is open` | A warning: work runs ahead of the plan. Fine if intended; if the earlier work was dropped, take its row out |
| `only libraries can be code dependencies` | **Depends on** names an application, tool or script. Move the shared code into a library, or use **Supports** for a tool or script |
| `requirement header needs an ID` | Write `### Requirement: [AREA-01] Title`. IDs are required |
| `still uses the template prefix AREA` | Replace `AREA` with the capability's prefix from `project.md` Spec Areas |
| `'...' is in ... already: mark it 'Change: modified'` | The block exists in the master: mark it modified, or give it another name |
| `'...' is not in ... under '...', so it can't be modified` | The block's heading must match the master's: a requirement by its ID, anything else by its name |
| `[X-01] was removed by <id>, and its ID is never used again` | Give the requirement a new ID |
| `section N has content, but ideate isn't finished` | Settle sections 1 to 5 with the user first, and move the text aside |
| `the title and the table under it are written only by the script` | Restore the record's header from Git, or run `S set <id> title "..."`, which writes it again |
| `D1 is costly to reverse: ...` | Compare two options in the record, and add a block that names `<id>/D1` under Key decisions |
| `has the relative link '...'` | A block is read in the record and in the master: name the page, ID or decision in words |
| `belongs to no change of this workspace and is not on the list of old records` | A record was copied or its change folder removed by hand: restore the folder from Git |
| `these files differ from what they would be without the change` | Dropping: rewind the sprints, put the files back, or accept one by name (§7) |
| `scenario X has an empty **THEN** step` | Fill in every step; template comments do not count |
| `section N (...) is empty` / `says 'none' without the reason` | Write content, or `none` with the reason |
| `section 8 doesn't answer '<topic>'` | Add a block, or the line `- <Topic>: N/A: <reason>` before the first page |
| `scenario ... is not covered by any story` | Add the ID to a story's `**Covers**` |
| `task has no 'files:' boundary` | End the task line with `- files: path/a, path/b` |
| `changed after it was approved` | Put the text back, `S amend` to reopen the design on purpose, or for a pure wording fix `S ask <id> design --wording-only` (§4.4) |
| `the code changed since the gates ran` / `needs the line '- Code: ...'` | Commit, run `S gates <id> N` again, then a new verifier round: the evidence must be about the code being signed |
| `the design is not approved` / `the plan changed after it was approved` | `S ask <id> design`, then a person runs `S sign <id>` (§4.5) |
| `the user hasn't agreed to the design` | Lite: the user says yes in chat, and the agent runs `S phase <id> sprint --agreed "<their words>"` (§5) |
| `lite isn't enough, because ...` | The change has something that needs the full track: `S set <id> track full`. After the go-ahead, take it in as a request first (`cr add`, `ask <id> request ... --outcome amend`, `amend --cr ...`), and then set the track |
| `the design was edited after its last review` | Every edit is reviewed: `S check <id> design --prepare-review` names who reviews it |
| `marks '...' as weaker` | Restore the item, or accept it by name: `--accept "weaker:<item>" "<reason>"` (§9) |
| `doesn't mark ...` / `must say which version it reviewed` | The reviewer's report is unfinished or about an older version: dispatch a new reviewer |
| `commit the last decision first` | Commit the statement on its own, with the command `sign` printed |
| `nothing was signed, and everything is as it was` | The signature failed, for example because the key was not touched. Run `S sign <id>` again |
| `Git can't tell what changed` | Usually a shallow clone: `git fetch --unshallow`. If the starting point is really gone: `S ask <id> baseline --reason "..."`, and sign |
| `epic E2 (...) has no features` / `feature F3 (...) has no stories` | Complete the tree, or remove the empty epic or feature |
| `XL (8 points) is too large to review safely` | Split the story: by scenario, by layer, or enabler first |
| `sprint 2 holds 11 points, and its capacity is 8` | Move or split stories, or raise `Sprint capacity` in `project.md` if you can really review that much |
| `the plan has 5 sprints, and the agreed appetite is 3` | Cut the plan, or decide the change is worth more: `S set <id> appetite 5` |
| `STOP: S3 has reached its limit` | The agent must ask you. Tell it how to go on; it records that with `attempt <id> S3 --resume "..."` |
| `this code was changed, and no signature covers it` | Revert work done ahead of the sprint (or stash unrelated work). If it should stay, accept it: `--accept early-code:all "<reason>"` |
| `a person runs this in a terminal of their own` (exit 3) | Working as intended: run `specmaker sign <id>` yourself. Agents must not retry it |
| `decisions are signed here, but no approver is registered` (exit 3) | Register yourself once: `S approvers add --principal <you> --name "<your name>" --key <key>.pub` (§3) |
| `belongs to several approvers` | Your key is registered under several names: add `--by <one of them>` |
| `is not the key of an approver` | The key that signs isn't in the allowed signers file: `S approvers list` shows who is; `SPECMAKER_SIGNING_KEY` chooses another key |
| `it was edited by hand` / `was changed after ..., which covers it` | `change.json`, a statement or signed evidence was edited. Restore it from Git; if the decision really changed, ask for a new one |
| `is gone, but ... decided it` / `change.json names ..., which is no valid statement` | A decision was deleted. Restore it from Git; statements are append-only |
| `changed after sprint N, which covers it, was signed` | The signature no longer describes the sprint: run it again, and sign it |
| `OpenSSH ... is too old` / `OpenSSH (ssh-keygen) is required` | Install OpenSSH 8.1+ (`openssh-client` on Linux/WSL2) |
| `no gate run that can be read is recorded` | Run `S gates <id> N` before asking |
| `contract '<c>/<k>' changed, but the record does not declare it` / `S1 changes contract ...` | `amend` the design: add `- <c>/<k>: compatible` or `breaking (D<n>)` under Contracts in section 7 |
| `'<user>' uses '<contract>', which this change breaks, but no task changes '<user>'` | Add a story whose tasks update that component in this change |
| `gate '<component>/<name>' was not run` / `ran ... but is now ...` | The sprint's scope or a gate command changed since the run (a shared file, a new component file, an edited gate): run `S gates <id> N` again |
| `<file> changed but is outside the sprint's task files` | Revert it, or record it under `## Deviations`. Generated output in `build/`, `dist/` and similar folders belongs in `.gitignore` |
| `'<path>' is not in the approved File boundary (section 7 of the record)` | Plan only files the record lists. If the file is needed, add it to the design (`amend` once approved) |
| `File boundary names the folder ...` / `names no file` / `cannot read the File boundary entry ...` | List exact files, each entry opening with the path in backticks; a pattern only for generated output |
| `Deviations has text outside a bullet` / `cannot read the finding ...` | Use the formats shown in the message: the person who signs would miss text in another form |
| `G1: ... Correct it, or the user accepts it` | Fix the Major and run a new verifier round, or accept it: `--accept finding:G1 "<reason>"` |
| `has no '## Design conformance' table` / `row(s) that do not match the design` | Run a new verifier round with the current persona: it lists what the design fixes and reports every difference as a finding |
| `its test is missing` / `its test was skipped` | Add a test with the ID in its name (§12), check that the gate names its results file (§3), or accept it: `--accept gap:<ID> "<reason>"` |
| `has a failing test; that can't be accepted` | Fix the code or the test |
| `sprint N is active: ... can only be rejected or deferred now` | Working as intended: park the request; triage it at the sprint boundary, or mark it `--blocker` only if continuing would build something wrong |
| `CR-NNN must be applied first` | A request decided as `amend` is waiting: `amend --cr CR-NNN`, have the design reviewed and approved again, then start the sprint |
| `... amendments are the limit` | Stop and discuss: start again as a new change, or a person signs one more (`ask <id> amend --over-budget --reason "..."`) |
| `<report> is incomplete (no 'Verdict:' line or no '## Findings')` | The reviewer did not finish: dispatch a new one, or use cold-read mode (§11) |
| `Blocker <report>#G1 is unresolved` | Fix it and have the same reviewer read it again, contest or escalate it in the ledger (`--kind contested\|escalated --ref <report>#G1`), or carry it into the plan (`--kind condition`) |
| `L-00N declines Blocker ...` | A Blocker is never declined. Fix it, contest it with evidence, or carry it into the plan |
| `removed requirement [X-01] ... has no story` / `**Removes** [X-01], which section 8 of the record does not remove` | Add a story with `**Removes**: X-01` whose tasks delete the code and tests; list only removed IDs |
| `... a docs-only change builds nothing, so it can't retire IDs that tests or code name` | Make it a code change (`S set <id> kind code`); its sprint updates the tests |
| `X-01.2 ([X-01] is removed) is still referenced by ...` | Delete or rewrite the listed tests and code; `S trace <id>` shows the Removals table |
| `'Purpose' of ... must be under 'Overview' and have at least 50 characters` | A new area page starts with what the capability is for |
| `heading ... would be hidden from checks` / `code block is never closed` | Use only `#### Scenario:` headings inside a requirement; close every fence |
| `'...' on ... changed since the design was approved` | Another change was archived first: `cr add`, `ask <id> request ... --outcome amend`, `amend --cr ...`, update section 8 against the current text, and have it reviewed and approved again (§17) |
| Skills don't trigger | Check they are side by side in a scanned folder (§1); name them explicitly (`@specmaker`) |
| Agent says it cannot find the specmaker folder | Install to a standard location (§1), or set `SPECMAKER_HOME` to the installed `specmaker` skill folder before starting the agent |

## 23. Command reference

Every command accepts `--root <dir>`, written **before** the command name:
`S --root path/to/specmaker status`. Without it the workspace is
`$SPECMAKER_ROOT` if set, otherwise the nearest `specmaker/` containing
`project.md`, searching upward from the current folder.

| Command | Example | Notes |
|---|---|---|
| `init` | `S init` | Idempotent; never overwrites `project.md` or `docs/design/`; with an existing design it starts a new workspace for it (§7) |
| `new` | `S new add-sso --track lite --title "Add SSO"` | Full starts at ideate, lite at propose; `--kind docs` for a change of the design that builds nothing (§7), `--kind roadmap` for an idea with several features and `--kind spike` for one question (§19); `--appetite N` is the most sprints it is worth (§4.5); `--again` starts a dropped feature again as `<id>-2`, with the kind it had (§7); without `--kind`, a row `Spike: ...` starts a spike |
| `list` | `S list --json` | Active changes, plus the latest archived |
| `status` | `S status add-sso --json` | Phase, artifacts, lock, sprints, **next step** |
| `check` | `S check add-sso design backlog` · `S check add-sso design --prepare-review [--wording-only]` | `record system design backlog sprint:N all`, or nothing for automatic; `design` is the record with its section 8 and the map; exit 1 on errors. `--prepare-review` keeps this version of the design, lists what changed and names the reviewers (§4.4) |
| `set` | `S set add-sso appetite 2` | Keys: `title`, `track` (until the design is approved; the phase follows, since the full track opens with ideate and the lite track has none), `kind` (`code`, `docs`, `roadmap`, `spike`; until the design is agreed or approved), `preset` (only stronger than the default), `appetite` (sprints; signed again once the design is approved), `skip_specs`, `mode` (only `signed`; loosening is `ask <id> mode unsigned`) |
| `approvers add` | `S approvers add --principal alex@example.com --name "Alex Chen" --key ~/.ssh/id_ed25519_sk.pub [--file PATH]` | Register an approver's public key in the allowed signers file, with the name that the design shows |
| `approvers end` | `S approvers end --principal alex@example.com [--date 2026-12-01] [--file PATH]` | A lost key, or a person who left: signs nothing from that day on; earlier decisions still verify |
| `approvers list` / `approvers check` | `S approvers check [--file PATH]` | Show approvers and key types; `check` also shows the OpenSSH version and whether the signer list is protected |
| `audit` | `S audit [<id>] [--base origin/main] [--allowed-signers PATH] [--allow-unsigned] [--require-hardware] [--json] [--out report.md]` | Checks every decision, signed content and today's main, and writes the report (§20). `--base` checks a pull request; exit 1 on any problem |
| `phase` | `S phase add-sso accredit` · `S phase add-sso sprint --agreed "<the user's words>" [--accept weaker:<item> "<reason>"] [--accept early-code:all "<reason>"]` | One step forward, only if the entry gate passes. `--agreed` is the go-ahead on lite (§5) |
| `ledger` | `S ledger add-sso --kind declined --ref r1-critic#G2 "reason"` | Kinds: `decision` (design or process choice); `contested`, `escalated`, `declined`, `condition`, `kept` (outcome of a review finding, with `--ref <report>#G<n>`; `kept`: it stays although the challenger argued against it); `question`, `answer`, `deviation`, `note`; `escaped` (an unknown found after the approval that the register did not list; `status` counts them). No text prints the ledger |
| `ask` | `S ask add-sso design` · `S ask add-sso sprint 2 --accept gap:SSO-01.2 "checked by hand"` | Repeats every check, then leaves the question in `pending.json` for a person. Each kind below takes `--reason "<why>"`; a second `ask` replaces the first |
| `ask ... design` | `S ask add-sso design [--wording-only] [--accept weaker:<item> "<reason>"]` | The design, the plan and the appetite, or what changed of them, with the feature's row of the roadmap; docs-only and `roadmap` changes too |
| `ask ... sprint` | `S ask add-sso sprint 2 [--accept gap:<ID>\|finding:<G1>\|unchanged:<story>\|security:<what> "<reason>"]` | A finished sprint, with all its evidence (§4.6) |
| `ask ... request` | `S ask add-sso request CR-001 CR-002 --outcome reject [--class 2] --reason "..."` | Change requests: reject, defer, backlog or amend; the freeze applies |
| `ask ... rewind` | `S ask add-sso rewind --to head\|sprint:2\|change [--cr CR-001]` | Take back code, after a backup (§13) |
| `ask ... drop` | `S ask add-sso drop --reason "..." [--accept unchanged:<file> "<reason>"]` | End a change that was signed or agreed (§7) |
| `ask ... amend` / `mode` / `baseline` | `S ask add-sso amend --over-budget --reason "..."` · `S ask add-sso mode unsigned --reason "..."` · `S ask add-sso baseline --reason "..."` | One amendment over the limit; loosen the mode; a new starting point when the old one is gone from Git |
| `sign` | `S sign add-sso [--by <approver>]` · in `unsigned` mode `S sign add-sso --approve --by "Alex" [--code-read]`, or `--reject "<reason>" [--wrong design\|plan\|code] --by "Alex"` | A **person** approves or rejects what was asked. Signed: in your own terminal; `--by` only if your key has several names. Unsigned: the agent, after your answer in chat; `--code-read` says that you read the code of the M and L stories |
| `cr add` | `S cr add add-sso --title "..." --by "Support" [--blocker]` | Record a request; it is parked |
| `cr list` | `S cr list add-sso` | Requests and their status |
| `impact` | `S impact add-sso [--reqs AUTH-01]` · `S impact add-sso --confirm "<the user's words>"` | `--confirm` records that you agreed with section 2, before anything else is designed (§4.2). Without it: changed requirements → scenarios, stories, files, tests, sprints; with a system map, also the touched and dependent components |
| `amend` | `S amend add-sso --cr CR-001 --to ideate\|propose --reason "..."` | Reopen the approved design for accepted requests, or without `--cr` after a rejection that calls the design wrong. New reviews and a new approval follow; past the limit a person signs it first |
| `sprint-start` | `S sprint-start add-sso 2 [--accept early-code:all "<reason>"]` | The design and plan are approved, and earlier sprints signed; refuses code that no approved design lists unless the user accepts it; starts an interrupted, reopened or changed sprint again as a new run |
| `attempt` | `S attempt add-sso S3 --failed "timeout test still fails"` | Counts failed attempts and hours on a story (or `verifier`) of the active sprint; without an option it starts the clock, and `--wait "<what for>"` stops it while a person is needed. Exit 1 and STOP at a limit (§4.5); `--resume "<what the user decided>"` starts the counts again |
| `gates` | `S gates add-sso 2 --timeout 900` | Runs the gates that apply to the sprint: `project.md` Quality Gates, or with a system map each touched component's gates in its folder (§18); reads their results files (§12); writes `reviews/sprint-NN-gates.json` and prints the `Code:` line for the verifier |
| `trace` | `S trace add-sso --out reviews/trace.md --strict` | Scenario → story → test matrix, plus a Removals table of retired scenarios and anything still naming them |
| `export` | `S export add-sso --format csv` | Backlog for trackers, with `points` and `size` (§15) |
| `coverage` | `S coverage --capability billing --strict` | Test coverage of the master's scenarios |
| `doctor` | `S doctor [--json]` · `S doctor --isolation start` · `S doctor --isolation check [--report FILE]` | Requirements, installation, other copies, workspace setup; exit 1 on any FAIL. `--isolation` runs the canary probe of reviewer isolation (§11) |
| `system` | `S system` · `S system --change add-sso --json` · `S system --owner apps/app-b/main.go` · `S system --lint` | The system map (§18): show it (now, or as it will be after a change), name the owner of paths (exit 1 if one is unowned), or lint it against the area pages and the files (exit 1 on errors) |
| `roadmap` | `S roadmap` · `S roadmap --json` · `S roadmap --lint` | The features in the order they are built, and the progress of each milestone (§19), with warnings; `--lint` exits 1 on errors |
| `spec` | `S spec` · `S spec SESS-02` · `S spec --lint` | Inventory, one requirement's text, or lint `docs/design/`: its form, links, duplicate IDs, records and the system map, if any; exit 1 on errors |
| `archive` | `S archive add-sso --dry-run` · `S archive add-sso [--accept early-code:all "<reason>"]` · `S archive add-sso --dropped "<reason>"` | Update the master with section 8, check the result, mark the record Built, move to `archive/`; all or nothing (a failure restores every file). Refuses code that changed after the last signature unless the user accepts it. `--dropped` deletes a draft that nobody signed or agreed (§7) |

# The project file

```text
/specmaker set this project up
```

The setup itself is yours: `specmaker init --tools ...` ([your project](setup.md#your-project)). It creates:

```text
.agents/skills/specmaker/SKILL.md, AGENTS.md, and the command rules of your tools
docs/index.md, zensical.toml      <- a website of your design
docs/design/
  index.md       <- the master design: how the system is now, and the list of its components
  decisions/     <- one decision record per change: why it is so
specmaker/
  project.md     <- charter template, with the version line and the tools
  changes/  archive/
```

The **master design** in `docs/design/` describes the system as you signed it, and marks what isn't built yet. Each part of it, a *component*, gets a folder there, with one
page for each thing it does ([components](system-map.md)). The first change makes the first folder. Nobody edits these pages by hand: a change proposes the exact new text
in its record, you sign it, and the signature copies it in. `specmaker guide page-format` prints
the format.
If `docs/design/` already holds other files, `init` lists them and stops: move
them elsewhere first.

```mermaid
flowchart LR
  P["project.md"] --> G[Quality gates:<br/>what must pass]
  P --> A[Approvers:<br/>who may decide]
  P --> S[Settings:<br/>how you work]
  P --> R[Stack, conventions,<br/>rules by phase]
  G --> E{{Evidence for<br/>each signature}}
  A --> E
```

The agent then fills in `project.md` with you. The section that matters most is
**Quality Gates**: commands that must exit 0 before any sprint can be signed.
The script runs them itself; the agent does not just claim they passed. At least one
of them writes its test results as a JUnit XML file, named after the arrow. The script
reads there which scenarios passed ([tests](tests.md)).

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

**The gate named `security`** runs your scanner, and it runs in every sprint:

```markdown
- security: `trivy fs --exit-code 1 .` ignores `.trivyignore`
```

After `ignores` comes the scanner's own list of weaknesses that you tolerate, if it has one. Only this gate may name
such a file, and the file must be in Git. Each new line in it needs your acceptance by name when you sign. Without a
`security` gate you accept that gap in each sprint (`--accept security:no-gate "<reason>"`), and `doctor` reminds you.

**A gate marked `(always)`** runs in every sprint, also when no file of the project itself changed:
``- guard (always): `<command>` ``.

**A failed test fails its gate,** also when the command itself says that all is well (exit code 0). Some tools do that, for example with
an option that ignores failures. The output names the tests: `2 test(s) failed: ...`.

**With several components,** each can have gates of its own, after these, under a heading with its name, or that of its [implementation](system-map.md#when-a-component-isnt-simply-one-folder). Files that belong to no
component are listed under `## Shared Paths`. [Components](system-map.md) shows both. Edit these two in a pull request of their own; `audit` refuses them beside other work. You edit them directly, like everything in this
file, and `audit` lists the edit.

## Approvers and signing keys

Human decisions are SSH-signed by default
(`Human gates: signed`). Each person who may approve designs and
sprints, decide change requests or authorise rewinds sets up a key
once, in their own terminal; `init` offers it too. The agent never runs this command, or the `sudo`
command below:

```bash
specmaker approvers add
```

| It asks | What happens |
|---|---|
| Your name and e-mail address | It proposes those that Git knows |
| Whether to use the SSH key you have | Only for a key on hardware or with a passphrase. You enter it once to show that the key is yours. A key without a passphrase, or one that is loaded in your SSH agent, is not offered, because an agent could sign with it |
| Whether a hardware security key is plugged in | Yes makes the key on it, and each signature needs a touch. This is the safest |
| A passphrase, twice, if there is no hardware key | `ssh-keygen` asks for it, so specmaker never sees it. An empty one is refused. Each signature asks for it, as long as you don't load the key with `ssh-add` |

A new key is `~/.ssh/specmaker_ed25519`, or `specmaker_ed25519_sk` for hardware. `sign` finds it without any setting,
and your other keys stay as they are. No key is ever overwritten.

A script, or someone who registers a colleague's public key, names everything:

```bash
specmaker approvers add --principal alex@example.com --name "Alex Chen" --key ~/.ssh/id_ed25519_sk.pub
```

The design shows the **name**; the e-mail address stays in the signer list and the
signed statement.

Use a **hardware-backed key** where you can. The
agent may be able to read a normal key file, or use your SSH agent; a
hardware key needs a physical touch for every signature. Then check where the
signer list lives, and protect it:

```bash
specmaker approvers check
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
protected location. CI should use its own copy ([CI and audit](ci-and-audit.md)).
When a key is lost or someone leaves, end the entry instead of deleting it. It signs
nothing from that day on, and earlier decisions still verify:

```bash
specmaker approvers end --principal alex@example.com --date 2026-12-01
```

### A lost key or passphrase

Nobody can recover a passphrase. End the old key, move it out of the way, and make a new one:

```bash
specmaker approvers end --principal alex@example.com
mkdir -p ~/.ssh/old && mv ~/.ssh/specmaker_ed25519* ~/.ssh/old/
specmaker approvers add
```

Leave out the second line if you signed with a key that you had before. What you signed before still counts. If the list is protected, the commands print the line that an administrator
adds or changes. Tell whoever looks after CI, because CI has its own list.

### Which list and which key

`SPECMAKER_ALLOWED_SIGNERS` overrides the search, and
`SPECMAKER_SIGNING_KEY` selects the private key used to sign. Without it, `sign` takes the key that
`approvers add` made, then `git config user.signingkey`, then the usual ones in `~/.ssh`.

**`## Projects`** holds the URL of the repository, `- Repository: <URL>`. It is mandatory, and `init` asks for it
([every repository says where it is](repositories.md#every-repository-says-where-it-is)).

Also fill in **Spec Areas** (one requirement-ID prefix per capability, such as
`- SESS: notes-api/identity/session`), **Review Policy** and **Approvers**. See the filled
example: [`examples/acme-notes/specmaker/project.md`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/specmaker/project.md).

Commit `docs/`, `zensical.toml` and `specmaker/`. They are meant to live in the repository
next to the code.

**Naming.** Every phase names things by the specmaker naming guide (`specmaker guide naming`):

- English names, in each language's standard casing
- short, descriptive names without abbreviations
- no repeating the surrounding context
- names that state their result
- functions named `action + context` (`getUserMessages`, `get_user_messages`)
- singular and plural matched

`specmaker guide naming-functions` and `specmaker guide casing` add examples and a casing table for TypeScript, Python, Go, Java, Kotlin,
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

## Settings

Each is a line `- <name>: <value>` in `project.md`. A missing or unreadable line means the default;
a `Main branch` that doesn't exist is an error.

| Setting | Values | Default | What it does |
|---|---|---|---|
| `Default preset` | `quick`, `standard`, `deep` | `standard` | Reviewers of a full change: 2, 5 or 7. Lite gets `quick`. See [reviews](reviews.md#cost-and-reviewer-model) |
| `Reviewer model` | A description | Not set | Asks for another model than the one that wrote the design |
| `Reviewer agent` | A subagent of your tool | The general one | Who reviews |
| `Mode` | `guided`, `autopilot` | `guided` | Whether the agent asks at each phase. See [autopilot](#autopilot) |
| `Human gates` | `signed`, `unsigned` | `signed` | Whether your decisions need your SSH key. See [signatures](signing.md) |
| `Sprint capacity` | Points | 8 | The most a sprint may hold; 5 on lite. A backlog may state less |
| `Main branch` | A branch | Found by itself | Only needed if it can't be found, or if CI finds another one. It wins over what is found |

**Fixed, on purpose:** three rounds for a review (a fourth only when you say so), 3 failed attempts at one problem, 6 hours of work on a story, three amendments
per change, and no new wishes during a sprint. The guides build on these numbers, and each of them ends in a question to
you, never in a dead end.

For one change, `specmaker set <id> preset deep` chooses a stronger review, and `set <id> appetite 4` allows more sprints.
`Version line` and `Tools` are written by `init` and `update`; leave them alone.

## Autopilot

In `project.md`:

```markdown
## Autonomy
- Mode: autopilot
```

The agent then advances through phase gates on its own whenever the script's
checks pass: ideate → propose, propose → accredit, accredit → scrum, and from one
sprint to the next. It also starts reviews without asking. It still stops for **your decisions**: the design with its plan, each
sprint, a fix that changes what the design promises, a fourth review round, change requests, rewinds and dropping a change. Keep `Human gates: signed` with
autopilot: the stop then needs a signature, not just the model obeying a rule.

**Non-interactive runs** (`opencode run`, CI): the agent cannot ask anything.
The guides tell it to record design assumptions in the ledger and carry
on within the phase. At any guided-mode phase gate, decision of a person, or
irreversible step, it ends the run with its question written out. Continue
with `opencode run -s <session-id> "<your answer>"`.

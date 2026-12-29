# Setup, update and removal

Specmaker has two parts: a command, installed once per computer, and a few small files that
the command writes into your project so that your agent uses it.

```mermaid
flowchart LR
  subgraph once [Once per computer]
    T["uv tool install ayuna-specmaker"]
  end
  subgraph project [In each project]
    I["specmaker init"] --> S[Skill] & B["Block in AGENTS.md"] & R[Command rules] & W["Workspace:<br/>specmaker/, docs/design/"]
  end
  T --> I
```

**Requirements:**

- Linux, macOS or WSL2
- [uv](https://docs.astral.sh/uv/), which installs the command and fetches
  Python 3.12 if you don't have it
- **OpenSSH 8.1+** (`ssh-keygen -Y`), which signs and verifies human approvals.
  macOS ships it; on Linux and WSL2 install `openssh-client`.
- Git: specmaker compares Git states to tell which code belongs to a change

## The command

```bash
uv tool install ayuna-specmaker
```

If your shell then can't find `specmaker`, run `uv tool update-shell` and
open a new terminal.

**The package is `ayuna-specmaker`.** `specmaker` on PyPI is an unrelated project, so
`uvx specmaker` would run something else. Without installing, use
`uvx ayuna-specmaker@<version>`.

## Your project

In the project's root, name the tools your team uses:

```bash
specmaker init --tools claude,opencode,codex,antigravity
```

**A person runs this**, not the agent, because it writes the rules that say what the agent may do.
It creates the workspace ([project](project.md)) and sets up each tool:

| Tool | The skill | Instructions | Command rules | You type |
|---|---|---|---|---|
| OpenCode | `.agents/skills/specmaker/SKILL.md` | `AGENTS.md` | `opencode.json` | `@specmaker` |
| Codex | the same file | `AGENTS.md` | `.codex/rules/specmaker.rules`, read in trusted projects | `$specmaker` |
| Antigravity | the same file | `AGENTS.md` | your own settings: `init` prints the lines to add | `/specmaker` |
| Claude Code | `.claude/skills/specmaker`, a link to the same folder | `CLAUDE.md` if there is one, else `AGENTS.md` | `.claude/settings.json` | `/specmaker` |

- **The skill is one short file.** The guides, the instructions for reviewers and the templates come from
  the command (`specmaker next`, `specmaker guide <topic>`), so they always match its version.
- **The block in `AGENTS.md`** tells the agent to run `specmaker next` first. Without it, agents often
  answer questions about `specmaker/` from the files directly, and skip the rules. The rest of the
  file is never touched.
- **The command rules** forbid the agent `sign`, `approvers add`, `init`, `update` and `uninstall`,
  make it ask before `gates`, because that runs your project's own commands, and allow the others that an
  agent needs by name. They match the text of a command, so they prevent accidents; the signing key is the
  real control ([signing](signing.md)). With `Human gates: unsigned` the tool asks you before `sign`.
- `init` shows each change to a settings file and asks first. It also prints what each tool and its
  sandbox need from you, and lists old copies of specmaker that an agent might load instead.
- **Claude Code and Codex use the rules only in a folder you trust.** Start the tool there once, on each
  computer, and accept. Until then Claude Code asks before every `specmaker` command, and a run without a
  person can't use it.
- **At the end it offers to set up your signing key,** if your key isn't in the list of approvers yet
  ([approvers and signing keys](project.md#approvers-and-signing-keys)). You can do that later with `specmaker approvers add`.
- Without `--tools` it uses the tools recorded in `project.md`. Run it again to add a tool.

**As a website, if you like:** `specmaker init --site` also writes `zensical.toml`, which shows the
design with [Zensical](https://zensical.org). `init` prints the command that starts it. Nothing is
published, and no project needs it. Zensical is still a beta, and in the browser diagrams load a script from
unpkg.com. The file is yours: `update` and `uninstall` leave it alone.

Commit these files: the whole team then works the same way. Check the result:

```bash
specmaker doctor
```

```text
PASS  python        3.12.16
PASS  openssh       10.0
PASS  git           found
PASS  command       specmaker 1.0.0, from the package ayuna-specmaker. `uvx specmaker` would run another project
PASS  workspace     specmaker/
PASS  version line  1.0, and this is specmaker 1.0.0
PASS  tools         the skill, the blocks and the command rules are up to date for Claude Code, OpenCode
...
WARN  quality gates project.md still has the placeholder test command
...
0 failure(s), 5 warning(s)
```

It exits 1 on any FAIL. Its warnings say what is left to do.

## Update

The command and the project's files are updated separately:

```bash
uv tool upgrade ayuna-specmaker
specmaker update
```

`update` brings the skill, the blocks and the command rules to the installed version. It shows every
change and asks; what someone edited is kept unless you agree. It never touches changes, approvals or
the design, and running it twice changes nothing. Its files count as code, so give them a pull request
of their own. Then start a new agent session.

**Version lines.** `project.md` records the line the project works with, such as 1.0. Releases within a line are
interchangeable. If your program is of a newer line than the project, only `status` and `audit` still read it; if
it is older, those stop too. `doctor`, `guide`, `approvers` and `uninstall` always work. Every other command stops
and names the command that installs the right version, except `update` in a newer program. `update` moves a project to a newer line, but not while a sprint is
active, a request is open or a review isn't signed yet.

**From 0.5.0 or older:** finish your open changes with that version first. This one can't read them.
[From 0.5 to 1.0](../from-0.5.md) has the steps. On such a workspace `init` stops and changes nothing.

## Uninstall

```bash
specmaker uninstall                      # in each project, first
uv tool uninstall ayuna-specmaker        # then the command, on each computer
```

`uninstall` takes out exactly what `init` wrote: the skill, the block between
`<!-- specmaker:start -->` and `<!-- specmaker:end -->`, and the command rules. It shows every change
and asks. An `AGENTS.md` that is empty without the block is deleted, and one whose last line had no end keeps
the one that `init` gave it. For Antigravity it names the lines to take out of your own settings.

| Tool | What goes | What you do yourself |
|---|---|---|
| All | `.agents/skills/specmaker/`, the block in `AGENTS.md` | |
| Claude Code | The link `.claude/skills/specmaker`, the block in `CLAUDE.md`, the `specmaker` rules in `.claude/settings.json` | |
| OpenCode | The `specmaker` rules in `opencode.json` | |
| Codex | `.codex/rules/specmaker.rules` | |
| Antigravity | | Take the printed lines out of your own settings |

**What stays, on purpose:**

- **`docs/design/`:** the design and every decision record. It is ordinary documentation.
- **`specmaker/`:** changes, approvals and the archive. `audit` still works. To delete the record too:
  `git rm -r specmaker docs/design`.
- **Outside the repository:** the list of approvers (`~/.config/specmaker/allowed_signers`,
  `/etc/specmaker/allowed_signers`, or the file named by `SPECMAKER_ALLOWED_SIGNERS`) and the results of the
  isolation probe in `~/.cache/specmaker/`. Keep the list if you may come back, because it verifies
  signed history. The cache can be deleted freely.

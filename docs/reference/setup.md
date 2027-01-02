# Setup, update and removal

Specmaker has two parts: a command, installed once per computer, and a few small files that
the command writes into your project so that your agent uses it.

```mermaid
flowchart LR
  subgraph once [Once per computer]
    T["uv tool install ayuna-specmaker"]
  end
  subgraph project [In each project]
    I["specmaker init"] --> S[Skill] & B["Block in AGENTS.md"] & R[Command rules] & W["Workspace:<br/>specmaker/, docs/design/"] & Z["Website:<br/>docs/index.md, zensical.toml"]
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

**Does this repository only build a design that lies in another one?** Then `init` needs two more names: [one design, several repositories](repositories.md#set-it-up).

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
- **It asks for the URL of your repository,** because everyone who reads the design has to find the code. `--repository <URL>` gives it
  without a question. `none yet` is an answer while the project is only on your computer; you are reminded until the URL is there
  ([forms and details](repositories.md#every-repository-says-where-it-is)).

### The website

`docs/` is a small website of your design. In your terminal, in the project:

```bash
uvx zensical@0.1.8 serve
```

Open the address that it prints. You see a start page, the overall design, each component, and the decisions. Nothing is published,
and you can also read the same pages as plain files or on your Git host.

| File | Whose is it? |
|---|---|
| `docs/index.md` | **Yours:** the start page. Write what a visitor should read first. Specmaker keeps only the table of components, between two comment lines |
| `zensical.toml` | **Yours:** title, look, and your own pages in `nav`. Specmaker keeps only the entry "Design" there, between two comment lines |
| Other pages in `docs/` | **Yours,** for example a handbook. Add them to `nav` |
| `docs/design/` | Specmaker's. It changes only when somebody signs a design |

- **Is it built?** The table of components shows two numbers for each part: **Signed** is the latest design you approved, **Built** the one that
  the code follows. If they differ, the page marks the text that isn't built yet.
- **Were the files there before?** `init` shows the lines it would add and asks. If it can't add them by itself, it prints them for you.
- Put `site/` and `.cache/` into `.gitignore`. The website tool writes them.
- It is [Zensical](https://zensical.org), still a beta. In the browser, diagrams load a script from unpkg.com.

### Check the result

Commit all these files: the whole team then works the same way. Then run:

```bash
specmaker doctor
```

```text
PASS  python        3.12.16
PASS  openssh       10.0
PASS  git           found
PASS  command       specmaker 1.1.0, from the package ayuna-specmaker. `uvx specmaker` would run another project
PASS  workspace     specmaker/
PASS  version line  1.1, and this is specmaker 1.1.0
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

`update` brings the skill, the blocks, the command rules and specmaker's part of the website to the installed version. It also writes the lines
about what is built again, which can be out of date after a merge. It shows every
change and asks; what someone edited is kept unless you agree. It never touches changes, approvals or
the text of the design, and running it twice changes nothing. Its files count as code, so give them a pull request
of their own. Then start a new agent session.

**Version lines.** `project.md` records the line the project works with, such as 1.1. Releases within a line are
interchangeable. If your program is of another line than the project, commands stop. `doctor`, `guide`, `approvers` and `uninstall` always work. Every other command
names the command that installs the right version, except `update` in a newer program. `update` moves a project to a newer line, but not while a sprint is
active, a request is open or a review isn't signed yet.

### From 1.0 to 1.1

In 1.1, each component has its own folder in `docs/design/`. Your design is moved there once, and its text stays word for word.
**A person does this,** in about ten minutes:

1. Finish or drop every open change, and merge them. `update` refuses while one is open.
2. Make a branch, and run `update` in your terminal:

    ```bash
    git switch -c specmaker-1.1
    uv tool upgrade ayuna-specmaker
    specmaker update
    ```

3. For each page that belongs to no component yet, it asks which one it belongs to. Press Enter to take the answer in brackets:

    ```text
    Every page of the design belongs to a component now: an application, a library, a tool or a script.
    There are: lib-a.
    Component of the page 'identity/session' [lib-a]: app-b
      What is 'app-b': library, application, tool, script [application]:
      Its folder in this repository (. is all of it): src
    ```

    **Is your project one program?** Give every page the same component, such as `my-app`, with the folder `.`.

4. It lists all files, asks once, and you sign:

    ```text
    create docs/design/app-b/index.md: the design, in the folder of its component
    ...
    remove docs/design/components.md: its text is in the new layout
    ...
    Move this project from line 1.0 to 1.1, with all these changes? You sign for them. [y/N] y
    ```

5. Look at the result with `git diff` and `specmaker design`, commit, and bring it to main in a pull request of its own.
    In the same pull request, change the version of specmaker in your CI pipeline (`ayuna-specmaker@1.1.0`), because the old version
    can't read the new folders.

| Before | Now |
|---|---|
| `docs/design/README.md` | `docs/design/index.md` |
| `docs/design/areas/<capability>.md` | `docs/design/<component>/<capability>.md` |
| A component in `docs/design/components.md` | `docs/design/<component>/index.md` |
| Shared paths and gates in `components.md` | `specmaker/project.md`. You edit them directly, as before in a pull request of their own |
| `specmaker/roadmap.md` | `docs/design/roadmap.md` |
| `init --site` | Every project has the website |

`audit` repeats the move and compares each word, so nobody can change the design on the way. Your answers and your signature are in
`specmaker/moves/`; keep that folder. Decision records stay as they were signed, so they name pages by their old place.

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
- **`docs/index.md` and `zensical.toml`:** the website. They are your files.
- **`specmaker/`:** changes, approvals and the archive. `audit` still works. To delete the record too:
  `git rm -r specmaker docs/design`.
- **Outside the repository:** the list of approvers (`~/.config/specmaker/allowed_signers`,
  `/etc/specmaker/allowed_signers`, or the file named by `SPECMAKER_ALLOWED_SIGNERS`) and the results of the
  isolation probe in `~/.cache/specmaker/`. Keep the list if you may come back, because it verifies
  signed history. The cache can be deleted freely.

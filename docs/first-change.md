# Your first change

From nothing to a finished change, step by step. You need no knowledge of specmaker, and about 20 minutes for the setup.
Each step says what **you** do, what you see, and what it means.

```mermaid
flowchart LR
  A["1 · Check<br/>your computer"] --> B["2 · Install"] --> C["3 · Set up<br/>your project"] --> D["4 · Make your<br/>signing key"] --> E["5 · Introduce<br/>your project"] --> F["6 · Ask for<br/>a change"] --> G["7 · Sign"] --> H["8 · Finish"]
```

**The idea in three sentences.** You talk to your coding agent as usual. Specmaker makes it write down what it
will build, have that checked, and prove that the result works. You decide at a few clear points, and your
decision is signed with your key, so the agent can't simply approve its own work.

**There are two places to type:**

- **Your terminal** is the window where you run commands such as `git`. Commands that start with `specmaker`, `uv` or
  `git` go there.
- **Your agent** is Claude Code, OpenCode, Codex or Antigravity. You write to it in normal sentences. The first
  word is `/specmaker` in Claude Code and Antigravity, `@specmaker` in OpenCode and `$specmaker` in Codex. The examples here use
  `/specmaker`.

## 1. Check your computer

You need Linux, macOS or Windows with WSL2, a project in Git, and one of the four agents. Then try these three
commands in your terminal:

```bash
git --version
uv --version
ssh -V
```

| If you see | Do this |
|---|---|
| Three version numbers | Go on. OpenSSH must be 8.1 or later |
| `uv: command not found` | Install it: [docs.astral.sh/uv](https://docs.astral.sh/uv/getting-started/installation/). It installs specmaker for you, with the right Python |
| `ssh: command not found` | On Linux and WSL2 install the package `openssh-client`. macOS has it |

## 2. Install specmaker

Once per computer:

```bash
uv tool install ayuna-specmaker
specmaker --version
```

Mind the name: the package is **`ayuna-specmaker`**, the command is `specmaker`. If your terminal then says
`command not found`, run `uv tool update-shell` and open a new terminal.

## 3. Set up your project

Go to your project's folder, and name the agent you use: `claude`, `opencode`, `codex` or `antigravity`. For more than one,
put a comma between them.

```bash
cd my-project
specmaker init --tools claude
```

First it asks where your project's repository is. Give the address that `git clone` takes, or write `none yet` if the project is
only on your computer so far. If Git knows the address, it stands in brackets and you press Enter.

Then it creates a few files. Before it writes the settings of your agent, it shows them and asks:

```text
URL of this project's repository, or 'none yet': https://git.example.com/acme/my-project.git
created specmaker/project.md
created docs/design/index.md
created .agents/skills/specmaker/SKILL.md
...
Make this change? [y/N] y
...
created docs/index.md
created zensical.toml
...
workspace ready at ~/my-project/specmaker
```

**What it means.** Those settings say which specmaker commands the agent may run by itself, and that it may never
sign for you. Answer `y`. Nothing in your code changes.

The files in `docs/` will hold the description of your system. You can read it in your browser with `uvx zensical@0.1.8 serve`. It
is nearly empty now, and grows with each change.

**Antigravity** keeps these settings outside the project, so there is no question. `init` prints a block instead: copy it into the file
that it names, or use the app's settings screen.

## 4. Make your signing key

`init` goes straight on with this question. A **signing key** is a small file that works like your personal seal: with it
you approve things, and everyone can check that it was you.

```text
Your decisions are signed. Set up your signing key now? [y/N] y
Your name, as the design shows it [Alex Chen]:
Your e-mail address, which stays in the list of approvers and your signed decisions [alex@example.com]:
A new key is made for signing decisions; your other keys stay as they are.
Is a hardware security key, such as a YubiKey, plugged in? It is the safest, because each signature needs a touch. Use it? [y/N] n
Choose a passphrase; an empty one is refused. Each signature asks for it, so that an agent can't sign for you.
Enter passphrase for "~/.ssh/specmaker_ed25519" (empty for no passphrase):
Enter same passphrase again:
created ~/.ssh/specmaker_ed25519. It stays on this computer: never copy it into a project, and never tell an agent the passphrase
From now on `sign` uses this key, once it is in the list of approvers.
added alex@example.com (Alex Chen, ssh-ed25519) to ~/.config/specmaker/allowed_signers
...
```

- **Name and e-mail address:** press Enter to take what is in the brackets.
- **Hardware key:** if you don't know what that is, answer `n`.
- **Passphrase:** a password for this key. While you type, the screen shows nothing; that is normal. Keep it in your
  password manager, because nobody can recover it.
- **You already have an SSH key with a passphrase?** Then you are asked whether to use that one. Say yes only if you made it
  yourself, and enter its passphrase.

At the end it prints a command that starts with `sudo`. It protects the list of people who may sign, so that no program
running under your name can change it. Run it if you are the administrator of this computer. You can also do that
later; specmaker works without it.

**You said no, or the question didn't come?** Run `specmaker approvers add` at any time.

## 5. Introduce your project

Start your agent in the project's folder. If it asks whether you trust the folder, say yes, or it can't use specmaker by itself.
Then write:

```text
/specmaker set this project up
```

The agent looks at your project and asks a few questions. The important one is: **which commands show that your project is
healthy?** Those are your *quality gates*, for example your tests. If you don't know, say so, and let the agent propose them.
Ask it for two things: that your tests write a *results file*, and a gate named `security`, a scanner for known weaknesses. Without
them you are asked in every sprint whether you accept the gap.

Save the result in Git, then check it:

```bash
git add -A
git commit -m "Set up specmaker"
specmaker doctor
```

`doctor` prints one line for each check. `PASS` is good. `WARN` is a hint, and you can start with it. `FAIL` must be
fixed first; the line says how, or you ask your agent.

## 6. Ask for a change

Choose something small for the first time, and say what you want in your own words:

```text
/specmaker Add a "copy link" button to notes. Small change, one component.
```

This is what follows for a small change. You only answer; the agent runs the commands.

```mermaid
sequenceDiagram
  participant Y as You
  participant A as Your agent
  participant R as Fresh reviewers
  Y->>A: I want a "copy link" button
  A->>Y: Small change ("lite"). Agreed? This is what it touches: ...
  Y->>A: Yes
  A->>A: writes down exactly what will change
  A->>R: is anything missing or unclear?
  R-->>A: their findings
  A->>Y: Here are the design and the plan. Shall I build it?
  Y->>A: Yes, build it
  A->>A: writes tests, then code, runs your checks
  A->>R: does the code do what the design says?
  R-->>A: yes
  A->>Y: Please sign
```

Good to know while you wait:

- **Not sure? Ask.** "Explain that more simply" and "what do you recommend?" are fine answers to any question.
- **You can stop at any time.** Close everything and come back tomorrow with `/specmaker where are we?`
- **You can change your mind.** Say so. The agent records the wish and asks you when it is time to decide.

## 7. Sign

When the work is done and checked, the agent asks you to run one command **in your own terminal**. It names the
exact command, for example:

```bash
specmaker sign copy-note-link
```

You see what was changed, what was tested and what is still open. Then it asks:

```text
You sign as Alex Chen (alex@example.com).
[a]pprove, [r]eject or [c]ancel?
```

| You type | What happens |
|---|---|
| `a` | You approve. It asks for your passphrase, and the decision is recorded |
| `r` | Something is wrong. It asks whether the code or the design is wrong, and why. Then tell your agent that you rejected it. It corrects the work and asks you again |
| `c` | Nothing happens. Look at the code first, or ask your agent, then run the command again |

For a larger step it first asks whether you read the code. Your agent gives you the command that shows it. Until you answer yes,
you can't approve.

## 8. Finish

`sign` ends with a `git` command that saves your decision. Tell your agent "I have signed": it runs that command, or you paste it
yourself. Then the agent

1. notes one lesson, if there is one
2. shows which parts of `docs/design/`, the description of your system, count as built now. Your signature wrote them. There is a folder for
    each part of your system; the first change makes the first one
3. asks "Archive now?" Say yes, and the change is closed

Push your work or open a pull request, as you always do.

**That was it.** You have a change that does what you asked for, a test that proves it, and a note of who decided it and why.

## When something doesn't work

| You see | Do this |
|---|---|
| `a person runs this in a terminal of their own` | Open a normal terminal in the project's folder and run the command there, not inside the agent |
| `is not the key of an approver` | Run `specmaker approvers add`. If it prints a line for an administrator, that person adds it to the list |
| You forgot your passphrase | [Replace the key](reference/project.md#a-lost-key-or-passphrase) |
| The agent ignores specmaker | Name it: start with `/specmaker`, `@specmaker` or `$specmaker`. Then run `specmaker doctor` |
| Any other message | Show it to your agent, or look it up in [troubleshooting](reference/troubleshooting.md) |

## Where to go next

- [Words](words.md): what "gate", "lite" or "archive" mean, in one sentence each.
- [Walkthrough: lite](walkthrough-lite.md): the same kind of change, with everything the agent does behind the scenes.
- [The guide](guide.md): daily work, larger changes and teams.

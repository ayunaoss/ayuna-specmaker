# Ayuna specmaker

**Your agent writes the code. You decide what gets built, and can prove it.**

Coding agents are fast, but they guess, forget and say "done" too early. Specmaker is a small helper
for your agent that stops this. Before any code is written, the two of you settle what
to build. Afterwards, tests and an independent check show that it was built.

**Supported harnesses:** Claude Code, OpenCode, Codex and Antigravity. The way of working is the same in each
([what is tested so far](https://github.com/ayunaoss/ayuna-specmaker/blob/main/README.md#update)).

```mermaid
flowchart LR
  A([You say what<br/>you want]) --> B[The agent asks,<br/>and writes it down] --> C[Independent<br/>reviewers check it] --> D{{You approve}} --> E[The agent builds<br/>and tests it] --> F{{You sign}} --> G[(The description of<br/>your system is up to date)]
```

## New here?

**[Make your first change](first-change.md).** It starts from zero and explains every step. If a word is unclear, look
in [Words](words.md).

## What you do, and what you don't

| You | Your agent, with specmaker |
|---|---|
| Say what you want, in your own words | Asks what is unclear, one question at a time |
| Answer questions | Writes the design, the plan, the tests and the code |
| Approve or reject, at a few clear points | Runs the checks, and calls independent reviewers |
| | Remembers where you stopped, also in a new session |

There is nothing to learn by heart. The agent asks the command `specmaker` for the next step, and the command checks what
an agent shouldn't be trusted to check by itself.

## Find your page

| You want to | Read | Time |
|---|---|---|
| Install it and try it | [Your first change](first-change.md) | 20 minutes |
| Understand a word | [Words](words.md) | |
| Use it every day | [The guide](guide.md) | 15 minutes |
| Watch a small change, with all commands | [Walkthrough: lite](walkthrough-lite.md) | 10 minutes |
| Watch a larger one with open questions | [Walkthrough: full](walkthrough-full.md) | 15 minutes |
| Find the case that looks like yours | [Use cases](use-cases/index.md) | 5 minutes |
| Solve a problem | [Troubleshooting](reference/troubleshooting.md) | |
| Look something up | [Reference](reference/index.md) | |
| Know why it works this way | [Design](design.md) | |
| Move a project from 1.0 to 1.1 | [From 1.0 to 1.1](reference/setup.md#from-10-to-11) | 10 minutes |
| Come from 0.5.0 or older | [From 0.5 to 1.0](from-0.5.md) | |

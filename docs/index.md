# Ayuna specmaker

**Your agent writes the code. You decide what gets built, and can prove it.**

Specmaker is a command and one small skill for coding agents: OpenCode, Claude Code, Codex and
Antigravity. It turns an idea into a settled design, a reviewed plan and verified code, and keeps
one master design that always says how your system works today.

```mermaid
flowchart LR
  Y([You]) -- talk --> A[Your agent]
  A -- "specmaker next" --> C[The command:<br/>next step, guides, checks]
  C --> A
  A -- writes --> F[(Files in your repository:<br/>design · plan · evidence)]
  Y == "specmaker sign" ==> F
  F -- "specmaker audit" --> CI[CI and auditors]
```

You talk to your agent as you always do. The agent asks the command what comes next, and the command
checks what a model shouldn't be trusted to check. When a decision is due, **you** sign it.

## Start here

| You want to | Read | Time |
|---|---|---|
| Get going | [The guide](guide.md) | 15 minutes |
| See a small change from request to archive | [Walkthrough: lite](walkthrough-lite.md) | 10 minutes |
| See a feature with open questions | [Walkthrough: full](walkthrough-full.md) | 15 minutes |
| Find the case that looks like yours | [Use cases](use-cases/index.md) | 5 minutes |
| Look something up | [Reference](reference/index.md) | |
| Know why it works this way | [Design](design.md) | |
| Come from 0.5.0 or older | [From 0.5 to 1.0](from-0.5.md) | |

## Try it in five minutes

```bash
uv tool install ayuna-specmaker              # once per computer
cd your-project
specmaker init --tools claude,opencode       # name the tools you use
```

Then tell your agent (`@specmaker` in OpenCode, `/specmaker` in Claude Code and Antigravity,
`$specmaker` in Codex):

```text
@specmaker set this project up
@specmaker Session tokens never expire. I want them to time out after inactivity.
```

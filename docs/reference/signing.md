# Decisions and signatures

Nothing of weight happens without a decision of a named person, and each decision is a signed file in your repository.

```mermaid
flowchart LR
  D1["001-design<br/>.json + .sig"] --> D2["002-sprint<br/>.json + .sig"] --> D3["003-sprint<br/>.json + .sig"]
  D1 -. covers .-> C1[Design files, plan,<br/>reports, appetite]
  D2 -. covers .-> C2[Code, test results,<br/>verifier report]
  D3 -. covers .-> C3[Code, test results,<br/>verifier report]
```

Each statement holds the hash of the one before it, so none can be changed, removed or slipped in unnoticed.

## What a statement holds

`approvals/001-design.json` is a statement of exactly what you approved:

- the fingerprint of every design file, of the plan, and of each reviewer's report
- the [rework table](system-map.md#rework-when-a-design-changes-and-the-code-is-there-already), and which components get a new revision
- the text in `docs/design/` that your design replaces, kept in `replaced.json`, so that a later drop can put it back
- the appetite, the quality gates, everything you accepted by name
- your name and the time, the change, the repository, and the hash of the statement
  before it

**Your signature on a design writes it into `docs/design/`** at once, marked as not built yet. The `git` command that `sign` prints at the end
commits both.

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
| A design with its plan and appetite; a design alone (kinds `docs` and `design`); the plan of a `build` change | `ask <id> design` |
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
([project](project.md)), and let **CI be the place that enforces**: `audit --base origin/main`,
run against a signer list that lives in CI configuration ([CI and audit](ci-and-audit.md)).

**Changing modes.** If the `Human gates` line is missing or unreadable, the
script uses `signed`. The stricter of `project.md` and the mode a change started
with applies. Loosening a change is itself a signed decision:
`specmaker ask <id> mode unsigned --reason "..."`.

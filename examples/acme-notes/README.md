# Example: Acme Notes

A tiny Python project used by the specmaker [session timeout story](../../docs/use-cases/session-timeout.md).
It has been through two changes. `baseline-session` described how sessions
behaved, on the lite track. `idle-session-timeout` changed them, on the full
track. Both are archived, so you see everything a finished change leaves behind.

| Where | What to look at |
|---|---|
| `docs/design/index.md`, `docs/design/notes-api/` | The master design, as it is after both changes: the overall design, and the folder of its one component |
| `docs/index.md`, `zensical.toml` | The start page and the settings of the website: run `uvx zensical@0.1.8 serve` in this folder |
| `docs/design/decisions/idle-session-timeout.md` | The record of the change: why, decisions, build, and the text it brought into the master |
| `specmaker/project.md` | A filled project charter, including Quality Gates and two rules added by the retro |
| `specmaker/archive/2026-11-13-idle-session-timeout/` | The work and the proof: ledger, reviews, decisions, backlog, sprints, retro |
| `.agents/skills/specmaker/`, `AGENTS.md`, `opencode.json` | What `specmaker init --tools opencode` wrote for the agent: the skill, the block of instructions and the command rules |
| `src/notes/`, `tests/` | The implementation; the name of a test says which scenario it proves (`__SESS_02_3`) |

Try it from this repository:

```bash
cd examples/acme-notes
specmaker status
specmaker design SESS-02
specmaker trace
```

The decisions in the `approvals/` folders are **unsigned**, so that
the example needs nobody's SSH key. New projects sign theirs.

You can't continue the archived changes here, and `specmaker audit` can't check them:
both need the Git history they were made in, and this folder comes without it. To
try a change of your own, copy the folder, run `git init`, commit, and start with `specmaker new`.

`tests/make_example.py` in the specmaker repository writes these files by running
the real commands, and a test checks that they still match.

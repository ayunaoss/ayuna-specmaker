# Example: Acme Notes

A tiny Python project used by the specmaker [walkthrough](../../docs/walkthrough.md).
It shows one full-track change, `idle-session-timeout`, taken through every
phase and stopped just before archiving, so you can run the last step
yourself.

| Where | What to look at |
|---|---|
| `specmaker/project.md` | A filled project charter, including Quality Gates and two rules added by the retro |
| `docs/design/README.md`, `docs/design/areas/` | The master design **before** the change is archived |
| `docs/design/decisions/idle-session-timeout.md` | The record of the change: why, decisions, build, and the new text for the master |
| `specmaker/changes/idle-session-timeout/` | The work and the proof: ledger, reviews, accreditation, backlog, sprints, retro |
| `src/notes/`, `tests/` | The implementation; tests name scenario IDs (`__SESS_02_3`, `covers: SESS-02.3`) |

Try it from this repository:

```bash
cd examples/acme-notes
specmaker status
specmaker check idle-session-timeout
specmaker trace idle-session-timeout
specmaker archive idle-session-timeout --dry-run
```

To see the archive step for real, copy the example somewhere first, so that
this folder stays as it is:

```bash
cp -r examples/acme-notes /tmp/acme-notes && cd /tmp/acme-notes
specmaker archive idle-session-timeout
cat docs/design/areas/identity/session.md   # SESS-02 modified, SESS-03 added
cat docs/design/README.md                   # a key decision and the clock rule added
```

The example's `project.md` uses `Human gates: terminal`, so you can run it
without registering an SSH key. New projects default to `signed`.

Note: the example is not a git repository, so the sprint sign-offs show a
warning that the file boundary was not checked. In a git project that check is
enforced.

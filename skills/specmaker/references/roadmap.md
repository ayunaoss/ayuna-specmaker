# Roadmap

Optional. A milestone is the **epic**, and each change in it a **feature**
(`sizing.md`). Use it when a larger goal takes several changes and you want to see
progress toward it ("M1 identity, M2 storage, M3 agents"). It is for planning
only: nothing is gated on it. A hard order between two changes is
`set <id> depends_on <other>`. Without `specmaker/roadmap.md`, nothing on this
page applies, and it works with or without a system map.

## The file: `specmaker/roadmap.md`

```markdown
# Roadmap

## Milestone: m1-identity
- Goal: users sign in with SSO and have roles.
- Changes: add-sso-login, role-model

## Milestone: m2-storage
- Goal: documents are stored and searchable.
- Changes: doc-store, search-index
```

Milestones are in file order. Each lists change ids, whether the change exists
yet or not. Other headings and prose are allowed between milestones. Edit the
file directly and have the edit reviewed; it does not change through a change.

## How progress is read

- A listed change is **planned** (no change folder), **active** (with its
  phase) or **archived** (matched by the id in the archived `change.json`).
  If an active and an archived change share an id, the active one counts.
- A milestone is **done** when it lists at least one change and all of them
  are archived. The first milestone that is not done is the **current** one.
- Adding a change to a done milestone opens it again. That is replanning, and
  `roadmap` names the open change.
- A change that was dropped or restarted under another id stays **planned**
  and holds its milestone open: remove or rename it in `roadmap.md`.

## Rules the script checks

- Milestone names are kebab-case and unique; each milestone has a `Goal`.
- A milestone heading is exactly `## Milestone: <name>`; one at another level
  is an error, not skipped.
- Only `Goal` and `Changes` are fields: any other `- Field:` bullet is an
  error, so a typo never drops a list silently. `Changes` takes a comma list
  (which may wrap onto indented lines) or one `  - <id>` nested bullet per
  change.
- Change ids are kebab-case, and a change is listed once, in one milestone.
- `new` refuses an id that an archived change already used when the roadmap
  lists that id, because the roadmap would count the new work as done.
- Warnings: a milestone with no changes yet (it is never done), a change that
  is active while an earlier milestone is open, and an active change in no
  milestone.

## Commands

- `roadmap`: progress per milestone, the state of each change, and warnings
  (`--json` for tools).
- `roadmap --lint`: every rule above; exit 1 on errors. `doctor` runs it too.
- `status <id>` shows the change's milestone; `archive` says when the change
  completes its milestone (`--dry-run` says it would).

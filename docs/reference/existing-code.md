# Existing code

Don't try to describe the whole system at once. Start with the area you are about to
change.

```text
/specmaker we want to start using specmaker. First capture how sessions work today.
```

```mermaid
flowchart TD
  A["init"] --> B["docs change:<br/>baseline-session"] --> C[Page with today's<br/>behaviour] --> D{{You sign}} --> E["archive"] --> F[Next: a real change<br/>on this page]
```

The agent:

1. asks you to run `specmaker init` ([your project](setup.md#your-project)) and fills `project.md` from what it can see (CI config, test
    command, stack), asking about anything it cannot verify
2. runs `specmaker new baseline-session --track lite --kind docs`: a change of the design that
    builds nothing
3. fills the record. Section 8 describes the component, such as `notes-api`, in a few lines. Then it adds a page whose requirements describe **current**
    behaviour. Each one points at the line of code that does it, in a comment, and `check` refuses one without it:

    ```markdown
    ### Requirement: [SESS-02] Session validity
    Change: added

    The system SHALL accept a session token until the user signs out.
    <!-- code:src/notes/session.py:41 -->
    ```

4. runs the two reviewers and `specmaker ask baseline-session design`; with your signature you
    confirm "yes, that is really how it behaves", and the page is written to `docs/design/`
5. goes straight to retro (`specmaker phase baseline-session retro`), then archives. The code is there already, so nothing waits to be built

Now `docs/design/notes-api/identity/session.md` exists, and the next real change
can modify it. The example's page was made this way:
[`baseline-session`](https://github.com/ayunaoss/ayuna-specmaker/blob/main/examples/acme-notes/docs/design/decisions/baseline-session.md).

## Drop a change

**A draft**, on which nobody signed or agreed anything, is deleted with its record, and
the ID is free again. The agent asks you first:

```bash
specmaker archive share-by-mail --dry-run --dropped "Customers use the existing export"
specmaker archive share-by-mail --dropped "Customers use the existing export"
```

**After that**, ending it is a decision that you sign. The record stays, marked Dropped,
and the folder moves to the archive:

```bash
specmaker ask share-by-mail rewind --to change                                 # only if a sprint started: takes its code back; you sign
specmaker ask share-by-mail drop --reason "Customers use the existing export"  # you sign
```

If you had signed its design, the drop puts the text from before back into `docs/design/`. `ask drop` shows which parts go back, and what was
designed on top of them. If a later change altered the same text, it refuses: then a new change writes what is right now.

`ask drop` also lists files that still differ from what they would be without the change. If one
is a teammate's or another change's work, or others need it, accept it by name:
`--accept unchanged:src/export.py "the fix for the empty file is needed anyway"`.

The master is untouched. If the idea returns later, `specmaker new share-by-mail --again`
starts it as `share-by-mail-2`; its row of the roadmap follows the newest
attempt.

## Start again without `specmaker/`

`docs/design/` is complete without the `specmaker/` folder. If that folder is
gone, `specmaker init` keeps the design as it is and creates a new, empty workspace:

- The records that are there become history. They must be on your main branch
  unchanged. `init` lists them in `specmaker/old-records.json`; don't edit
  that file or the records.
- Records that were never built (neither Built, Settled nor Dropped) are printed. Drop each one
  (`specmaker archive <id> --dropped "<reason>"`) or start it again (`specmaker new <id> --again`).
- Fill in `project.md` again; approvals and backlogs of the old workspace are gone,
  except in the Git history.

This works for a design in the current format only. Older workspaces have no
`docs/design/`, so finish their open changes with the version that made them.

## Check the design against the code

Run this when code may have changed outside specmaker: hotfixes, other teams, or
months later.

```text
/specmaker check notes-api/identity/session for drift
```

1. A cheap signal: `specmaker trace --capability notes-api/identity/session` lists
    scenarios of the master that no test names.
2. The agent then reads the page of each capability and its code, one at a time, and
    writes `specmaker/drift-YYYY-MM-DD.md` listing only the differences, with
    `code:path:line` evidence.
3. For each difference, you decide: is the **code** wrong (fix it) or the
    **design** outdated (open a lite or docs-only change)?

The master is never edited directly.

# Adopting: describe an existing codebase

1. The user runs `init`. Then fill in `project.md` from what the repository shows
   (stack, CI, test command). Ask about anything you cannot verify.
2. Pick one capability at a time, starting with the area about to change.
   Never describe the whole system in one go.
3. Run `new baseline-<capability> --track lite --kind docs`.
4. Fill the record. In section 8, add requirements that describe **current**
   behaviour, each citing the code that proves it
   (`<!-- code:src/auth/session.ts:42 -->`), and the data, interfaces and flows
   worth knowing. Sections 5 and 7 are left out.
5. In a repository of several parts, describe them the same way in
   `components.md` (`guide system-map`); a change that adds no requirement needs
   `set <id> skip_specs true`.
6. Review it (accredit guide). The person who signs confirms that the behaviour is real.
7. Go `phase <id> retro` (a docs-only change skips scrum and sprint), write a
   short `retro.md` (retro guide), then archive.
   Put scenario IDs into the names of existing tests over time.
8. When every area has its page, remove the block "Everything else" under Not
   covered yet in the last of these changes.

## Starting again without `specmaker/`

`docs/design/` is complete without the workspace. If `specmaker/` is gone, `init`
keeps the design and creates a new, empty workspace:

- It stops when `docs/design/` holds files in another format, and lists them,
  or when a record there isn't on main as it is.
- It lists the existing records in `specmaker/old-records.json`. They are
  history: never edit them.
- It prints records that were never built. Ask the user about each: drop it
  (`archive <id> --dropped "<reason>"`), or start it with `new <id> --again`.
- Fill in `project.md` again with the user, with the master as the starting
  proposal. Then go on with new changes as usual.

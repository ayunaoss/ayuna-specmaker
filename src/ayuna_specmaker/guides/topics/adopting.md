# Adopting: describe an existing codebase

1. The user runs `init`. Then fill in `project.md` from what the repository shows
   (stack, CI, test command). Ask about anything you cannot verify.
2. Pick one capability at a time, starting with the area about to change.
   Never describe the whole system in one go.
3. Run `new baseline-<capability> --track lite --kind docs`.
4. Fill the record. In section 8, add requirements that describe **current**
   behaviour, each with the line of the code that does it
   (`<!-- code:src/auth/session.ts:42 -->`; `check` refuses one without), and the data, interfaces and flows
   worth knowing. Sections 5 and 7 are left out.
5. The first change for a part also adds its component: the page
   `<component>/index.md` (`guide system-map-page`). One program is one component
   with `Path: .`.
6. Review it (accredit guide). The person who signs confirms that the behaviour is real.
   The signature puts the pages into `docs/design/`.
7. Go `phase <id> retro` (a docs-only change skips scrum and sprint), write a
   short `retro.md` (retro guide), then archive.
   Put scenario IDs into the names of existing tests over time.
8. When every capability has its page, remove the block "Everything else" under Not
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

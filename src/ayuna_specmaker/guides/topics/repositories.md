# A design in one repository, its code in others

Use this only when the code of a system lies in several repositories. Otherwise everything is in one project, and
this page doesn't concern you.

- The **design project** has `docs/design/`, the roadmap and every decision about the design.
- A **linked project** has code. Its `project.md` names the design project and itself, and `specmaker/design/`
  is a copy of the part of the design that it needs. Its own `docs/` is ordinary code.

Specmaker never uses the network. People and CI fetch. Each command reads the main branch of a checkout on this
machine, as it was fetched last. Never fetch, pull or switch branches in another checkout without the user's yes.

| The user sets | So that |
|---|---|
| `SPECMAKER_DESIGN=<folder>` in a linked project | specmaker sees when the design moves on |
| `SPECMAKER_PROJECTS=<project>=<folder>:<project>=<folder>` in the design project | code of the other projects can be read |

## In the design project

1. `implementations.md` names the project of each place: `- Project: app-b-repo`. A component may be built in several
   projects, and a project may build several components. `here` is the design project itself.
2. Use the kinds `design`, `docs`, `roadmap` and `spike`. A `code` change builds only what is `here`.
3. Impact: `design --projects` shows where each project is checked out, or `UNKNOWN`. Read the code there. Evidence names the
   project: `code:app-b-repo:src/read.py:42`. Without a checkout you can't know, so a row can't say `not affected`:
   ask the user for the checkout, or answer `rework`.
4. When a project has built something and it is on main there, run `specmaker complete --from <its checkout>`. It checks the
   signatures, the code and the revision, and copies the signed statements to `specmaker/completions/`. That needs no new signature.
   Bring it to main with a pull request.
5. To remove a component that is built elsewhere, a `design` change is enough. Tell the user which project then has to delete its code, in an ordinary pull request there.

## In a linked project

1. `specmaker design --from <checkout of the design project>` takes the signed design in. Commit it. Never edit `specmaker/design/`:
   `design --lint`, `audit` and `sprint-start` find it.
2. `next` lists what waits to be built here. `new <id>` starts a `build` change, the only kind here (`guide building`).
3. **Something is missing or wrong in the design:** stop, and tell the user. A `design` change in the design project corrects it.
   Then `design --from` again, and `check <id>` prints the new row for build.md.
4. A sprint starts only when the copy is current and everything the components need is complete, also what other projects build.
   If it says that another project isn't finished although it is, its work isn't reported yet, or the copy is older than the report:
   `design --from` again.
5. After `archive` and the merge, tell the user that the design project can record it with `complete --from`.

| Message | What to do |
|---|---|
| `the design moved on since the copy was made` | `design --from`, then `amend` the open change if `check <id>` names a new revision |
| `no checkout of it is known here` | The user sets `SPECMAKER_DESIGN`. Never invent a folder |
| `has built r1 in '...', and r2 is signed` | The project builds r2 first. Both are reported together |
| `its signature doesn't verify` | The signer isn't on the list of approvers of the design project. A person decides about that |

## Contracts

The signed file in `docs/design/<component>/contracts/` counts. When the code has it too, the implementation says where:

```markdown
- Contracts: lib-a/api: `client/api.yaml`, lib-a/events: `client/events.py` (generated)
```

- Without a note it is a copy, and it must be the same, at the latest in the last sprint.
- `(generated)` is for a file that is made from the contract or has another form. The verifier compares the two.
- The implementation must cover the component of the contract, or one that uses it. The file lies in its folders.

This works in one repository too.

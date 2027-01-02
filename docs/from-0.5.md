# From 0.5 to 1.0

You go straight to the newest version, which this page calls 1.0: 1.1 works the same way here.

There is no upgrade tool. You finish on 0.5.x, keep the history in Git, and start fresh. Version 1.0 refuses to work
in a `specmaker/` folder of 0.x and names this page.

```mermaid
flowchart TB
  subgraph old [On 0.5.x]
    direction LR
    A[Finish or drop<br/>open changes] --> B[Tag and push:<br/>specmaker-0.5-final]
  end
  subgraph new [On 1.0]
    direction LR
    C[Remove the old<br/>folder and skills] --> D["specmaker init"] --> E[Describe the design,<br/>part by part] --> F[Unfinished features<br/>into the roadmap]
  end
  old -- "old specs are read from the tag" --> new
```

Old and new files never sit side by side: both versions use the folder name `specmaker/`, with different
formats, so the old one goes before `init` runs.

**The steps at a glance:**

| Step | What you do | Done when |
|---|---|---|
| 1 | Finish or drop all open work on 0.5.x (steps 1 and 2 of [Finish on 0.5.x](#finish-on-05x)) | `verify` passes on main, and no change is active |
| 2 | Tag that state and **push the tag** (step 3 there) | `git ls-remote --tags origin` lists it |
| 3 | List removed requirement IDs; copy the approver list (steps 3 and 4 there) | Both are kept outside `specmaker/` |
| 4 | Remove the old skills, folder and `AGENTS.md` block, then install 1.0 and run `init` (steps 1 and 2 of [Start fresh](#start-fresh)) | `doctor` passes; first pull request merged |
| 5 | Add the CI check (step 3 there) | `audit` is a required check |
| 6 | Write the current design from the tag and the code, area by area (step 4 there) | No area you need is under "Not covered yet" |
| 7 | Rename tests so that their own names hold the scenario IDs (step 4 there) | `trace` lists no scenario without a test |
| 8 | Put unfinished features into the new roadmap (step 5 there) | The `roadmap` change is signed |

**Where 1.0 gets the context of earlier work:** in step 6, from the old specs, decisions
and system map, read from the tag, and from the code they are compared with.
Commit messages aren't used. After that, new work starts from `docs/design/` and the
code. Without the tag only the code is left, and code doesn't say why.

## What breaks

| Area | Change |
|---|---|
| Installation | uv and `init`; `npx skills`, the plugins and `install.sh` end. Python 3.12, fetched by uv |
| Skills, commands, settings | One skill, `specmaker`. `sign` and `audit` replace `accredit`, `approve-plan`, `signoff` and `verify`; the guide lists all commands and settings |
| Design documents | One record per change; the current design is in `docs/design/` |
| Tests | IDs in test **names** and JUnit results. Without them, scenarios are gaps |
| Gates | A `security` gate; without it, each sign-off shows a gap |
| Modes | `terminal` and `chat` become `unsigned` |
| Roadmap | Feature tables. `depends_on` becomes `Needs`, and designs wait for them |
| Backlog | Stories name their `**Design**` sections. Stories and tasks must say what they need. Spike stories become spike features |

## Finish on 0.5.x

Until this is done, don't update the skills: once 1.0 is on specmaker's main branch, the old
update commands no longer work. The last 0.5.x version is specmaker's tag `v0.5.0`.

1. Start nothing new. On every branch, finish and archive each open change, or
    drop it. 0.5.x has no drop command: revert the change's code and delete its folder.
    Where approvals already on main move to the archive or are deleted, `verify --base`
    fails (a known 0.5.0 issue), and an administrator merges knowingly.
    Text of an idea or a draft can be kept elsewhere and used on 1.0.
2. Merge everything to main. `verify` passes there, and no change is active.
3. Tag that commit and push the tag. It keeps the specs, decisions and signed approvals:

    ```bash
    git switch main && git pull
    git tag -a specmaker-0.5-final -m "Last state on specmaker 0.5.x"
    git push origin specmaker-0.5-final
    git ls-remote --tags origin specmaker-0.5-final    # must print a line
    ```

    To check an old approval later, check out the
    tag and run `verify` from specmaker's own tag `v0.5.0`. It needs the approver list,
    which is outside the repository: keep a copy of the 0.5.x one. It is the file that
    `SPECMAKER_ALLOWED_SIGNERS` names, else `~/.config/specmaker/allowed_signers` or
    `/etc/specmaker/allowed_signers`; CI may have its own.

4. List the IDs of requirements that were removed on 0.5.x; the archived delta specs
    name them under `## REMOVED Requirements`.

## Start fresh

Steps 1 and 2 are one pull request.

1. Remove the seven old skills (or the plugin), the `specmaker/` folder and the old
    block in `AGENTS.md` and `CLAUDE.md`. If CI runs `verify`, remove that job and take it off the
    required checks, or later pull requests wait for it forever. An administrator merges, because
    the proof leaves the current files. Move files of
    your own out of `docs/design/`, because `init` stops on them.

    | Installed with | Remove the old skills with |
    |---|---|
    | `npx skills` | `npx skills remove`, then choose the seven `specmaker*` skills; `-g` for a global install |
    | Claude Code plugin | `claude plugin uninstall specmaker@ayuna` |
    | Codex plugin | Its entry in `.codex/config.toml`, or the plugin browser |
    | Antigravity plugin | Its plugin command; `agy plugin --help` lists it |
    | `install.sh` | `install.sh --uninstall` from specmaker's tag `v0.5.0`, with the options used to install |

    Each person also removes global copies on their own machine. Then, on a new branch:

    ```bash
    git switch -c specmaker-1.0
    git rm -r specmaker
    git ls-files --others specmaker    # lists files that Git doesn't track
    ```

    Look at what that lists, keep what you need elsewhere, and delete the rest of the folder:
    `init` stops on files in the old format.

2. Install 1.0 and set it up for the tools you use:

    ```bash
    uv tool install ayuna-specmaker
    specmaker init --tools claude,opencode,codex,antigravity
    ```

    The package is **`ayuna-specmaker`**; the one called `specmaker` is someone else's
    project. Then enter the stack, rules, gates
    and approvers (with display names) again (`specmaker approvers add` asks for all it needs); the old `project.md` in the tag helps. Give the
    test gates a results file, add it to `.gitignore`, and name a `security` gate
    ([quality gates](reference/project.md)). `unittest` can't write such a file; `pytest` runs the same tests and can. Run
    `specmaker update` if you change `Human gates` afterwards, because the command rules follow it. Merge when `doctor`
    passes and you have run the command of each gate once by hand: `doctor` doesn't run them.

3. In a second pull request, add the [check in CI](reference/ci-and-audit.md#run-the-check-on-any-git-host). It works on any Git host. Put the
    approver list in a protected variable of your Git host, so that no pull request can change
    it, and make `audit` a required check. It needs a 1.0 workspace on main, so it
    can't be in the first one.
4. Write the master with one or more `docs` changes (`specmaker new <id> --track lite --kind docs`; lite is enough here,
    also for login, because nothing is built): the agent
    reads the old specs, ADRs and system map from the tag, for example
    `git show specmaker-0.5-final:specmaker/system.md` where the project has a system map, and compares them with
    the code. The first change for a part of the system also describes that part, its component ([components](reference/system-map.md)).
    Requirements keep their wording and IDs. What the code no longer does is
    left out and listed with the reason in section 2 of the record. Tests count once the
    ID is in the test's own name; a `covers:` comment no longer does. `trace` lists the rest; rename those tests in a
    pull request of their own, without a change folder, after the `docs` change is archived.
    Reviewers get both texts: name the tag and the old files in section 2 of the record, because the instructions point
    there. A corner case where the old wording and the code differ is a question for you, not for the agent. Follow-ups
    that the old ledgers and retros left open, such as a missing test, go into the roadmap or your tracker. A person signs.
5. Unfinished features go into the new roadmap, under their milestones, through a signed
    `roadmap` change. Leave out needs that were finished on 0.5.x.

Until step 4 covers an area, it stays under "Not covered yet" in the master.

## What you give up

- Old approvals are no longer checked by `audit`; the tag and 0.5.x still can.
- 1.0 doesn't know the IDs of requirements removed on 0.5.x, so it can't refuse
  their reuse. The first `docs` record lists those collected in step 4 of "Finish on 0.5.x", for reviewers of later changes.
- Going back means restoring the tag. Work done on 1.0 can't be read by 0.5.x.

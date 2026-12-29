# CI and audit

Local checks catch mistakes. **CI is where the rules are enforced**, because an agent can't
change the version, the command or the list of approvers there. The job runs one command:

```bash
specmaker audit --base origin/main --allowed-signers <list of approvers>
```

```mermaid
flowchart LR
  PR[Pull request] --> A{"audit --base main"}
  L[(Approvers:<br/>CI settings)] --> A
  A -- "all signed, code as signed" --> OK[Merge]
  A -- otherwise --> NO[Fails, and says<br/>what to do]
```

It fails the pull request when, for example:

| Finding | What to do |
|---|---|
| Code differs from what was signed, or no new signature covers it | Run the sprint again in this pull request: `sprint-start <id> <n>`, gates, verifier, `ask` and `sign` |
| A sprint is started and not signed | Finish and sign it |
| A statement on main was changed or lost, or an approved change is gone | Restore the files; statements are never edited |
| Signed code of two changes | One pull request for each |
| Code beside a design that nobody approved yet | Approve the design first, or move the code out |
| Code without a change that touches the files of an open approved change | Do it in that change, or after it |
| The master differs from what `archive` writes | Undo the edit. After a merge of main: revert the archive commit, merge main and archive again |
| Shared paths or gates in `components.md` were edited beside other work | A pull request of their own |
| A new decision is unsigned or signed with a key that ended | Sign it with a valid key |

A checkout may convert line endings (`core.autocrlf`, common on Windows). Signatures cover exact
bytes, so `init` writes `specmaker/.gitattributes`, which switches that off for the workspace. Commit it.

Code without any change, and edits of `project.md` and `roadmap.md`, are listed and don't fail.
Read that list: loosening `project.md` shows there.

**GitHub.** Save this as `.github/workflows/specmaker.yml`:

```yaml
# .github/workflows/specmaker.yml - checks every pull request; make the job "audit" a required check
name: specmaker
on:
  pull_request:
    types: [opened, synchronize, reopened, edited]      # edited: also when the target branch changes
  merge_group:            # only needed with a merge queue
permissions:
  contents: read
jobs:
  audit:
    runs-on: ubuntu-latest
    environment: specmaker        # holds the list of approvers: only administrators edit an environment
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0          # the audit compares with main's history
          persist-credentials: false
      - uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2
      - name: Audit the pull request
        env:
          APPROVERS: ${{ vars.SPECMAKER_APPROVERS }}
          BASE: ${{ github.event.merge_group.base_sha || format('origin/{0}', github.base_ref) }}
        run: |
          printf '%s\n' "$APPROVERS" > "$RUNNER_TEMP/approvers"
          uvx ayuna-specmaker@1.0.0 audit --base "$BASE" --allowed-signers "$RUNNER_TEMP/approvers"
```

1. In the repository's settings, create the environment `specmaker` with the variable
    `SPECMAKER_APPROVERS`, and paste the content of your `allowed_signers` file. Everyone with
    write access can edit an ordinary repository variable of an organization, but only
    administrators edit an environment. Where your plan has no environments, use a variable of the organization.
2. Make the job `audit` a required check, next to the job that runs your tests and gates.
3. A pull request could change the workflow file itself, so let `CODEOWNERS` name a person for
    `.github/`, and require the review of code owners.

**Other hosts** run the same command, with the whole history (`git fetch --unshallow` if the
clone is shallow) and the target branch as `--base`. On GitLab, use a merge request
pipeline and a project variable, which only maintainers edit. Don't mark it as protected: a
pipeline of an unprotected branch wouldn't get it.

**Options.** With a workspace in a subfolder, write `specmaker audit --root <folder>/specmaker ...`.
`--require-hardware` insists on hardware keys. `--allow-unsigned` is for trials with
`Human gates: unsigned`. To also check the documents and that every scenario has a test, add
`specmaker design --lint && specmaker trace --strict`.

**What the host must enforce.** specmaker can't stop a push straight to main, or a person who
approves their own pull request:

| Setting | GitHub | GitLab | Azure DevOps |
|---|---|---|---|
| No self-approval | Always so | *Prevent approval by merge request creator* (Premium, Ultimate) | Leave *Allow requestors to approve their own changes* off |
| Approval renewed after changes | *Dismiss stale pull request approvals when new commits are pushed* | *Remove all approvals when commits are added to the source branch* (Premium, Ultimate) | *Reset all code reviewer votes* |
| Audit and tests pass | *Require status checks to pass before merging* | *Pipelines must succeed* | Required build validation |
| Branch up to date | *Require branches to be up to date before merging* | Merge method *Merge commit with semi-linear history* | Build expiration *Immediately when `<branch>` is updated* |
| No administrator bypass | *Do not allow bypassing the above settings* (off by default) | Only a convention | Give nobody the two *Bypass policies ...* permissions |

Squash, rebase and merge commits all work. Avoid a fast-forward merge of a branch that had main
merged into it: Git then can't tell what was on main before, and the audit may blame the wrong merge.

`doctor` prints this list when there are several approvers. **Without branch protection and CI,
team mode is only a convention.** Agents that open pull requests under another account can still
have them approved by "someone else", so the names of the approvers matter.

## Audit a project

Anyone with a clone of the whole history can check what was decided, without trusting the team:

```bash
specmaker audit --allowed-signers their_approvers --out audit.md
```

```text
# specmaker audit: PASS - 1 change(s), every decision holds

specmaker 1.0.0, commit 843bee339c8b, approvers: their_approvers

## Code on main today

- code changed since it was signed: 0
- code never signed that changed since 1.0 was adopted (9b4fadb81bc0): 0
- older code, not covered: 2 files

## session-expiry: Session expiry

Approved, full code change, specmaker/changes/session-expiry/

### Decisions of people

- approvals/001-design.json: design approved by Alex Doe (alex@example.com) at 2026-12-28T21:03:57+05:30; ED25519 key; on main since 2026-12-28; the design and plan of session-expiry
- approvals/002-sprint.json: sprint approved by Alex Doe (alex@example.com) at 2026-12-28T21:03:58+05:30; ED25519 key; on main since 2026-12-28; sprint 1 of session-expiry

### Design decisions

- D1: Keep last-seen in the session cookie store; decided by Ravi
...
```

`audit <id>` reports one change. The report names who approved or rejected what, when, why and with
which kind of key, and says what it can't prove. It also compares today's main with the
signatures: code that changed since it was signed, and code that changed without ever being signed.
Both are listed and don't fail, because small fixes without a change are allowed.

A statement that main once had must stay there. So don't take back a merged change with
`git revert`, which removes its statements and fails the audit: use `ask <id> rewind` or
`ask <id> drop`. If a trial is thrown away as a whole, with `specmaker/` and `docs/design/`, the
report of the next workspace only lists the statements that went with it.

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
| The pull request holds the signed design of a component and some of its code, and that code isn't what a signature covers | Build it with a `build` change, or move the code out. If a part of the component was built before, this is a remark and no failure |
| A file in `specmaker/` that doesn't belong there, such as a script | Move it to the code of the project: no signature covers that folder |
| A URL of a repository is missing in `project.md` | A person runs `specmaker update` and gives it |
| `there is nothing to check` | The job checked out the target branch, or `SPECMAKER_BASE` names the wrong one |
| `project.md` can't be read, or a gate in it is written in a way that hides what it does | Write the gate as in [quality gates](project.md) |
| Code without a change that touches the files of an open approved change | Do it in that change, or after it |
| The master differs from what the signed designs say | Undo the edit: `docs/design/` changes only with a signature on a design. After a merge of main with a conflict in it: take main's text, and `amend` the change, which signs its design again |
| The lines about what is built are out of date | Listed, no failure. It happens after a merge, because each branch knew only its own signatures. A person runs `specmaker update` and commits the result |
| The design is laid out as in 1.0, or the signature of its move is missing | A person runs `specmaker update` ([from 1.0 to 1.1](setup.md#from-10-to-11)) and commits all of its files |
| A new decision is unsigned or signed with a key that ended | Sign it with a valid key |

A checkout may convert line endings (`core.autocrlf`, common on Windows). Signatures cover exact
bytes, so `init` writes `specmaker/.gitattributes`, which switches that off for the workspace. Commit it.

Code without any change, and edits of `project.md`, `roadmap.md`, `zensical.toml` and `docs/index.md`, are listed and don't fail.
Read that list: loosening `project.md` shows there, also a gate that was taken out or a new shared path.

## Run the check on any Git host

The check is the same on GitHub, GitLab, Azure DevOps, Bitbucket and every other host. It is a small shell script that comes with specmaker, so nothing in it
belongs to one host. A **pipeline** is a file in your repository that tells the host what to run for a pull request (GitLab says *merge request*). In it, one line
does the work:

```bash
uvx ayuna-specmaker@1.1.0 guide ci > /tmp/specmaker-ci.sh && sh /tmp/specmaker-ci.sh
```

The machine that runs it needs Git, OpenSSH and [uv](https://docs.astral.sh/uv/). The script fetches the whole history and the target branch, fetches the design if it is in
[another repository](repositories.md#check-it-all), and runs the audit. It needs two settings:

| Variable | What it holds | Why it isn't in the repository |
|---|---|---|
| `SPECMAKER_BASE` | The branch that the pull request goes into. The host knows it: see the table below | It differs for each pull request |
| `SPECMAKER_APPROVERS` | The content of your `allowed_signers` file, the list of [approvers](project.md#approvers-and-signing-keys) | A pull request could add its own author to a list in the repository |

If one of them is missing or something can't be fetched, the check fails. It never passes by mistake because of a setting that you forgot.

| Host | `SPECMAKER_BASE` is | Where an administrator sets `SPECMAKER_APPROVERS` |
|---|---|---|
| GitHub | `github.base_ref` | A variable of an *environment*: everyone with write access can edit other variables of a repository |
| GitLab | `$CI_MERGE_REQUEST_TARGET_BRANCH_NAME` | A CI/CD variable of the project. Don't mark it as protected: a pipeline of an unprotected branch wouldn't get it |
| Azure DevOps | `$(System.PullRequest.TargetBranch)` | A variable of the pipeline, or a variable group |
| Bitbucket | `$BITBUCKET_PR_DESTINATION_BRANCH` | A repository variable |
| Any other | The name of the target branch | A setting that only administrators can change |

Below is a whole pipeline for each of the four. They follow the documentation of each host. The script in them is tested with every release of specmaker; the
pipelines around it weren't run on the hosts, so look at the first run.

**GitHub**, `.github/workflows/specmaker.yml`:

```yaml
name: specmaker
on:
  pull_request:
    types: [opened, synchronize, reopened, edited]      # edited: also when the target branch changes
  merge_group:                  # only needed with a merge queue
permissions:
  contents: read
jobs:
  audit:
    runs-on: ubuntu-latest
    environment: specmaker      # holds SPECMAKER_APPROVERS
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0
          persist-credentials: false
      - uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2
      - env:
          SPECMAKER_APPROVERS: ${{ vars.SPECMAKER_APPROVERS }}
          SPECMAKER_BASE: ${{ github.event.merge_group.base_sha || github.base_ref }}
        run: uvx ayuna-specmaker@1.1.0 guide ci > /tmp/specmaker-ci.sh && sh /tmp/specmaker-ci.sh
```

**GitLab**, `.gitlab-ci.yml`:

```yaml
specmaker:
  image: python:3.12-bookworm
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
  variables:
    GIT_DEPTH: 0
    SPECMAKER_BASE: $CI_MERGE_REQUEST_TARGET_BRANCH_NAME
  script:
    - pip install uv
    - uvx ayuna-specmaker@1.1.0 guide ci > /tmp/specmaker-ci.sh && sh /tmp/specmaker-ci.sh
```

**Azure DevOps**, `azure-pipelines.yml`. For Azure Repos, also add it as a *build validation* policy of the branch, because that is what starts it for a pull request:

```yaml
trigger: none
pool:
  vmImage: ubuntu-latest
steps:
  - checkout: self
    fetchDepth: 0
    persistCredentials: true    # lets the script fetch the target branch
  - task: UsePythonVersion@0
    inputs:
      versionSpec: "3.12"
  - script: |
      pip install uv
      uvx ayuna-specmaker@1.1.0 guide ci > /tmp/specmaker-ci.sh && sh /tmp/specmaker-ci.sh
    env:
      SPECMAKER_BASE: $(System.PullRequest.TargetBranch)
      SPECMAKER_APPROVERS: $(SPECMAKER_APPROVERS)
```

**Bitbucket**, `bitbucket-pipelines.yml`:

```yaml
image: python:3.12-bookworm
clone:
  depth: full
pipelines:
  pull-requests:
    "**":
      - step:
          name: specmaker
          script:
            - export SPECMAKER_BASE=$BITBUCKET_PR_DESTINATION_BRANCH
            - pip install uv
            - uvx ayuna-specmaker@1.1.0 guide ci > /tmp/specmaker-ci.sh && sh /tmp/specmaker-ci.sh
```

Then, on every host:

1. Make this check required, next to the one that runs your tests and gates.
2. Let a named person review every change of the pipeline file, because a pull request could edit it. Most hosts call this *code owners*.

**To see what the script does,** run `specmaker guide ci`, which prints it. You can also copy it into your pipeline. Then copy it again after each update of specmaker.

**Options.** With a workspace in a subfolder, write `specmaker audit --root <folder>/specmaker ...`.
`--require-hardware` insists on hardware keys. `--allow-unsigned` is for trials with
`Human gates: unsigned`. To also check the documents and that every scenario has a test, add
`specmaker design --lint && specmaker trace --strict`.

**What the host must enforce.** specmaker can't stop a push straight to main, or a person who
approves their own pull request:

| Setting | GitHub | GitLab | Azure DevOps | Bitbucket |
|---|---|---|---|---|
| No self-approval | Always so | *Prevent approval by merge request creator* (Premium, Ultimate) | Leave *Allow requestors to approve their own changes* off | *Minimum number of approvals*: the author's own doesn't count |
| Approval renewed after changes | *Dismiss stale pull request approvals when new commits are pushed* | *Remove all approvals when commits are added to the source branch* (Premium, Ultimate) | *Reset all code reviewer votes* | *Reset approvals when the source branch is modified* (Premium) |
| Audit and tests pass | *Require status checks to pass before merging* | *Pipelines must succeed* | Required build validation | *Minimum number of successful builds for the last commit with no failed builds and no in progress builds* |
| Branch up to date | *Require branches to be up to date before merging* | Merge method *Merge commit with semi-linear history* | Build expiration *Immediately when `<branch>` is updated* | *Maximum number of commits behind destination branch*, set to 0 |
| No administrator bypass | *Do not allow bypassing the above settings* (off by default) | Only a convention | Give nobody the two *Bypass policies ...* permissions | *Prevent a merge with unresolved merge checks* (Premium). Without it, all of these only warn |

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

specmaker 1.1.0, commit 843bee339c8b, approvers: their_approvers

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

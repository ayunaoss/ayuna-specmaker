# One design, several repositories

**Is all your code in one repository? Then you don't need this page.** It is for a system whose parts live in repositories of
their own: a library here, an application there, and one design that holds them together.

```mermaid
flowchart LR
  subgraph S[system-design]
    D[(docs/design/<br/>the whole design)]
  end
  subgraph L[lib-repo]
    LC[specmaker/design/<br/>copy] --> LK[code of lib-a]
  end
  subgraph A[app-repo]
    AC[specmaker/design/<br/>copy] --> AK[code of app-b]
  end
  D -- "design --from" --> LC
  D -- "design --from" --> AC
  LK -- "complete --from" --> D
  AK -- "complete --from" --> D
```

| Word | Meaning |
|---|---|
| **Design project** | The repository with `docs/design/`. Every decision about the design is signed there. It may hold code too |
| **Linked project** | A repository that builds a part of that design. It has a locked copy of the pages it needs |
| **Checkout** | A folder on your computer with a clone of a repository |

The rules are the ones you know: the design is signed first, and a component is built only when everything it needs is
[complete](system-map.md#when-a-component-can-be-built), in whichever repository that is built.

**specmaker never goes to the network.** You fetch with Git, and specmaker reads the checkouts on your computer. It
looks only at their branch `main`, as it was fetched last.

## A repository with only the design

The design project needs no code, and no linked project has to exist yet. You can design a whole system first, change that design
as often as you like, and let others build it later:

- **Each change is of the kind `design`.** You sign it once, and there is no sprint.
- **Say who will build each component,** with an implementation that names a repository, as in step 1 below. The repository doesn't have to be there yet.
- **You aren't asked about rework** for what nobody has built. The map says `built not yet` and what it waits for.
- **You need no tests or gates.** `specmaker doctor`, which you run in your terminal to check the setup, says so:

    ```text
    PASS  quality gates none needed here: every component is built in another project
    ```

If a linked project has built something and you didn't record it yet with `complete`, the design project can't know. Nothing is lost: once the
linked project takes in the new design, it shows the rework there.

## Every repository says where it is

A **repository URL** is the address that `git clone` takes, such as `https://git.example.com/acme/lib-repo.git`. It is a mandatory part of `specmaker/project.md`, under the
heading `## Projects`, in every setup:

| Your setup | What `## Projects` holds |
|---|---|
| A repository with only the design | `- Repository: <URL>`, and a line for each repository that builds something: `- lib-repo: <URL>` |
| One repository with design and code | `- Repository: <URL>` |
| A repository that builds a design from elsewhere | `- Repository: <URL>` and `- Design repository: <URL>` |

- **Who writes it:** `specmaker init` asks you, and proposes the URL that Git knows. The lines for other repositories come from you through your agent, which never guesses one.
- **Forms:** `https://<host>/<path>`, `ssh://<user>@<host>/<path>` or `<user>@<host>:<path>`. A URL with a password or token in it is refused, because the file is committed.
- **There is none yet?** Write `none yet`. `next`, `status` and `sign` keep showing it. The design repository of a linked project can't be `none yet`.
- **Is one missing or wrong?** Then work stops, and the message says which line to add. In the design project that is before the design can be signed.

specmaker itself never opens a URL. The check in CI does, and so do the people who have to find the code.

## Set it up

1. **The design project** is an ordinary specmaker project ([setup](setup.md#your-project)). Its page
    `docs/design/implementations.md` says which repository builds what. Your agent writes it into a change, and you sign it:

    ```markdown
    ### Implementation: libs

    - Project: lib-repo
    - Folders: `src/libs`
    - Covers: lib-a, lib-b

    ### Implementation: app

    - Project: app-repo
    - Folders: `src/app`
    - Covers: app-b
    ```

    You choose the names of the projects: small letters, digits and hyphens. `here` is the design project itself. One component can be built in
    several repositories, and one repository can build several components
    ([more about implementations](system-map.md#when-a-component-isnt-simply-one-folder)).

2. **In each other repository** a person runs this in the terminal, with the names of the two projects:

    ```bash
    specmaker init --design-project system-design --project lib-repo --tools claude
    ```

    It asks for two [URLs](#every-repository-says-where-it-is): of the design project, and of this repository. It writes them and both names into `specmaker/project.md`. The names never change afterwards. Its own `docs/` folder is left alone.

3. **Take the design in,** there too. You or your agent run it, with the folder where the design project lies on your computer:

    ```bash
    specmaker design --from ../system-design
    ```

    ```text
    ...
    new     pages/lib-c/index.md
    new     pages/lib-c/work.md
    took in the design of 'system-design' at commit 9996c0c5fa0c (main, 2027-01-02): lib-a r1, lib-b r1, lib-c r1
    ...
    commit it: `git add specmaker/design`
    ```

    Only the components that are built here come along, and what those need. All signatures are checked first.

4. **Say where the checkouts are,** in the settings of your shell, so that specmaker can compare by itself:

    | Variable | Set it in | Example |
    |---|---|---|
    | `SPECMAKER_DESIGN` | linked projects | `/home/alex/work/system-design` |
    | `SPECMAKER_PROJECTS` | the design project | `lib-repo=/home/alex/work/lib-repo:app-repo=/home/alex/work/app-repo` |

    `specmaker design --projects` in the design project lists which ones it knows.

**Who may sign.** Each repository checks the signatures against its own list of [approvers](project.md#approvers-and-signing-keys). So whoever signs the design must be on the list of the
linked projects too, and whoever signs code there on the list of the design project. With one list on your computer, that is already so.

**Gates** stand in the `project.md` of the repository where the code is built ([quality gates](project.md)).

## Who does what where

| In the design project | In a linked project |
|---|---|
| Ideas, decisions, the roadmap, the text of the design | Plans, code, tests |
| Changes of kind `design`, `docs`, `roadmap` and `spike`; `code` for what is built here | Changes of kind `build` only |
| You sign the design | You sign the plan and the sprints, as in [design first, build later](system-map.md#design-first-build-later) |

Is something missing in the design while you build? The agent stops and tells you. You correct the design in the design project, sign it there, and
take it in again with `design --from`.

## Report finished code

When the code is on `main`, the design project has to learn about it. There, you or your agent run:

```bash
specmaker complete --from ../lib-repo
```

```text
build-libs: lib-a r1 in libs, lib-c r1 in py, lib-b r1 in libs; signed by Ravi
...
bring it to main with a pull request: `git add specmaker/completions docs/design docs/index.md`
```

**You don't sign again.** specmaker reads the signatures from the other repository and checks them: is the person an approver here too? Is
the code still what was signed? Was it built to the latest design? Only then does it copy them into `specmaker/completions/` and mark the pages as built.

Other repositories that wait for `lib-a` run `design --from` once more. Their copy then says that it is complete.

## When the design changes

A new design of `lib-a` can make code wrong in every repository that uses it. So the [table of rework](system-map.md#rework-when-a-design-changes-and-the-code-is-there-already)
names the places in all of them, before you sign. The agent reads the code in the checkouts that `SPECMAKER_PROJECTS` names. A row that says "not affected" points to a place
there: `code:app-repo:src/app/b.py:12`. Without a checkout nobody can know, and specmaker refuses that answer.

Afterwards every linked project hears about it. `specmaker next` there says:

```text
design: the design moved on since the copy was made (main of 'system-design', 2027-01-02): lib-a: r2 is signed, and the copy has r1. Take it in with `specmaker design --from <checkout of the design project>`
```

A sprint can't start, be signed or be archived until the copy is up to date.

**Is a component removed?** Then you sign that in the design project, and the repository that has its code deletes it in an ordinary pull request.

## Contracts

A contract is an interface file that other parts rely on. The signed one lies in the design project, in `docs/design/<component>/contracts/`. Often the
code needs it too. Then the implementation says where its copy is:

```markdown
### Implementation: app

- Project: app-repo
- Folders: `src/app`
- Covers: app-b
- Contracts: lib-b/api: `src/app/api.yaml`
```

specmaker compares the two, and the last sprint can't be signed while they differ. If the file is made from the contract, or has another form, write `(generated)` after
it: ``- Contracts: lib-b/api: `src/app/client.py` (generated)``. Then the verifier, a fresh reviewer, compares them.

## Check it all

**Pull requests.** In a linked project, the [check in CI](ci-and-audit.md) needs the design too. It reads the URL of
the design project in `specmaker/project.md` and fetches the design from there, on any Git host. It fails when the copy was edited, or when the design moved on. It takes the URL from your
branch `main`, so that a pull request can't send it to another design.

Is the design project private? Then the job needs the right to read it, which you give it in the settings of your host. Or the pipeline checks it out itself, and the variable
`SPECMAKER_DESIGN` names the folder.

**Everything together,** for an auditor or for yourself, in the design project:

```bash
specmaker audit --with ../lib-repo --with ../app-repo
```

```text
...
- lib-repo, commit 8a6c729fca5f of 2027-01-02: code changed since it was signed: 0
...
## Components

- app-b: signed r1, built r1, complete
- lib-a: signed r1, built r1, complete
- lib-b: signed r1, built r1, complete
- lib-c: signed r1, built r1, complete

## Reported by other projects

- app-repo: build-app, lib-c in js, app-b in app; reported at commit c809636a891b of 2027-01-02
- lib-repo: build-libs, lib-a in libs, lib-c in py, lib-b in libs; reported at commit 8a6c729fca5f of 2027-01-02
...
```

In a linked project, `specmaker audit --with ../system-design` checks the copy.

## What it can't know

- **What you haven't fetched.** specmaker prints the date of the state it read. Only CI on a protected branch is sure to see the latest one.
- **What happened after a report.** `specmaker/completions/` proves who signed what. Whether the other repository still has that code shows only with `--with`.

[Several repositories](../use-cases/several-repositories.md) tells it as a story.

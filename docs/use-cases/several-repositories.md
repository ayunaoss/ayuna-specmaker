# Several repositories

> **New here?** **You need this page only if your system lives in several repositories.** Unclear words are in [Words](../words.md), and
> [One design, several repositories](../reference/repositories.md) has the rules.

Mira's team has three repositories:

| Repository | Holds |
|---|---|
| `system-design` | The design of everything, and no code |
| `lib-repo` | `lib-a` and `lib-b`, and the Python version of `lib-c` |
| `app-repo` | The application `app-b`, and the JavaScript version of `lib-c` |

`app-b` needs `lib-b` and `lib-c`, and `lib-b` needs `lib-a`. All three are cloned side by side on Mira's computer.
Every output below comes from a real run with small sample repositories, trimmed where marked `...`.

```mermaid
sequenceDiagram
  participant D as system-design
  participant L as lib-repo
  participant A as app-repo
  Note over D: Mira signs the design
  D->>L: design --from
  D->>A: design --from
  Note over A: app-b has to wait for lib-b
  Note over L: built and signed
  L->>D: complete --from
  D->>A: design --from
  Note over A: now app-b can start
```

## 1. Design everything in one place

In `system-design`, Mira tells the agent:

```text
/specmaker design lib-a, lib-b, lib-c and app-b. lib-repo builds the libraries, app-repo builds app-b and lib-c for JavaScript.
```

The agent asks for the URL of each of these repositories, because everyone who reads the design must be able to find the code. Mira gives them, and for a repository that
nobody has created yet the answer is `none yet`.

It makes a change of kind `design`. Mira reads it and signs once. Then `specmaker design --map` shows what waits, and where:

```text
...
lib-c  (library, built in py, js)
  signed r1, built not yet, not complete: the design 'first-design' isn't built in py, js: a change of kind `build` comes first
  capabilities: work
implementation libs: src/libs in the project lib-repo (covers lib-a, lib-b)
implementation py: src/py in the project lib-repo (covers lib-c)
implementation app: src/app in the project app-repo (covers app-b)
implementation js: src/js in the project app-repo (covers lib-c)
```

## 2. Connect the repositories

In `lib-repo`, Mira sets specmaker up once, and takes the design in:

```bash
specmaker init --design-project system-design --project lib-repo --tools claude
```

It asks for the URL of `system-design` and of `lib-repo`. CI later fetches the design from there.

```bash
specmaker design --from ../system-design
```

Both results are committed, and the repository's quality gates go into `specmaker/project.md`. `app-repo` gets the same. Mira also
puts the line `export SPECMAKER_DESIGN=...`, with the folder of `system-design`, into the settings of the shell.
From now on, `specmaker next` in `lib-repo` knows the work:

```text
no active changes. Start one with `new <id>`.
to build here: lib-a r1 in libs
to build here: lib-c r1 in py
to build here: lib-b r1 in libs
```

## 3. The application has to wait

Lena works on the application, and asks the agent in `app-repo` to build `app-b` right away. The plan is fine. The sprint doesn't start:

```text
== what this sprint needs: FAIL (2 error(s), 0 warning(s))
  ERROR   not ready: 'app-b' needs 'lib-b', and the design 'first-design' isn't built in libs: a change of kind `build` comes first
  ERROR   not ready: 'app-b' needs 'lib-a' (through lib-b), and the design 'first-design' isn't built in libs: a change of kind `build` comes first
```

## 4. Build the libraries, and report them

In `lib-repo`, Ravi says "Build what is waiting here". The agent plans, builds and tests. Ravi reads the code and signs it, and the pull request is merged.
`specmaker next` names the last step:

```text
built, and not known to be reported: build-libs. Once it is on main, in the project 'system-design': `specmaker complete --from <a checkout of this project>`
```

So in `system-design`:

```bash
specmaker complete --from ../lib-repo
```

```text
build-libs: lib-a r1 in libs, lib-c r1 in py, lib-b r1 in libs; signed by Ravi
...
bring it to main with a pull request: `git add specmaker/completions docs/design docs/index.md`
```

Nobody signs again: the signature from `lib-repo` counts, and specmaker has checked it.

## 5. Now the application

After that pull request is merged, Lena runs `specmaker design --from ../system-design` in `app-repo` and commits. The same sprint starts:

```text
build-app: sprint 1 active with S1, S2
the design: system-design, commit 2ef43e239b33 of 2027-01-02, as it was fetched last
...
```

## 6. A library changes

Months later, `lib-a` has to be faster. In `system-design`, the agent designs it and lists the code that could now be wrong, in every repository.
Mira sees that `lib-b` needs rework too, and signs. The map says so at once:

```text
...
lib-a  (library, built in libs)
  signed r2, built r1, not complete: the design 'faster-lib-a' isn't built in libs: a change of kind `build` comes first; rework from 'faster-lib-a' is open in libs: a change that builds it comes first
  capabilities: work
lib-b  (library, built in libs)
  signed r1, built r1, not complete: rework from 'faster-lib-a' is open in libs: a change that builds it comes first
...
```

In `lib-repo`, `specmaker next` reports that the design moved on. After `design --from`, the new work is on the list, and step 4 begins again:

```text
no active changes. Start one with `new <id>`.
to build here: lib-a r2 in libs
to build here: lib-b r1 in libs
```

## What was signed

| Where | What |
|---|---|
| `system-design` | Each design, once |
| `lib-repo`, `app-repo` | The code, as in any other project: on lite once at the end, on full the plan and each sprint |
| Reports between them | Nothing |

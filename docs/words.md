# Words

What the words mean, in plain language. You don't need to learn them: your agent knows them, and you can always ask it.

## The most important ones

| Word | Meaning |
|---|---|
| **Agent** | The program that writes code for you: Claude Code, OpenCode, Codex or Antigravity |
| **Harness** | Another word for the program that your agent runs in |
| **Skill** | The short text that teaches your agent to use specmaker. `init` writes it into your project |
| **Change** | One piece of work with a name, such as `idle-session-timeout`. It goes from the request to "done" |
| **Master design** | The folder `docs/design/`. It describes your system as you signed it, and says which parts aren't built yet |
| **Component** | One part of your system: an application, a library, a tool or a script. Each has its own folder in the master design |
| **Capability** | Something a component does, such as signing in. It has its own page in the folder of the component |
| **Record** | One file for each change that says why it was made, what was decided and what exactly changes |
| **Sign** | Approve or reject something with your personal key, by running `specmaker sign` in your terminal |
| **Sprint** | A small batch of building work that ends with your signature. It has nothing to do with weeks |
| **Archive** | Close a finished change: its design is marked as built, and its files move to `specmaker/archive/` |

## How much process

| Word | Meaning |
|---|---|
| **Track** | How much process a request gets: skip, lite or full |
| **Skip** | None. For a typo or an obvious fix, but not if it changes behaviour that the design describes |
| **Lite** | A little: a short design, your yes in chat, and one signature at the end |
| **Full** | Everything: a longer conversation, a signature for the design, and one for each sprint |
| **Kind** | What a change produces: code, pages about code that exists (`docs`), a list of features (`roadmap`), an answer (`spike`), a design to build later (`design`), or the code for it (`build`) |

## The six phases

| Word | In plain language |
|---|---|
| **Ideate** | Talk about the idea: why, what it touches, what could go wrong |
| **Propose** | Write down the decisions and exactly what will change |
| **Accredit** | Let reviewers look at it who don't know your conversation |
| **Scrum** | Cut the work into small steps. After that, you approve the design and the plan |
| **Sprint** | Build it, test it, check it, sign it |
| **Retro** | Note what was learned, and archive |

## Design

| Word | Meaning |
|---|---|
| **Impact** | What a change touches, and what must keep working |
| **Requirement** | One thing the system must do, with an ID such as `SESS-02` |
| **Scenario** | One example of a requirement that can be tested: given this, when that, then this. Its ID adds a number: `SESS-02.3` |
| **Unknown** | Something nobody knows yet, but the design depends on it |
| **Probe** | A quick experiment of about an hour that answers an unknown |
| **Spike** | A small change of its own whose only product is an answer |
| **Tripwire** | For a guess you accept: the sign that will show it was wrong |
| **Locked** | Approved, and protected: a later edit is noticed |
| **Amend** | Open a locked design again, on purpose. It is reviewed and approved again |
| **System map** | All components together, and which one uses which |
| **Implementation** | A place where components are built: one or more folders of code. Usually each component has one, its `Path` |
| **Design project** | When a system has several repositories: the one that holds the design |
| **Linked project** | A repository that builds a part of a design from another one. It has a locked copy of the pages it needs |
| **Contract** | An interface that other parts rely on, such as an API |
| **Depends on** | What a component needs to be there first: a library, a deployment setup or another component |
| **Revision** | The number of a component's latest signed design. Each signed change of it adds one |
| **Signed, and not built yet** | You approved this text, and the code for it isn't finished. The line stands under each such part of the master design |
| **Rework** | Changing finished code because the design it was built to has changed |
| **Complete** | Said of a component: it is built to its latest signed design, in every place where it is built, and no rework is open |
| **Shared path** | A file or folder of the repository that belongs to no component, such as the README |

## Checks and reviews

| Word | Meaning |
|---|---|
| **Quality gate** | A command that must succeed before you sign, such as your tests |
| **Fresh reviewer** | A second agent that sees only the files, not your conversation. So it finds what is missing in them |
| **Challenger** | A fresh reviewer that asks of every goal: do we need this at all? |
| **Preset** | How many reviewers read a design: `quick` 2, `standard` 5, `deep` 7 |
| **Deviation** | A place where the code differs from the plan. It is written down, and settled before you sign |
| **Verifier** | A fresh reviewer that compares the finished code with the design |
| **Finding** | A problem that a reviewer reports: *Blocker* (must be settled before going on), *Major* (it is fixed, or you decide with a reason to leave it) or *Nit* (small, blocks nothing) |
| **Round** | One reading of the design by reviewers. After an edit there is another one, and after three you decide how to go on |
| **Trace** | The table that says which test proves which scenario |
| **Ledger** | The diary of a change: decisions and answers, one line each. Nothing is ever deleted from it |

## Planning

| Word | Meaning |
|---|---|
| **Roadmap** | The list of planned features and their order |
| **Milestone** | A group of features in the roadmap that reach one goal together |
| **Backlog** | The list of stories of a change |
| **Story** | One useful step, small enough for a person to review |
| **Points** | The size of a story: XS is 1, S 2, M 3 and L 5 |
| **Appetite** | The most sprints you want to spend on a change |
| **Change request** | A new wish while work is going on. It is written down, and you decide when the time comes |
| **Rewind** | Take code back to an earlier state. A backup is kept |

## People and proof

| Word | Meaning |
|---|---|
| **Approver** | A person whose signature counts |
| **Signing key** | Your personal seal: a file with a passphrase, or a hardware key such as a YubiKey |
| **Statement** | The file that holds one signed decision |
| **Audit** | The check that every decision was signed, and that the code is still what was signed |
| **CI** | The service that checks each pull request, such as GitHub Actions, GitLab CI/CD, Azure Pipelines or Bitbucket Pipelines |

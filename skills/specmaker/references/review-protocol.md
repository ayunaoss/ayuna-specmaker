# Review Protocol (fresh-context review)

You, the drafting agent, are the **author**. You remember the whole
conversation, which is exactly why you cannot see the gaps in what you wrote. A
**fresh-context reviewer** starts with an empty context. It knows only the
files you hand it. If the documents do not explain something, the reviewer
notices, because it has nowhere else to look.

Three phases use fresh-context reviewers:

- ideate: the challenger, on every full-track change and every roadmap; more lenses
  are optional.
- accredit: mandatory design review.
- sprint: mandatory design-to-code verification.

## 1. Dispatch

Spawn each reviewer with your harness's subagent tool, in a **new** child
session. Never reuse a reviewer session.

| Harness | Tool | Agent |
|---|---|---|
| OpenCode | the subagent tool (`task` in V1, `subagent` in V2) | `general`, or the agent named by `Reviewer agent` in `project.md` |
| Claude Code | `Agent` | `general-purpose` |
| Codex | `spawn_agent` | default |
| Antigravity | `invoke_subagent` | default |

Run independent reviewers in parallel when the harness allows it. Each one
writes its own report file, so a run that is cut off can resume. Before you
dispatch, check which reports already exist for the round and skip those
reviewers, but only **complete** reports count (see "Failed reviewers").

**Reviewers are read-only, and you check it.** Record `git status --porcelain`
before dispatching and compare it afterwards. If a reviewer changed anything
outside `reviews/`, restore those files from git, discard that report, and
re-dispatch.

**Failed reviewers.** A report without its `Verdict:` line and `## Findings`
heading means the reviewer did not finish. Retry once. If it fails again,
use the cold-read fallback below. The script goes on only with a complete report
from every reviewer it named.

In OpenCode 2.x the `subagent` tool returns immediately and the reviewer works
in the background. Wait for each `<background-result kind="subagent">`
message, then check that its report file exists, before you triage. Do not
read a report while it is still being written.

### Prompt shape (pass it verbatim, filled in)

```text
You are a fresh-context reviewer. You have no memory of any conversation. Use only the files listed here.
1. Read your persona: <ABS>/references/personas/<lens>.md
2. Read the shared reviewer rules: <ABS-specmaker>/references/review-protocol.md, section "Reviewer rules" only.
   Naming guide, for the critic, readiness and verifier lenses: <ABS-specmaker>/references/naming.md
3. Review these files: <ABS paths: docs/design/decisions/<id>.md, contracts/..., probes/*.md, the master pages
   that section 8 changes, plus pages and records that these documents link to>
4. Settled review outcomes (do not re-raise them unless you have new evidence): <ABS>/ledger.md
5. Project charter: <ABS>/specmaker/project.md
6. What changed (REVIEW only): <ABS>/reviews/design-r<N>-changes.md. Mark every item in it.
Mode: <REVIEW | BRAINSTORM | VERIFY>. Track: <lite | full>. Round: <N>. Version: <the fingerprint that --prepare-review printed>
Write your report to <ABS>/reviews/<file>.md using the report format in the shared rules. Reply with only that path.
```

Pass **only** paths. Never paste chat history, your reasoning, earlier findings
(except through the ledger), or your opinion of the design. In `Mode:
BRAINSTORM`, do not pass the ledger: the lenses exist to challenge the
decisions recorded there. The comprehension lens gets neither the ledger nor
the charter, the linked files, the list of changes or the version.

### Isolation probe

Before the first dispatch in a session, run `specmaker doctor --isolation
start` and send the probe prompt it prints, verbatim, to one fresh subagent.
Then run `doctor --isolation check`. `none` (the probe saw the canary, so it
sees this conversation): it is not a fresh-context reviewer; use the fallback below.
`partial` (it sees `AGENTS.md` or similar) or `full`: continue, and write the
result in each report header.

### Model diversity

If `project.md` names a reviewer model and the harness lets you choose a model
per subagent, use it. A second model catches different issues. Record the model
in each report header.

### Fallback: cold-read mode

If the harness has no subagent tool, or the probe fails, do not review in your
own context. That would not be a fresh-context review. Instead:

1. Write the exact prompt to `reviews/pending/<file>.prompt.md`.
2. Tell the user to open a **new** session in the same project and send:
   `Run the reviewer prompt in specmaker/changes/<id>/reviews/pending/<file>.prompt.md`.
3. Continue once the report exists.

## 2. Budget

Before dispatching, tell the user how many reviewers will run and which ones,
for example: "Round 1: 5 reviewers (standard preset)". The cost of a review
grows with the number of reviewers. `project.md` sets the default preset;
the user may change it for this change.

## 3. Reviewer rules

*(This is the section a reviewer reads.)*

- Read-only: never edit project files. Write only your report file.
- **Report defects only** (`REVIEW` and `VERIFY`). A defect is something
  wrong, missing, contradictory or not agreed, measured against the goals,
  the approved artifacts, your persona's standard, or a failing test or gate.
  It names what breaks or who is misled. Leave out improvement ideas, extra
  features, alternative designs, "consider also" and personal preference,
  also as Nits or questions. No defects is a good result: say so and stop.
- The suggested fix is the smallest change that removes the defect. It adds no
  scope.
- Judge only what the listed files say. If something needed is missing, that is
  a finding. Do not fill gaps from general knowledge and then approve.
- Every finding must state its **evidence**, one of:
  - `doc:<file>#<section or line>`: the document says something wrong,
    contradictory or unclear here.
  - `code:<path>:<line>`: the codebase contradicts the document.
  - `absent:<what is missing>`: something the persona's standard requires is
    not there.
  - `question`: you cannot tell without asking the owner. Questions never
    block; the owner answers them.
- **Mark what changed** (`REVIEW`, when your prompt has a list of changes). Read the whole
  design, then compare the old and the new text of every item on the list:
  **weaker** when the new text demands, protects or promises less than the old one (a looser
  limit, a dropped case, a removed check, "should" for "SHALL"), also when the reason
  sounds good; **stronger** when it demands more; **same** when only the words differ.
  An item that is gone is weaker, unless another item has taken over all of it. In
  doubt, mark it weaker: a person can accept it.
- Severity:
  - **Blocker**: building as written would produce the wrong system, fail a
    requirement, or force the implementer to make a design decision.
  - **Major**: a real gap or risk that should be fixed before building.
  - **Nit**: wording or polish. Report at most 5 Nits.
  A Blocker or Major finding whose evidence is `question` is invalid. File it
  as a question instead. Use only these three severity words; never "Minor",
  "Low" or "Critical".
- Do not re-raise a ledger entry that settled an earlier review finding (an
  entry whose reference points at a review report, or of kind DECLINED or KEPT)
  unless you cite evidence it did not consider. Other ledger decisions are
  context, not protection: challenge them when the evidence calls for it.
- Prefer a few findings that matter over a long list. If you find nothing above
  a Nit, say so plainly.

### Report format

```markdown
# <Lens> review - round <N>
- Target: <files>
- Mode: <REVIEW|BRAINSTORM|VERIFY> | Model: <model if known> | Isolation: <full|partial ...>
- Version: <the fingerprint from your prompt; leave the line out if there is none>
- Verdict: <PASS | PASS-WITH-NOTES | FAIL>   (FAIL if there is any Blocker)

## Changes          (REVIEW with a list of changes: one row for each item, named exactly as in the list)
| Item | Mark | Reason |
|---|---|---|
| AUTH-02.1 | weaker | the limit went from 5 to 10 attempts |

## Findings
### G1 [Blocker|Major|Nit] <short title>
- Evidence: <doc:...|code:...|absent:...>
- Problem: <what is wrong and why it matters, in plain words>
- Suggested fix: <concrete change>

## Questions for the owner
- Q1: <question> (context: <file#section>)
```

## 4. Convergence (for the author)

Reviews tend to keep producing findings forever. These rules make them stop:

1. **Zoom-out first.** Triage zoom-out Blockers before anything else. If one
   changes the design's shape, set the other reports aside and re-dispatch
   once the design is revised.
2. **Merge duplicates** without losing their sources: each merged item keeps
   every `<report>#G<n>` it came from.
3. **Triage** every Blocker and Major finding with the user, one at a time
   where needed. Each gets one outcome:
   - `FIX`: you propose the exact edit; the user approves it.
   - `CONTEST`: the finding is wrong. Cite `doc:` or `code:` evidence the
     reviewer **was given**. A memory of the conversation is not evidence;
     without citable evidence, use `ESCALATE`. Never contest a comprehension
     finding: if a fresh reader misunderstood, the text is unclear.
   - `ESCALATE`: the answer lives outside the files. The user decides, and the
     fact is then written into the design, or the user confirms that nothing
     changes.
   - `DECLINE` (**Majors and Nits only**): valid, but accepted as a trade-off,
     with the reason. A **Blocker is never declined**: it is fixed, contested
     with evidence, escalated, or carried into the plan (`--kind condition`) as a
     story that names the ledger entry, when the work needs no design edit.
     The script refuses to go on while a Blocker in a lens's latest report is
     neither re-reviewed nor settled this way.
   Never change a reviewer's severity; contest it instead. Add text to the
   design only when a human reader needs it, not just to satisfy a reviewer.
   Nits are fixed if cheap, otherwise ignored.
   A finding that names no defect (§3) is dropped, not acted on: tell the
   user how many. A fix removes its defect and changes nothing else.
4. Record each outcome in the ledger with `--ref <report>#G<n>`, using the
   kind named after it: `contested`, `escalated`, `declined` or `condition`;
   what the user keeps against a challenge is `kept`; an answered question is `answer`. FIX needs no entry: the next round
   reviews it. `decision` is for design and process choices, never for a
   finding. This stops the next round from
   re-raising them. The ledger is append-only: to change an outcome, add a new
   entry; the latest one stands.
5. **Every edit is reviewed**, also a small one: run `check <id> design --prepare-review`
   again. It names who reviews the round: consistency, each lens whose Blocker or Major was
   fixed, and zoom-out if the preset has it. An amendment starts over with the whole
   preset.
6. **Weaker items** are restored, or the user accepts each one by name with a reason:
   `--accept weaker:<item> "<reason>"` at the approval. The mark stays on the list until then,
   however often the text is edited.
7. **Stop** when a round has no Blocker or Major with evidence, or when the
   round cap in `project.md` (default 2 re-review rounds) is reached. After the cap, an
   edit is still reviewed, but tell the reviewer to report only the marks and the
   defects that this edit caused. Anything else goes to the user, who has it fixed or
   carries it into the plan. `sign` shows every Major that is still open.

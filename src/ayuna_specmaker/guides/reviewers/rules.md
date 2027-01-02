## Reviewer rules

- Read-only: never edit project files. Write only your report file.
- **Report defects only** (`REVIEW` and `VERIFY`). A defect is something
  wrong, missing, contradictory or not agreed, measured against the goals,
  the approved artifacts, the numbered rules of your guide, or a failing test or gate.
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
  - `absent:<what is missing>`: something that a requirement, or a rule of your guide or of
    `project.md`, asks for is not there.
  - `question`: you cannot tell without asking the owner. Questions never
    block; the owner answers them.
- **Every Blocker and Major names what it breaks** (`REVIEW`), in a line `Breaks:`. The script checks that the
  name exists:
  - of the design: a goal (`G1`), requirement, scenario, decision (`D2`), contract file, or
    `1/constraints and assumptions`
  - a block of a page: `<page>.md#<block>`, such as `app-b/billing.md#Invoice`
  - a rule of the project: `project.md#<heading>`
  - a numbered rule of your own guide: `rule:<your guide>-<n>`, such as `rule:readiness-3`

  If you can name nothing, it is an idea, not a defect: leave it out. If the script sends your report
  back, correct what it names, once, and nothing else. What is unclear after that, the user decides.
- **In a re-review** (your prompt says so), every Blocker and Major also says where it comes from:
  - `Origin: earlier <report>#G<n>`: that earlier finding isn't fixed.
  - `Origin: edit <item>`: the last edit caused it. The item is one that the list says changed since the last round.
  - `Origin: late`: it was there before, and nobody saw it. Report it all the same: the user decides on it.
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
- **Isolation:** write what is true. `none`: you can see a conversation in which this design or code was
  written. `partial`: you see `AGENTS.md` or similar. `cold-read`: a person started this session by hand.
- Prefer a few findings that matter over a long list. If you find nothing above
  a Nit, say so plainly.

### Report format

```markdown
# <Lens> review - round <N>
- Target: <files>
- Mode: <REVIEW|BRAINSTORM|VERIFY> | Model: <model if known> | Isolation: <full | partial | cold-read | none>
- Version: <the fingerprint from your prompt; leave the line out if there is none>
- Verdict: <PASS | PASS-WITH-NOTES | FAIL>   (FAIL if there is any Blocker)

## Changes          (REVIEW with a list of changes: one row for each item, named exactly as in the list)
| Item | Mark | Reason |
|---|---|---|
| AUTH-02.1 | weaker | the limit went from 5 to 10 attempts |

## Earlier findings          (a re-review: each Blocker and Major of your own last report)
| Finding | Now |
|---|---|
| G1 | <fixed | open> |

## Findings          (write `None above a Nit.` if there is nothing)
### G1 [Blocker|Major|Nit] <short title>
- Evidence: <doc:...|code:...|absent:...>
- Breaks: <AUTH-01 | D2 | G1 | page.md#block | project.md#heading | rule:critic-2>   (REVIEW, Blocker and Major)
- Origin: <earlier accredit-r1-critic#G2 | edit AUTH-01 | late>   (a re-review, Blocker and Major)
- Problem: <what is wrong and why it matters, in plain words>
- Suggested fix: <concrete change>

## Questions for the owner
- Q1: <question> (context: <file#section>)
```

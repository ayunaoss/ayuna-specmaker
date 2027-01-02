# Accredit: review and converge

**Goal:** a design that fresh eyes could understand and that an engineer could build without guessing, in which
nothing got weaker unnoticed. A person approves it afterwards, together with the plan.

You are the author here. Never review the design yourself in place of a reviewer, and never soften findings on
the design's behalf.

## 1. Prepare

- Read `ledger.md` and any earlier review rounds.
- **The preset** is `quick` on lite, else the Review Policy of `project.md`. Suggest `deep`
  (`set <id> preset deep`) when the change migrates data, changes a contract, or touches login, secrets, personal
  data or payments. A weaker one is refused.

| Preset | Reviewers | When |
|---|---|---|
| quick | consistency, readiness | lite, low risk, docs-only baselines |
| standard | zoom-out, comprehension, critic, consistency, readiness | most full-track changes |
| deep | standard + security + codebase | security-sensitive work, data migrations, public APIs, large brownfield changes |

A spike has one reviewer, readiness, and it does the challenge too. The script adds `security` for a new
dependency or service and, on full, when the record says that login, secrets, personal data or payments are touched.

- Run `check <id> --prepare-review`. Errors go back to propose. It keeps this version, prints its fingerprint, lists
  every item that changed against the master, the first reviewed version or the last approved one
  (`reviews/design-r<N>-changes.md`), and writes one instruction file for each reviewer this round needs.
- Tell the user the round, the preset and the number of reviewers. In guided mode get a go-ahead, once for the whole
  review of up to three rounds. In autopilot start.

## 2. Review round

Dispatch per `guide reviewing` (run the isolation probe first in a new session). Each reviewer reads the whole design
**and** marks each listed item as same, stronger or weaker. The **comprehension** reviewer gets only the design files
and marks nothing: it tests whether the documents stand on their own.

## 3. Converge

When all reports are there, run `check <id> --prepare-review` again: it counts the findings, lists what isn't settled,
and says whether another round is due. Follow `guide converging`:

1. Triage zoom-out first, then merge the rest without losing their sources. Show the user the count by severity, then
   make the clear fixes, and put everything else in **one list** with your recommended outcome (FIX, CONTEST with evidence
   the reviewer was given, ESCALATE, or DECLINE for Majors only).
2. Apply the FIX edits that they approve, with the `fix` entry. Log every other outcome by its kind (`contested`, `escalated`, `declined`, `condition`)
   and answers as `answer`, with `--ref accredit-r<N>-<lens>#G<n>`.
3. **Weaker:** show the user each item with this mark. Restore it, or note that they accept it, with their reason; the
   script asks for it by name at the approval. A requirement the user keeps against a challenge:
   `ledger <id> --kind kept`, with the reason.
4. Any edit, however small, needs another round: `--prepare-review` again names who reviews it. It refuses a fourth one.
5. A report that **goes back to its reviewer** has a finding that doesn't say what it breaks. Send the same reviewer
   the lines that the script printed. If it is still unclear after that, the user decides it, like any other open finding.

The **comprehension** reviewer's paraphrase is a finding in itself. Ask the user "Is this what you meant?" and record the
answer (`ledger <id> --kind answer --ref accredit-r<N>-comprehension#paraphrase`), and likewise each question
(`--ref <report>#Q<n>`). The script refuses to go on without these answers, and the signer sees them. Treat a wrong paraphrase like a Blocker: FIX the text.

## 4. Close

Nobody approves anything in this phase, except for a change of kind `docs` or `design`. The script writes the accreditation record from
the reviews and the ledger when the design is approved.

1. Give the user a summary: the corrections that `--prepare-review` printed, each with its text before and after, rounds, findings and how each was settled, declined Majors, weaker items, and open unknowns
   with their fallback or tripwire.
2. Run `phase <id> scrum` (in guided mode, ask first), then `next <id>`. It refuses while a report is missing or
   incomplete, an item is unmarked or a Blocker is unsettled. A `condition` must appear in the plan as a story or task
   that names its `L-NNN`.
3. **Kinds `docs` and `design`:** there is no plan, so ask here: `ask <id> design`, then the person signs (`guide deciding`). After that,
   `phase <id> retro`.

If the user finds the design wrong, edit it (a new round reviews the edit), or drop the change if they decide to
(`guide repairs`).

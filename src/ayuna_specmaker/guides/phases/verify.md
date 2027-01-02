# Verify a sprint, and get the signature

## 1. Verify

When every committed story is done:

1. Fill in the sprint file: TL;DR, Demo (commands or steps that show the sprint goal working), known issues, and scenarios that
   can only be checked by hand, with how they were checked. Commit.
2. **`gates <id> N`** runs the gates (those of the touched components, where they have their own), reads the results files for the covered
   scenarios and for what must keep working, writes the trace, checks the sprint file and writes the verifier's instructions.
   - It stops at a failed gate or test. Fix and re-run until they pass. A finding of the gate `security` is fixed, never accepted;
     a new line in the scanner's ignore file needs the user's reason (`--accept security:"<file>: <line>"`).
   - It lists gaps: a scenario without a passing test, for example one that can only be checked by hand. The user accepts it by
     name in step 2 below, or you write the test.
   - A code change after it needs a new run and a new verifier round; `specmaker/` files don't. Changing a contract file the record
     does not declare needs `amend`.
3. **The verifier:** dispatch one fresh-context reviewer with the instruction file that `gates` named (`guide reviewing`). Its report ends
   with `Verdict: PASS | PASS-WITH-NOTES | FAIL`.
   - On FAIL, fix the reported defects and nothing else, in the code (not the design), and run `gates` again: it counts the failed
     attempt and writes instructions for a **new** verifier, who also gets the findings of this report. At STOP, after three, ask the user.
   - Fix Majors the same way; the user accepts one that stays, by name.

## 2. The signature

1. `ask <id> sprint N`. It repeats every check and names what is open. What the user accepts is added by name with their reason:
   `--accept gap:AUTH-01.2 "..."`, `--accept finding:G1 "..."`.
2. Show the user the demo, every deviation, accepted item and open Major, and the `git diff` commands that `ask` printed for M and L
   stories: a person reads that code before signing (`guide sizing`). End your turn with the request to sign (`guide deciding`).
3. When it is signed, commit the decision on its own, before any other work. On lite this signature covers the design too.

**Rejected?** The sprint stays active. If the code is wrong: fix it, run the gates and a new verifier, and ask again. If the design is
wrong: the rejection allows one `amend <id> --reason "..."`.

Never edit a signed sprint's files or evidence. Remind the user of parked requests: they are triaged before the next sprint starts.

## 3. Next

Offer the next sprint. In autopilot, start it. After the last one, run `phase <id> retro` (in guided mode, ask first), then `next <id>`.

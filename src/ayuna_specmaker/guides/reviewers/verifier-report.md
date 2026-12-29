## Output

Use the report format below, with `Mode: VERIFY` and, in place of the
`Version` line, the line you were given: `- Code: <fingerprint>`. Use `code:`
evidence for every finding. Add this table before `## Findings`:

| Scenario | Implemented at | Test | Test is meaningful | Result |
|---|---|---|---|---|

Then this section, also before `## Findings`, without the code fence. One row for each thing the design
fixes for this sprint, and one for each extra. Result is exactly `match`,
`differs`, `missing` or `extra`; every row that is not `match` has a finding.
It matters most when the sprint covers no scenarios: it is then the only
evidence that the right thing was built.

```markdown
## Design conformance
| Design says | Source | Built at | Result |
|---|---|---|---|
| 3 replicas | doc:decisions/add-export.md#8 | code:deploy/app.yaml:12 | match |
```

If you were given earlier departures, add one row for each, also before `## Findings`:

```markdown
## Earlier departures
| Block | State |
|---|---|
| areas/identity/session.md#sessionstore | open |
```

The last line of the report must be exactly one of:

```text
Verdict: PASS
Verdict: PASS-WITH-NOTES
Verdict: FAIL
```

Use FAIL if there is any Blocker. Use PASS-WITH-NOTES if there are only Major or
Nit findings. The sprint can't be signed until each Major is fixed or a person
accepts it by name.

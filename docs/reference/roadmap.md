# The roadmap and spikes

When an idea takes several changes, or one change needs another, `docs/design/roadmap.md`
says what is built and in which order. A milestone is the epic, and each row a feature:
one change.

```text
/specmaker we want to import files from customers: large ones too, with a report
```

The agent sees that this is more than one feature and, with your yes, starts a change of
kind `roadmap`:

```bash
specmaker new plan-import --kind roadmap --title "Import files"
```

You settle what the features share in sections 1 to 5 of its record, impact first ([ideate](phases.md#ideate)),
and agree on the rows:

```markdown
# Roadmap

## Milestone: m1-import
- Goal: files can be imported and checked.

| Feature | What it gives | Priority | Needs | Because | Risk | Sprints |
|---|---|---|---|---|---|---|
| spike-parser-limits | Spike: does the parser stream files over 1 GB? | Must | none | | High | 1 |
| file-import | Import a file | Must | spike-parser-limits | Decides how files are read | Low | 2 |
| import-report | Show what was imported | Should | file-import | Reports on its results | Low | 1 |
```

A fresh reviewer, the challenger, argues against each row. What stays, you sign: `specmaker ask
plan-import design` shows the features, their order and the total number of sprints. After
`specmaker archive plan-import`, `specmaker new spike-parser-limits --kind spike` starts the first one.

```mermaid
flowchart LR
  S[spike-parser-limits<br/>High risk, first] --> F[file-import] --> R[import-report]
```

**Order.** `specmaker roadmap` works it out from the rows: by milestone, then needs, priority, higher risk
and position. A design can be approved as soon as the designs it needs are signed; a spike must be answered first, and
archived on main. Building starts only when everything it needs is archived on main; `sprint-start` checks that again for each sprint. A need can't be overridden; if it is wrong, the row is corrected.

**`Needs` has to agree with the components.** A feature names other *features* under `Needs`. A component names other *components* under
[`Depends on`](system-map.md). Say `app-b` depends on `lib-a`, and the feature `better-a` is changing `lib-a`. Then a feature that
changes `app-b` has to wait for `better-a`, so its row must say so. If it doesn't, `specmaker check` refuses the design and prints what to add. The
agent corrects the row, and your signature of the design covers it. You may name more than that: a feature can need another
for reasons that no component shows, such as a spike. If the other change has no row in the roadmap, you get only a warning.

**Changes** go by signature. A feature's own signature covers its own row, so a new feature may
bring its row along, and one that grew raises its number of sprints; `sign` shows the old and the
new total. The answer of a spike may change the rows that wait for it. Everything else takes
another `roadmap` change, also taking out the rows of a signed `roadmap` change that you drop.
An edit after the signature is refused until it is put back.

`specmaker roadmap` also shows the progress. A milestone is done when all its features are archived. A feature whose design is signed
in a change of its own shows as `designed` until it is built ([design first](system-map.md#design-first-build-later)). A
warning tells you when work runs ahead of an open milestone; it blocks nothing. `specmaker guide roadmap` prints the rules, and the
[growing system](../use-cases/growing-system.md) uses a roadmap from start to end.

## Spikes: a question that needs real work

How does the library behave with your data? Does the vendor's limit hold? When neither reading
nor an hour's probe can tell, a small change of kind `spike` comes first:

```bash
specmaker new spike-parser-limits --kind spike --title "Does the parser stream files over 1 GB?"
```

Its record names what is tried, a limit in hours and money, the exact version, and what each
possible result would change. You say yes in chat, the experiment stays in the change's own folder,
and you sign the answer once. It changes no product code and no page of
the design, and uses no real secrets or customer data.
[The full walkthrough](../walkthrough-full.md) shows one.

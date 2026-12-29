# Issue trackers

For an issue tracker, use `export <id> --format csv` (Jira, Linear and GitHub
import it) or `--format json`. `backlog.md` stays the source of truth: sync
status back into it, never the other way round.

`export` gives every story both a `size` and its `points`, so either can be
mapped. When the backlog has no epic or feature headings, it adds the roadmap
milestone as the Epic and the change as the Feature.

| Tracker | Points go to | Size goes to |
|---|---|---|
| Azure DevOps | Story Points (Agile process), Effort (Scrum) or Size (CMMI) | a tag or custom field |
| GitHub Projects | a number field, such as Estimate | a single-select field, such as Size |
| Jira | Story Points | a label or custom field |

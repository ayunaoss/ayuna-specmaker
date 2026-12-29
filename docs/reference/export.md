# Export to a tracker

```bash
specmaker export idle-session-timeout --format csv > backlog.csv
```

The first rows (epic and feature come first, then each story followed by its tasks):

```text
id,type,title,parent,points,priority,sprint,covers,depends,status,change,size
E1,Epic,Sessions end when they should,,,,,,,,idle-session-timeout,
F1,Feature,Idle expiry,E1,,,,,,,idle-session-timeout,
F2,Feature,Absolute lifetime,E1,,,,,,,idle-session-timeout,
S3,Enabler,Enabler: injectable UTC clock for the session store,F1,1,Must,1,,,Done,idle-session-timeout,XS
T3.1,Task,Add `Clock` type and `utc_now()` - files: src/notes/clock.py - needs: none,S3,,,1,,,Done,idle-session-timeout,
...
```

```mermaid
flowchart LR
  M[Milestone] --> E[Epic]
  C[Change] --> F[Feature]
  ST[Story: size and points] --> I[Story]
  T[Task] --> TA[Task]
```

Import the CSV with the tracker's own importer, mapping `parent` to the
epic/parent link. When the backlog has no epic or feature headings, the export
adds the roadmap milestone as the Epic and
the change as the Feature.

| Tracker | `points` go to | `size` goes to |
|---|---|---|
| Azure DevOps | Story Points (Agile), Effort (Scrum) or Size (CMMI) | a tag or custom field |
| GitHub Projects | a number field, such as Estimate | a single-select field, such as Size |
| Jira | Story Points | a label or custom field |

Use `--format json` for scripts. `backlog.md` stays the
source of truth.

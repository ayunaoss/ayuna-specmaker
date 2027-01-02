# Choosing: what belongs in section 6

A decision block records one significant choice, the reason and who made it.
It outlives the change: the record stays in `docs/design/decisions/`. Reviewers
treat decisions of finished changes as settled. They check that the design
complies with them rather than reopening them, which keeps reviews from going
in circles.

## Which choices

| Choice | Where |
|---|---|
| New (`project.md` and the master say nothing about it) or a change of an earlier decision | A block `### D<n>` in section 6 |
| The same, and costly to reverse: more than a few days to undo, or it affects other teams, data, security or money | The same block with `Costly to reverse: yes`, options compared, and a Key decisions block in section 8 |
| Already settled by `project.md` or an earlier decision | Nowhere: comply with it |
| Small and cheap to reverse | A line under the decision it belongs to, or only the value in section 8 |

A decision that replaces an earlier one says `- Supersedes: <change-id>/D<n>`.

## How to choose

- Record only what is **new or changed** relative to `project.md`, the master
  and earlier decisions. What they settle needs none.
- **One approach, chosen once.** Take the first that meets every requirement and
  constraint: what the project uses; the standard library or platform; the
  official SDK or a widely used, maintained tool; own code. Where several tools would
  do, rank them as below. Name the exact version, and stop looking. Own code needs the reason why each earlier step failed.
- **Recommend the safest software.** Look up each candidate today (osv.dev, the
  project's advisories, its releases), never from memory. Rank by: no open known
  weakness (CVE) in the version, then the better record over the years (how many, how
  serious, how fast fixed), then active maintenance. A permissive licence (MIT, BSD,
  Apache-2.0) comes first; any other needs "because ..." under Licence.
- Each new dependency or service gets its security check in section 6 (the table in the
  template), with evidence and date. `Maintenance` has the date of the last release;
  `Compared with` the alternatives and why they rank lower, or why there is none.
  What you can't confirm is an unknown.
- A costly decision compares at least two real options. Recommend one, explain
  the reason, and ask the user to choose. Never write it down as decided before
  they agree.
- Settle decisions before the sections that depend on them, so the design is
  reasoned, not rationalised.
- The user answers the lines about new dependencies or services, and about login,
  secrets, personal data or payments. They decide on the `security` reviewer and,
  with a costly decision, a contract change, a removed requirement or a spike,
  whether lite is enough. If not: `set <id> track full`.

## Topics to consider

Go through this list in the section plan. For each topic: does this change make
a new or changed decision here?

| Topic | Typical questions | Typical options |
|---|---|---|
| Language and runtime | New service in a different language? Runtime version? | Team's existing language vs a better-suited one |
| Application framework | Web, CLI, UI or worker framework? | Framework A vs B vs none |
| Persistence | Store, schema ownership, consistency, retention | Relational vs document vs key-value; shared vs dedicated database |
| Messaging and integration | Synchronous or asynchronous? Delivery guarantees? | REST vs gRPC vs queue vs event stream |
| API style and versioning | Public contract, compatibility promise | REST/OpenAPI, GraphQL, gRPC; URL vs header versioning |
| Identity and access | AuthN provider, AuthZ model, service-to-service trust | OIDC provider, RBAC vs ABAC, mTLS vs tokens |
| Hosting and topology | Where it runs; how it scales; regions | Serverless vs containers vs VMs; single vs multi-region |
| Infrastructure as code | How environments are created | Terraform, Pulumi, CDK, Helm, none |
| CI/CD and release | Pipeline, environments, promotion, rollback | Trunk-based with flags vs release branches; blue-green vs canary |
| Configuration and secrets | Where config and secrets live | Env vars, vault, cloud secret manager |
| Observability | Logs, metrics, traces, alerting | OpenTelemetry plus backend X; SLOs |
| Testing approach | Test levels, tooling, test data | Contract tests, end-to-end framework, fixtures vs factories |
| Packaging and distribution | How users get it | Container image, package registry, installer, app store |
| Build vs buy | Use an existing product or library? | Library or service X vs in-house |

## Writing it

- A costly decision has at least two real options. "Do nothing" counts when it
  is viable.
- Name what matters for the choice first, then judge each option against it. A
  reason found after choosing is a rationalisation; reviewers will flag it.
- Put costs in numbers where possible: money, effort in days, latency.
- Consequences include the negative ones, and what would make you revisit the
  decision.
- The user decides. Write a decision down as made only after they agree, name
  who decided, and record it in the ledger.

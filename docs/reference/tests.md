# Tests as evidence

```mermaid
flowchart TD
  S["Scenario SESS-02.3"] --> T["Test ..._SESS_02_3"] --> G[A quality gate runs it] --> X["Results file (JUnit XML)"] --> P{Passed?}
  P -- yes --> OK[Proven]
  P -- "missing or skipped" --> A{{Fix it, or you accept<br/>the gap by name}}
  P -- failed --> N[Must be fixed]
```

A scenario counts as proven when a test **with its ID in the name** passed in the results
file of a quality gate ([project](project.md)). Write `SESS-02.3`, or `SESS_02_3` where the language allows no
other characters. An ID in a comment or docstring proves nothing, and a skipped test
doesn't either.

```python
def test_idle_session_expires__SESS_02_3(self):
```

```ts
// vitest / jest
it("SESS-02.3 idle session expires", () => { /* ... */ });
```

```java
@Test
void idleSessionExpires_SESS_02_3() { }     // the method's name counts, a @DisplayName may not reach the report
```

```go
func TestIdleSessionExpires_SESS_02_3(t *testing.T) { }
```

```gherkin
Scenario: SESS-02.3 Idle session expires
  # the ID goes into the name: a tag doesn't reach the results file
```

**A failed test stops the sprint,** whichever test it is. The gate fails even if its command says that all is well, and nobody can accept that.

**The verifier looks at the tests too.** Its report has a row for each scenario: the line of the code that does it, the test, and whether that
test is meaningful, so that it would fail if the code were wrong. A row that is missing, or points to code that isn't there, is refused.

A scenario that only a person can check is accepted by name when the sprint is asked for
approval: `--accept gap:SESS-02.3 "<how it was checked, and by whom>"`.

Before the tests run, `trace` looks for the IDs in test files: files whose path
contains `test/`, `tests/`, `__tests__/`, `spec/`, `specs/`, `e2e/`, `it/` or `integration/`, whose name
starts with `test_`, or ends in `test`, `tests`, `spec` or `steps` after a `.`, `_` or `-`, or in `Test` or `Tests`, and `.feature` files:

```bash
specmaker trace idle-session-timeout              # this change's scenarios
specmaker trace --capability notes-api/identity/session     # all scenarios of the master; without --capability, of all pages
```

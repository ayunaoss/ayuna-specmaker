# Idle session timeout

| Status | Built |
|---|---|
| Kind | code |
| Feature | idle-session-timeout |
| Approved by | Alex Chen, 2026-11-06 |

## 1. Why

> **TL;DR** Session tokens never expire today, so a token copied from a shared
> laptop works forever. We will end sessions after 30 idle minutes and after
> 12 hours in total. The trade-off: some users will sign in more often.
> Decide: are 30 minutes and 12 hours acceptable to the support team?

### Problem

A session token stays valid until the user explicitly signs out, and most users
never sign out. The October security review found tokens in a shared-laptop
browser profile that were five weeks old and still worked. Anyone who copies a
token, or sits down at an unlocked shared machine, gets indefinite access to a
team's notes.

### Users

- Team members using Acme Notes daily. They are affected by being signed out.
- The security team. They raised the finding and must accept the fix.
- Support. They will get "why was I signed out?" tickets.

### Goals

- G1: A token stops working after 30 minutes without use.
- G2: No token works for more than 12 hours after sign-in, even if used.
- G3: Clients can tell an expired session apart from an invalid one, so they
  can show "please sign in again" instead of a generic error.

### Non-goals

- NG1: Persistent "remember me" sessions. These are a separate change, if ever.
- NG2: Revoking all of a user's sessions at once (for example on a password
  change). It needs a user-to-token index; deferred.
- NG3: Multi-factor authentication.

### Success measures

| Measure | Baseline | Target | How measured |
|---|---|---|---|
| Oldest token accepted (hours) | unbounded | 12 or less | Weekly security probe replays a 13-hour-old token |
| Sign-in support tickets per week | 2 | 5 or fewer | Support tag `signed-out` |

### Constraints and assumptions

- No new runtime dependencies (project charter).
- Sessions stay in memory; a restart signing everyone out is acceptable.
- Assumption: 30 minutes matches the company's laptop screen-lock policy. Confirmed with security (L-001).

## 2. Impact

- Changes: SESS-02 (a token now also ends when idle), the session record, the
  interface of `SessionStore`, `src/notes/session.py` and
  `tests/test_session.py`.
- The HTTP layer passes any reason code on as it is, so it doesn't change.
  Clients that show a generic error for unknown codes keep working.
- Everyone is signed out once at the release, as with any restart. Support gets a
  notice.

| Component | Implementation | Because | Outcome | What, or why not |
|---|---|---|---|---|
| notes-api | . | 'Time' applies to it; 'Sessions live on the server' applies to it; section 8 changes its design | rework | `src/notes/` in this change, sprints 1 and 2 |

### Must keep working

- SESS-01.1: sign-in returns a token
- SESS-02.2: signing out ends the session

## 3. Challenge

| Requirement | Goal | Without it | Simpler or existing option checked | Outcome |
|---|---|---|---|---|
| G1, an idle limit | G1 | The five-week-old tokens of the October review still work | A shorter lifetime alone: it signs active users out | Kept |
| G2, a total limit | G2 | A script that replays the token keeps it alive for ever | Only the idle limit | Kept: Dana from security asked for both (L-001) |
| G3, reasons that differ | G3 | "Invalid" and "please sign in again" look the same | The generic error of today: support already gets tickets about it | Kept |
| SESS-02, idle limit | G1, G3 | A copied token works for as long as someone uses it | The proxy's idle timeout: it ends connections, not sessions | Kept |
| SESS-03, 12 hours in total | G2, G3 | A script that replays the token every 29 minutes keeps it alive | Only the idle limit | Kept: Dana from security asked for both (L-001) |

Contradictions: none. SESS-02 says "until the user signs out" today, and this
change replaces it on purpose.

## 4. Unknowns and risks

### Unknowns

| ID | Unknown | Affects | Class | Answer, assumption or tripwire |
|---|---|---|---|---|
| U1 | Is 30 minutes acceptable to security? | G1, SESS-02 | resolve | Yes, it matches the laptop lock (L-001) |

### Risks

| Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|
| Users lose unsaved note text when signed out | Medium | Medium | The client keeps drafts locally (client team, outside this change) | Alex |
| Clock jumps make sessions expire early | Low | Low | One injected UTC clock; tests use a fake clock | Alex |
| A naive datetime slips in and comparisons fail | Low | Medium | `utc_now()` returns aware datetimes, and so does the fake clock | Alex |

## 5. Approach

### Solution

The session store already looks up every token on every request. It will also
remember when each session was created and when it was last used. On each
lookup it rejects the token if either limit has passed, giving a distinct
reason, and otherwise refreshes the last-used time.

```mermaid
flowchart LR
  user([Team member]) -->|request + token| api[Notes API]
  api -->|validate token| store[Session store]
  store -->|user id, or expired/invalid reason| api
```

### Alternatives

- **Fixed lifetime only (12 hours):** a token left on a shared laptop stays
  usable for up to 12 hours, which does not address the finding.
- **Signed, self-expiring tokens (JWT-style):** see D1.
- **The reverse proxy's idle timeout:** the proxy times out connections, not
  application sessions, and clients reconnect transparently.
- **Do nothing:** security doesn't accept it.

### Settled for propose

- Idle timeout 30 minutes plus absolute lifetime 12 hours (L-001).
- Server-side session records, not self-expiring tokens (L-002).
- Distinct reason codes for expired and invalid tokens (G3).

## 6. Decisions

### D1: Keep server-side session records, with timestamps

- Why: it needs no new dependency, sign-out takes effect at once, and it is easy
  to test. Expiry only needs to know when a session was created and last used.
- Decided by: Alex Chen
- Consequences: validation stays a lookup plus two comparisons. State is lost on
  restart, which is accepted. Several processes would need a shared store, and
  that would be a new decision. Expiry reasons reveal only that a token once
  existed, which is acceptable because tokens are unguessable. The two
  comparisons per request cost next to nothing, and the HTTP layer already logs
  the reasons of 401 responses.
- Supersedes: none
- Costly to reverse: yes

#### Option 1: Timestamps in the existing server-side record

No new dependency, sign-out already works, trivial to test with a fake clock.
About half a day.

#### Option 2: Signed, self-expiring tokens (JWT-style)

Survives restarts. But it needs a signing library or home-grown crypto, and
immediate sign-out needs a deny-list, which brings the state back. Two to three
days, plus key management.

### D2: Pass the clock into SessionStore

- Why: tests must cover the 30-minute and 12-hour limits without sleeping, and
  there must be one source of time, in UTC. Patching `datetime.now` in tests was
  rejected: it is brittle and breaks the charter rule against calling it in logic.
- Decided by: Alex Chen
- Consequences: one more constructor argument, with a default. Later features
  that depend on time reuse `Clock`.
- Supersedes: none
- Costly to reverse: no

### D3: Delete an expired session when it is found

- Why: at about 200 sessions no background sweeper is needed, and threads
  complicate tests.
- Decided by: Alex Chen
- Consequences: a session that nobody uses again stays in memory until a restart.
- Supersedes: none
- Costly to reverse: no

Smaller choices: `last_seen` is stored and not `expires_at`, because two
timestamps express both rules directly and keep the reason codes obvious. The
limits are constants and not configuration keys, as decided (L-001).

New dependencies or services: none

Touches login, secrets, personal data or payments: yes. Sessions guard access to
notes; the security team confirmed both limits (L-001).

## 7. Build

### Test strategy

Unit tests in `tests/test_session.py`, using a `FakeClock` that the test
advances. There is one test per scenario, named `test_<what>__SESS_NN_n`. The boundary cases (exactly 30 minutes) are
asserted inside the scenario tests. No integration tests are needed: the HTTP
mapping of reasons is unchanged and already tested.

### Migration and rollout

Deploying restarts the process, which signs everyone out once; that is normal
for any release. Rollback means redeploying the previous version.

### Phases

| Phase | Delivers | Scenarios | Exit check |
|---|---|---|---|
| P1 | Injectable clock; idle expiry and refresh | SESS-02.1, SESS-02.2, SESS-02.3 | quality gates green |
| P2 | Absolute lifetime | SESS-03.1 | quality gates green |

### File boundary

| Path | C/M/D | Phase | Note |
|---|---|---|---|
| `src/notes/clock.py` | C | P1 | `Clock` type and `utc_now()` |
| `src/notes/session.py` | M | P1, P2 | timestamps, limits, reasons |
| `tests/test_session.py` | M | P1, P2 | `FakeClock`, scenario tests |

## 8. Changes to the design

- Structure: N/A: no part is added or moved
- Technology and deployment: N/A: standard library only, normal release

## Page: index.md

## Cross-cutting

### Time
Change: added

Logic never calls `datetime.now()`. It gets a `Clock`, a function that returns the
current time as an aware UTC datetime (`src/notes/clock.py`). Tests pass a fake
one.

## Key decisions

### Sessions live on the server
Change: added

A session is a record in memory, not a self-expiring token, because sign-out must
take effect at once and the package has no dependencies (idle-session-timeout/D1).

## Page: notes-api/identity/session.md

## Requirements

### Requirement: [SESS-02] Session validity
Change: modified

The system SHALL accept a session token only until the user signs out or the session has been idle for 30 minutes, and every accepted request SHALL restart the idle period.

#### Scenario: [SESS-02.1] Active session continues
- **GIVEN** a user whose last request was 29 minutes ago
- **WHEN** they make a request with their token
- **THEN** the request is accepted as that user
- **AND** the idle period starts again from this request

#### Scenario: [SESS-02.2] Sign-out invalidates the token
- **GIVEN** a user who signed out
- **WHEN** a request arrives with their old token
- **THEN** it is rejected with 401 and reason `session_invalid`

#### Scenario: [SESS-02.3] Idle session expires
- **GIVEN** a user whose last request was 30 minutes ago or more
- **WHEN** a request arrives with their token
- **THEN** it is rejected with 401 and reason `session_expired`
- **AND** the token is rejected with `session_invalid` from then on

### Requirement: [SESS-03] Absolute session lifetime
Change: added

The system SHALL end every session 12 hours after sign-in, even if it was used continuously.

#### Scenario: [SESS-03.1] Long-running active session ends
- **GIVEN** a user who signed in 12 hours ago and has made a request every few minutes since
- **WHEN** they make another request
- **THEN** it is rejected with 401 and reason `session_lifetime_exceeded`

## Data

### Session
Change: modified

One record per token, in memory. A restart signs everyone out.

| Field | Type | Meaning |
|---|---|---|
| `user_id` | str | Owner of the session |
| `created_at` | datetime (UTC, aware) | Time of sign-in; never changes |
| `last_seen` | datetime (UTC, aware) | Time of the last successful `validate()` |

## Interfaces

### SessionStore
Change: modified

- `SessionStore(clock: Clock = utc_now)`, with `Clock = Callable[[], datetime]`
  from `src/notes/clock.py`.
- `create(user_id) -> str` returns a new token from `secrets.token_urlsafe(32)`.
- `validate(token) -> str` returns the user ID, or raises `SessionExpired(reason)`.
- `sign_out(token)` ends the session. An unknown token is ignored.

The HTTP layer answers 401 with `reason` in the body, unchanged:

| `reason` | Meaning |
|---|---|
| `session_invalid` | The token is unknown or signed out |
| `session_expired` | The idle limit was reached |
| `session_lifetime_exceeded` | The limit since sign-in was reached |

## Flows and errors

### Validating a token
Change: added

`validate(token)`, in this order:

1. Unknown token: `session_invalid`.
2. `ABSOLUTE_LIFETIME` (12 hours) or more since `created_at`: delete the session,
   `session_lifetime_exceeded`. It comes first, so a 12-hour-old idle session
   reports this limit.
3. `IDLE_TIMEOUT` (30 minutes) or more since `last_seen`: delete the session,
   `session_expired`.
4. Otherwise set `last_seen` to now and return the user ID.

Both limits are inclusive: exactly 30 minutes idle has expired. They are module
constants. No background job removes expired sessions.

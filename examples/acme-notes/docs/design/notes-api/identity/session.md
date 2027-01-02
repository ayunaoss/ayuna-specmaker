# identity/session

## Overview

### Purpose

Lets a signed-in team member keep working without re-entering credentials on every request, and ends that access when it should end.

Last changed by [baseline-session](../../decisions/baseline-session.md)

## Requirements

### Requirement: [SESS-01] Session creation

The system SHALL issue a new, unguessable session token when a user signs in successfully.

<!-- code:src/notes/session.py:21 -->

#### Scenario: [SESS-01.1] Sign-in returns a token
- **WHEN** a user signs in with valid credentials
- **THEN** the response carries a new session token
- **AND** requests with that token are accepted as that user

Last changed by [baseline-session](../../decisions/baseline-session.md)

### Requirement: [SESS-02] Session validity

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

Last changed by [idle-session-timeout](../../decisions/idle-session-timeout.md)

### Requirement: [SESS-03] Absolute session lifetime

The system SHALL end every session 12 hours after sign-in, even if it was used continuously.

#### Scenario: [SESS-03.1] Long-running active session ends
- **GIVEN** a user who signed in 12 hours ago and has made a request every few minutes since
- **WHEN** they make another request
- **THEN** it is rejected with 401 and reason `session_lifetime_exceeded`

Last changed by [idle-session-timeout](../../decisions/idle-session-timeout.md)

## Data

### Session

One record per token, in memory. A restart signs everyone out.

| Field | Type | Meaning |
|---|---|---|
| `user_id` | str | Owner of the session |
| `created_at` | datetime (UTC, aware) | Time of sign-in; never changes |
| `last_seen` | datetime (UTC, aware) | Time of the last successful `validate()` |

Last changed by [idle-session-timeout](../../decisions/idle-session-timeout.md)

## Interfaces

### SessionStore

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

Last changed by [idle-session-timeout](../../decisions/idle-session-timeout.md)

## Flows and errors

### Validating a token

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

Last changed by [idle-session-timeout](../../decisions/idle-session-timeout.md)

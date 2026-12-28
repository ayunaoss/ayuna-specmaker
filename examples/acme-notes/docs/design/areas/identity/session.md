# identity/session

## Overview

### Purpose

Lets a signed-in team member keep working without re-entering credentials on every request, and ends that access when it should end.

Last changed by [baseline-session](../../decisions/baseline-session.md)

## Requirements

### Requirement: [SESS-01] Session creation

The system SHALL issue a new, unguessable session token when a user signs in successfully.

#### Scenario: [SESS-01.1] Sign-in returns a token
- **WHEN** a user signs in with valid credentials
- **THEN** the response carries a new session token
- **AND** requests with that token are accepted as that user

Last changed by [baseline-session](../../decisions/baseline-session.md)

### Requirement: [SESS-02] Session validity

The system SHALL accept a session token until the user signs out.

#### Scenario: [SESS-02.1] Token works until sign-out
- **GIVEN** a user who signed in
- **WHEN** they make a request with their token
- **THEN** the request is accepted as that user

#### Scenario: [SESS-02.2] Sign-out invalidates the token
- **GIVEN** a user who signed out
- **WHEN** a request arrives with their old token
- **THEN** it is rejected with 401 and reason `session_invalid`

Last changed by [baseline-session](../../decisions/baseline-session.md)

## Data

### Session

One record per token, in memory. A restart signs everyone out.

| Field | Type | Meaning |
|---|---|---|
| `user_id` | str | Owner of the session |

Last changed by [baseline-session](../../decisions/baseline-session.md)

## Interfaces

### SessionStore

- `create(user_id) -> str` returns a new token from `secrets.token_urlsafe(32)`.
- `validate(token) -> str` returns the user ID, or raises `SessionExpired(reason)`.
- `sign_out(token)` ends the session. An unknown token is ignored.

The HTTP layer answers 401 with `reason` in the body, unchanged:

| `reason` | Meaning |
|---|---|
| `session_invalid` | The token is unknown or signed out |

Last changed by [baseline-session](../../decisions/baseline-session.md)

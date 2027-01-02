# Describe sessions as they are

| Status | Settled |
|---|---|
| Kind | docs |
| Feature | baseline-session |
| Approved by | Alex Chen, 2026-10-02 |

## 1. Why

> **TL;DR** Write down how sessions behave today, before anyone changes them.

### Problem

Nothing says how sessions behave, so nobody can tell whether a change breaks
them.

### Goals

- G1: the behaviour of sessions is described and agreed.

### Non-goals

- Changing anything. What looks wrong becomes its own change.

## 2. Impact

None: only the description is new. The code stays as it is.

## 3. Challenge

Contradictions: none

## 4. Unknowns and risks

None: every statement was read from `src/notes/session.py` and its tests.

## 6. Decisions

None: a description decides nothing.

New dependencies or services: none

Touches login, secrets, personal data or payments: no

## 8. Changes to the design

## Page: index.md

## Overview

### What Acme Notes is
Change: added

Acme Notes stores short notes for signed-in team members. It is a small Python
package that other services embed.

## Structure

### One process
Change: added

A single process behind the company's reverse proxy. The package `src/notes/`
holds the session store. An HTTP layer in front of it turns its errors into
responses.

## Technology and deployment

### Python, standard library only
Change: added

Python 3.11 or later without runtime dependencies, so the package stays easy to
embed and audit. It ships as one container.

## Not covered yet

### Everything else
Change: removed

Reason: replaced by a list of what is missing

Migration: none

### Notes
Change: added

Storing and listing notes isn't described yet. Read `src/notes/`.

## Page: notes-api/index.md

## Component

### Component: notes-api
Change: added

- Kind: application
- Path: .
- Depends on: none

## Page: notes-api/identity/session.md

## Overview

### Purpose
Change: added

Lets a signed-in team member keep working without re-entering credentials on every request, and ends that access when it should end.

## Requirements

### Requirement: [SESS-01] Session creation
Change: added

The system SHALL issue a new, unguessable session token when a user signs in successfully.

<!-- code:src/notes/session.py:21 -->

#### Scenario: [SESS-01.1] Sign-in returns a token
- **WHEN** a user signs in with valid credentials
- **THEN** the response carries a new session token
- **AND** requests with that token are accepted as that user

### Requirement: [SESS-02] Session validity
Change: added

The system SHALL accept a session token until the user signs out.

<!-- code:src/notes/session.py:27 -->

#### Scenario: [SESS-02.1] Token works until sign-out
- **GIVEN** a user who signed in
- **WHEN** they make a request with their token
- **THEN** the request is accepted as that user

#### Scenario: [SESS-02.2] Sign-out invalidates the token
- **GIVEN** a user who signed out
- **WHEN** a request arrives with their old token
- **THEN** it is rejected with 401 and reason `session_invalid`

## Data

### Session
Change: added

One record per token, in memory. A restart signs everyone out.

| Field | Type | Meaning |
|---|---|---|
| `user_id` | str | Owner of the session |

## Interfaces

### SessionStore
Change: added

- `create(user_id) -> str` returns a new token from `secrets.token_urlsafe(32)`.
- `validate(token) -> str` returns the user ID, or raises `SessionExpired(reason)`.
- `sign_out(token)` ends the session. An unknown token is ignored.

The HTTP layer answers 401 with `reason` in the body, unchanged:

| `reason` | Meaning |
|---|---|
| `session_invalid` | The token is unknown or signed out |

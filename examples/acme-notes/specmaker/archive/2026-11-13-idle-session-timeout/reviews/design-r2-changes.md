# Changes to review: idle-session-timeout, round 2

- Version: 1880dcacd81e1ddf

Copy this table into your report under `## Changes`. Mark each item `same`, `stronger` or `weaker`, with a reason. Weaker: it promises, protects or checks less than any text shown for it below.

| Item | Mark | Reason |
|---|---|---|
| SESS-02 | | |
| SESS-02.1 | | |
| notes-api/identity/session.md#session | | |
| notes-api/identity/session.md#sessionstore | | |

## SESS-02 (changed)

**The master now:**

    ### Requirement: [SESS-02] Session validity
    
    The system SHALL accept a session token until the user signs out.
    
    <!-- code:src/notes/session.py:27 -->

**This version:**

    ### Requirement: [SESS-02] Session validity
    
    The system SHALL accept a session token only until the user signs out or the session has been idle for 30 minutes, and every accepted request SHALL restart the idle period.

## SESS-02.1 (changed)

**The master now:**

    Token works until sign-out
    - **GIVEN** a user who signed in
    - **WHEN** they make a request with their token
    - **THEN** the request is accepted as that user

**This version:**

    Active session continues
    - **GIVEN** a user whose last request was 29 minutes ago
    - **WHEN** they make a request with their token
    - **THEN** the request is accepted as that user
    - **AND** the idle period starts again from this request

## notes-api/identity/session.md#session (changed)

**The master now:**

    ### Session
    
    One record per token, in memory. A restart signs everyone out.
    
    | Field | Type | Meaning |
    |---|---|---|
    | `user_id` | str | Owner of the session |

**This version:**

    ### Session
    
    One record per token, in memory. A restart signs everyone out.
    
    | Field | Type | Meaning |
    |---|---|---|
    | `user_id` | str | Owner of the session |
    | `created_at` | datetime (UTC, aware) | Time of sign-in; never changes |
    | `last_seen` | datetime (UTC, aware) | Time of the last successful `validate()` |

## notes-api/identity/session.md#sessionstore (changed)

**The master now:**

    ### SessionStore
    
    - `create(user_id) -> str` returns a new token from `secrets.token_urlsafe(32)`.
    - `validate(token) -> str` returns the user ID, or raises `SessionExpired(reason)`.
    - `sign_out(token)` ends the session. An unknown token is ignored.
    
    The HTTP layer answers 401 with `reason` in the body, unchanged:
    
    | `reason` | Meaning |
    |---|---|
    | `session_invalid` | The token is unknown or signed out |

**This version:**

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

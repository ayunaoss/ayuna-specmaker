# acme-notes

## Overview

### What Acme Notes is

Acme Notes stores short notes for signed-in team members. It is a small Python
package that other services embed.

Last changed by [baseline-session](decisions/baseline-session.md)

## Structure

### One process

A single process behind the company's reverse proxy. The package `src/notes/`
holds the session store. An HTTP layer in front of it turns its errors into
responses.

Last changed by [baseline-session](decisions/baseline-session.md)

## Cross-cutting

### Time

Logic never calls `datetime.now()`. It gets a `Clock`, a function that returns the
current time as an aware UTC datetime (`src/notes/clock.py`). Tests pass a fake
one.

Last changed by [idle-session-timeout](decisions/idle-session-timeout.md)

## Technology and deployment

### Python, standard library only

Python 3.11 or later without runtime dependencies, so the package stays easy to
embed and audit. It ships as one container.

Last changed by [baseline-session](decisions/baseline-session.md)

## Key decisions

### Sessions live on the server

A session is a record in memory, not a self-expiring token, because sign-out must
take effect at once and the package has no dependencies (idle-session-timeout/D1).

Last changed by [idle-session-timeout](decisions/idle-session-timeout.md)

## Not covered yet

### Notes

Storing and listing notes isn't described yet. Read `src/notes/`.

Last changed by [baseline-session](decisions/baseline-session.md)

## Components

| Component | Needs | Signed | Built |
|---|---|---|---|
| [notes-api](notes-api/index.md) | none | r2 | r2 |

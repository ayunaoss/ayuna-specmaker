# acme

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

## Technology and deployment

### Python, standard library only

Python 3.11 or later without runtime dependencies, so the package stays easy to
embed and audit. It ships as one container.

Last changed by [baseline-session](decisions/baseline-session.md)

## Not covered yet

### Notes

Storing and listing notes isn't described yet. Read `src/notes/`.

Last changed by [baseline-session](decisions/baseline-session.md)

## Pages

- [identity/session](areas/identity/session.md)

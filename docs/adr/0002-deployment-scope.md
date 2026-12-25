# 0002. Deployment scope

Accepted, 21 December 2026, updated 22 December 2026

## Context

Teams start on one machine and some of them outgrow it. Adding storage and scale-out later usually
means a rewrite.

## Decision

Storage is S3-compatible from the first release. The 0.x releases run on one server. Version 1
requires several nodes: at least two API nodes and two DuckDB nodes that serve 250 users.

## Consequences

- API nodes keep no state, from the first release on. CI runs two of them.
- All lasting state is in PostgreSQL, the DuckLake catalog or S3-compatible storage.

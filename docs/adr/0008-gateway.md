# 0008. Gateway

Accepted, 24 December 2026

## Context

BI tools and DuckDB clients need access to the lake with their own credentials. DuckDB's Quack
server allows everything to anyone who has its token.

## Decision

We use quack-on-demand behind a thin layer of our own. The API uses only plain SQL over Quack, and
no feature that only this product has.

## Consequences

- One person maintains quack-on-demand. If it stops, we write a thin gateway ourselves.
- We release nothing on 0.19.0, because fixes for two security problems were planned for 0.19.1.
- The gateway arrives in release 0.3.

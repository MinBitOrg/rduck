# 0007. Write path

Accepted, 24 December 2026

## Context

An edit must never be lost, and a stale edit must be refused with the current value. DuckLake
reports conflicts per table and data file, not per row. In our tests it reached at most 29 accepted
versioned writes per second, against a gate of 100.

## Decision

Edits are saved in PostgreSQL in one transaction, together with their history and idempotency key. A
job then sends them to DuckLake in small batches. It records how far it got in the same DuckLake
commit as the data.

## Consequences

- PostgreSQL is part of the default stack, also for the DuckLake catalog.
- Targets are stored twice, and the lake is a few seconds behind.
- Release 0.1 has the PostgreSQL part. The job that fills the lake follows in 0.2.

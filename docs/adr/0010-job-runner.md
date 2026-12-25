# 0010. Job runner

Accepted, 25 December 2026

## Context

Sending edits to the lake, compaction, ingestion and dbt builds need schedules, retries and
protection against running twice. Dagster does this, but adds three services and a second interface
without user accounts.

## Decision

A small Python worker runs the jobs, with its queue in PostgreSQL. Every job also runs as a plain
command.

## Consequences

- Teams that use Dagster or Airflow can call the same commands.
- We need our own job that rescues the work of a killed worker.
- The worker arrives in release 0.2. Until then `rduck job` runs jobs by hand.

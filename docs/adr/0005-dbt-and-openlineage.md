# 0005. dbt and OpenLineage

Accepted, 21 December 2026, updated the same day

## Context

Teams already know dbt or can hire for it. dbt v2 has a new engine, but the DuckDB driver bundled
with its open-source version could not load extensions in December 2026.

## Decision

We are compatible with dbt and add no modelling language. dbt Core 1.12 with dbt-duckdb is the
default engine. `dbt-oss` v2 runs as a second lane in CI. Lineage uses OpenLineage events.

## Consequences

- A generated project contains a standard dbt project that runs without `rduck`.
- The PyPI package `dbt` is proprietary, so we use `dbt-core` and `dbt-oss`.

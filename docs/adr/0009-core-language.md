# 0009. Core language

Accepted, 24 December 2026

## Context

The core could be written in Python or in Rust. dbt Core is Python, and data teams usually know
Python.

## Decision

The command line tool, the API and the jobs are written in Python. Kernels are written in Rattle and
Rust.

## Consequences

- Users can read and change the generated app.
- In our test, the API used about 0.6 CPU cores for 1,000 requests per second. If one path gets too
  slow, it can move to Rust without changing the HTTP API.

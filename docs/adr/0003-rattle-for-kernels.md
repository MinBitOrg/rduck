# 0003. Rattle for kernels

Accepted, 21 December 2026, reconfirmed 22 December 2026

## Context

Rattle can prove properties of a program, which suits code that decides whether incoming data is
valid. It is also a research preview, and its README says not to deploy it.

## Decision

Rattle is the standard for kernels that guarantee a data property. Production ships the Rust build
of the same source until Rattle can be deployed. If Rattle stalls, the kernels move to plain Rust.

## Consequences

- Kernels stay portable to Rust.
- We never describe the production binary as proved.
- The first kernel arrives in release 0.5.

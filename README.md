# RattleDuck

**Data apps that write back, on a lakehouse you own.**

RattleDuck is an open-source framework for small data teams. One command creates a complete
project: a lake on DuckLake and S3-compatible storage, dbt models, a typed API with logins and
roles, and a web app in which people change data together without losing an edit.

**Status: 0.1 is in development and not released yet.** It is a preview for your own machine. It
has no backups or TLS, and saved targets don't reach the lake yet. The [roadmap](docs/design/06-roadmap.md)
says when they come.

## Try it

You need Docker with Compose, git and [uv](https://docs.astral.sh/uv/). The packages are not on
PyPI yet, so this builds them first:

    git clone https://github.com/MinBitOrg/rduck
    rduck/tools/new_project.sh my-shop

When the project is ready, this prints an address and four logins. Sign in as two managers of the
same store and change the same target: the second one sees both values and chooses.

For the `rduck` command itself, run `uv tool install --find-links my-shop/vendor rattleduck`.

![Carla saves a target that Bruno has just changed, and sees both values](docs/conflict.png)

## What 0.1 has

- **Edits are never lost.** Every target has a version. A save that is based on an old version is
  refused with `412` and the current value. History, conflicts and safe retries are stored in the
  same transaction.
- **Logins and roles.** Managers change only their own stores, and the API checks this on every save.
- **Ordinary code.** The project is a FastAPI app, a React app and a standard dbt project that you
  can change.
- **A checker.** `rduck check` replays the history and reports any edit that went missing. We test the
  checker too, by planting bugs that it has to find.

## This repository

| Path | What it is |
| --- | --- |
| `packages/core` | Versioned writes, lake access, jobs, the data generator and the checker |
| `packages/api` | Login, users and the building blocks for an app's API |
| `packages/cli` | The `rduck` command |
| `template` | What `rduck new` copies. It also runs from here |
| `tests` | Tests across packages. `tests/stack` runs against a started project |
| `bench` | Load tests |
| `docs/design` | Vision, competitors, requirements, architecture, quality plan and roadmap |
| `docs/adr` | Decision records |

[CONTRIBUTING.md](CONTRIBUTING.md) explains how to run the checks.

RattleDuck uses the [Apache License 2.0](LICENSE).

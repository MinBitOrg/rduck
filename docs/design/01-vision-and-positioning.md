# RattleDuck: vision and positioning (v0.3)

24 December 2026 · Mauro

*v0.3 follows the approved [03-requirements.md](03-requirements.md): 0.x versioning with multi-node required for v1, read-only MCP decided, and OpenBao added. Earlier versions: [v0.2](01-vision-and-positioning.v0.2.md), which brought in the [competitor review](02-competitor-landscape.md), and [v0.1](01-vision-and-positioning.v0.1.md).*

## Summary

**Data apps that write back, on a lakehouse you own.**

RattleDuck is an open-source, full-stack framework that lets a small data team run its own lakehouse and data apps on DuckDB 2. It is dbt-compatible, emits OpenLineage, stores data in DuckLake on S3-compatible storage and serves it over Quack. The team owns every component, including the control plane. The stack is EU-operable end to end, with no required vendor service.

One command (`rduck new`) produces a complete, working project. It holds ingestion, dbt models, a served lake, an HTTP API with OpenAPI docs, auth, a web console with DuckDB-Wasm, an example app that writes data back, Docker Compose deployment and CI with benchmarks. It plays the role that the full-stack FastAPI template plays for web apps.

Scope grows step by step: a laptop, then one server, then several nodes, then recipes for hosting it. Releases are numbered 0.x.y until the product is ready to be called v1. Rattle is the standard for kernels that prove useful data properties. Production ships the Rust build of the same kernels until Rattle is deployable.

## Decisions (ADRs)

Each will get its own ADR file in the repo, with context, options, decision and consequences.

| ADR | Decision | Main consequence |
| --- | --- | --- |
| 0001 Primary user | Small teams that want a self-hosted lakehouse instead of MotherDuck | Self-hosting, low running cost and owning your data come first |
| 0002 Deployment scope | S3-compatible storage from the first release. Multi-node and hosting recipes are in scope and arrive in stages. **Updated 22 Dec 2026:** 0.x releases run on one server, and v1 requires several nodes | The architecture must allow scale-out from the start, even while 0.x runs on one server |
| 0003 Role of Rattle | The standard for kernels that guarantee data properties. Rust is the exit if it fails. Reconfirmed 22 Dec 2026 | Kernels stay portable to plain Rust. Production ships the Rust build until Rattle is deployable |
| 0004 Data apps | A full-stack template with apps that write data back, modelled on full-stack-fastapi-template | Auth, an API, OpenAPI docs and deployment are part of the product, not extras |
| 0005 Compatibility | Fully compatible with dbt, and lineage as OpenLineage. **Updated 21 Dec 2026:** dbt Core 1.12 with dbt-duckdb is the default engine, and `dbt-oss` v2 runs as a second CI lane | No new modelling language. A dbt conformance suite is a quality gate on both lanes |
| 0006 Licence | Apache-2.0, approved 21 Dec 2026 | Default components must be compatible with it. The PyPI package `dbt` is proprietary, so we use `dbt-core` and `dbt-oss` |

## Who it's for

The primary user is a small data team of 1–10 people that needs a lakehouse and a few data apps, and wants to own them. Typical examples are a startup or scale-up, an SME, a public body or a consultancy delivering to clients. They choose to self-host for cost, EU sovereignty or to avoid lock-in.

What they need to get done:

1. Land files and API data in an S3-compatible lake, safely and repeatably.
2. Transform it with dbt models they already know, or can hire for.
3. Serve the lake to BI tools, notebooks, scripts and other DuckDB processes.
4. Ship internal data apps with logins and roles that also write data back, such as approvals, annotations, targets and forecast inputs.
5. Trace lineage from source file to app, in a standard format other tools can read.
6. Start on one VM and grow to more nodes, or to a hosted setup, without rewriting the project.

Secondary users:

- **Analytics engineers on dbt-duckdb.** They want a migration path that keeps their project as it is and adds serving, apps and lineage.
- **App developers.** They need a typed API on top of a lake and don't want to build the data platform themselves.

## Problems we solve better

Today a small team has to assemble the stack from parts, or adopt a platform it doesn't fully own. The status column reflects the step 2 review.

| Problem | What exists today | RattleDuck answer | Status after step 2 |
| --- | --- | --- | --- |
| Apps that write back | MotherDuck Dives start a Flight run for each write. Windmill offers apps on its own platform | A typed API, write-back tables that are part of the lake, and generated OpenAPI docs, all as ordinary code | Gap narrowed. This is now the lead |
| Assembling the stack | dbt-duckdb, Dagster or Airflow, Evidence or Streamlit, object storage, plus hand-built auth and deployment | `rduck new` creates one project with one config, one CLI and one deployment | Open. No reviewed product documents the full combination, but demand is untested |
| Lineage across tools | OpenLineage from dbt, Airflow and a Dagster plugin. Windmill draws its own graph | OpenLineage events from ingestion through models and API to app writes | Open. No product found that emits events for app writes |
| Many users on DuckDB | Quack, DuckLake on PostgreSQL, and several self-hosted servers | Reuse before building. quack-on-demand is tested in step 4 | Solved by others. No longer a differentiator |
| Trusting incoming data | Validators written by hand, often untested | Kernels with explicit contracts, proved in Rattle | Open. No competitor offers it, and no sign yet that users ask for it |
| Performance claims | Mostly vendor-run tests, some with published scripts | Public, reproducible benchmarks on every release, competitors included | Confirmed for most claims reviewed |

## Positioning

**Tagline:** Data apps that write back, on a lakehouse you own.

**Statement:** For small data teams who want to own their data platform, RattleDuck is an open-source full-stack framework that turns a dbt project into a running lakehouse and data apps that write back, on DuckDB 2. You own every component, including the control plane. It is EU-operable end to end, with no required vendor service.

- **Compared with Windmill**, it is Apache-2.0 with no capped edition, apps are ordinary code behind a typed API, and lineage is standard OpenLineage. Windmill is broader and more mature.
- **Compared with MotherDuck Dives**, you own the control plane as well as the data, and apps write through an API instead of starting a pipeline run. MotherDuck is quicker to start with and more polished. Its option to run compute in your own AWS account still leaves sign-in and operations with MotherDuck.
- **Compared with dbt-duckdb plus glue**, it adds serving, apps, auth and lineage out of the box.
- **Compared with Evidence and Rill**, it is for apps that write back. They are better at charts and exploration, and can sit on top of the same lake.

**On sovereignty:** storing data in the EU is not enough to stand out, because MotherDuck already offers Frankfurt and Dublin. The claim is that an EU team can run every part itself, on EU infrastructure, with no vendor account.

Differentiators, from strongest to weakest:

1. **Write-back apps on the lake.** A typed API, generated docs, logins and roles, in ordinary code.
2. **Ownership of every component.** Apache-2.0, open formats (Parquet, DuckLake), and no required vendor service.
3. **A complete stack in one template.** From `rduck new` to a deployed, authenticated app in minutes. To be proved by the time-to-first-app benchmark.
4. **Compatible with dbt.** Existing projects run, and there is no new language to learn.
5. **Performance is measured.** Benchmarks run in CI and are published with their method, including the ones we lose.

Proved ingestion with Rattle stays in the product but is not part of the headline.

## Product shape

RattleDuck ships two things: a framework (CLI, runtime and libraries) and a full-stack template that uses all of it. The model is full-stack-fastapi-template. It ships a FastAPI backend, a React frontend, JWT auth, interactive API docs, Docker Compose with Traefik and automatic HTTPS, Playwright end-to-end tests, and GitHub Actions CI.

| Layer | What the template includes |
| --- | --- |
| Storage | A DuckLake lake on S3-compatible storage (SeaweedFS for local development) |
| Database | PostgreSQL for auth, app state, the job queue and the DuckLake catalog |
| Ingestion | Source connectors (files, HTTP APIs, databases) and validation kernels |
| Transformation | A dbt project with bronze, silver and gold layers, tests and docs |
| Serving | A Quack endpoint and an HTTP API with OpenAPI/Swagger docs |
| Security | Users, roles, API tokens, and table- and row-level access rules |
| Apps | A web console (project navigator, lineage, SQL with DuckDB-Wasm) and an example app that writes data back |
| Agent access | A read-only MCP server with the same permissions as the API. Planned for 0.x as a Should, so it can be cut if time runs short |
| Operations | Scheduling, OpenLineage events, metrics, logs and health checks |
| Delivery | Docker Compose for development and deployment, a reverse proxy with TLS, CI with tests and benchmark gates, and docs |

Each layer becomes a roadmap milestone and is built one at a time. The v0.1 spike covered only part of the console and a basic model build.

## Role of each technology

Every core technology is new, so each one has a fallback. Details are settled in step 4, Architecture.

| Technology | Role in RattleDuck | Maturity today | Fallback |
| --- | --- | --- | --- |
| DuckDB 2.0 LTS | Query engine | LTS, supported until at least Oct 2027. Its developers advise testing before production | Pin to 2.0.1 or later. Run compatibility tests on each patch release |
| Quack | Server protocol for clients, apps and other nodes | Polished in 2.0, but the protocol is not stable yet. Authorization is permissive by default | Our HTTP API in front, which also covers clients that don't speak Quack |
| quack-on-demand | Multi-user gateway with table, row and column rules | Apache-2.0, small community (about 160 stars) | Our own thin gateway |
| DuckLake | Lake catalog: Parquet on S3, snapshots, time travel | 1.0 in Apr 2026, described as production-ready. 1.1 shipped with DuckDB 2.0 | Plain Parquet plus a DuckDB catalog |
| PostgreSQL | Auth, app state and the DuckLake catalog | Mature. DuckLake's docs recommend it for multi-user lakes | A DuckDB catalog served over Quack, and SQLite for app state |
| SeaweedFS | S3-compatible storage for local development | Apache-2.0 and long established. Its README describes the one-command `weed mini` mode as fine for single-node production | RustFS (Apache-2.0), or any S3-compatible store |
| DuckDB-Wasm | Browser console and local exploration | On npm, `latest` runs engine 1.5.4 and `next` runs 2.0.1. Quack from the browser has an open bug | Snapshots exported as Parquet, as in the spike |
| dbt Core 1.12 + dbt-duckdb | Default transformation engine | Core 1.12 has active support until Jul 2027. dbt-duckdb 1.12.0 shipped on 14 Dec 2026 | `dbt-oss` v2 |
| dbt-oss v2 | Second CI lane, and the likely later default | Apache-2.0, GA in Sep 2026. The bundled DuckDB driver can't load extensions | Stay on Core 1.12 |
| OpenBao | Certificates between services and secrets, in the production profile. Opt-in during 0.x, required for v1. Local development uses an automatic local CA | MPL-2.0 fork of HashiCorp Vault, under the Linux Foundation's OpenSSF. Version 2.7 was announced in Nov 2026. Not tested by us yet | The local CA, plus secrets kept in files on the server |
| OpenLineage | Standard lineage events | Mature. `openlineage-dbt` supports the duckdb adapter | None needed |
| Rattle | Standard for kernels with proved properties | Research preview, unmaintained, unaudited, x86-64 Linux only. Its README says not to deploy it | The same source built as Rust, which is what production ships for now |

**Why SeaweedFS over RustFS:** both are Apache-2.0 and replace MinIO, whose community repository was archived in April 2026. SeaweedFS has the longer track record, while RustFS reached 1.0 only in September 2026. RustFS is closer to MinIO in feel, so it is the fallback. Neither has been tested with DuckLake yet, which is a step 4 check.

## Non-goals

These hold for v1 unless a later ADR changes them.

- **No new modelling language.** dbt compatibility replaces it, and anything extra must not break a standard dbt project.
- **No distributed query engine of our own.** Multi-node means several DuckDB servers sharing a DuckLake catalog, not distributed joins across machines. Petabyte-scale Spark or Trino workloads are out of scope for v1. If users need more scale later, DuckDB Scales is the first option to assess, once its planned open-source release arrives (first half of 2027).
- **Not an OLTP database.** Write-back covers app-level writes (a few to hundreds per second), not high-concurrency transactions.
- **Not a streaming platform.** No sub-second change data capture. Micro-batches are the smallest unit.
- **No drag-and-drop BI builder.** We connect to existing BI tools and ship code-defined apps.
- **No lock-in to Rattle.** Kernels stay portable so we can move them to Rust if Rattle fails.
- **No managed cloud lock-in.** The template runs on any Linux host with Docker and any S3-compatible store.

## Validated facts and hypotheses

A claim counts as validated only once it has been checked in docs or release notes, or in a test run. Sources for the step 2 outcomes are in [02-competitor-landscape.md](02-competitor-landscape.md).

### Validated facts

| Claim | Evidence |
| --- | --- |
| DuckDB 2.0.0 LTS was released on 21 Oct 2026, with support until at least Oct 2027 | DuckDB announcement |
| The Quack protocol is not yet stable in 2.0 | DuckDB history page |
| DuckLake supports several writers through a shared catalog | DuckDB and DuckLake docs. Our own test with conflicting writes is still to do |
| The default DuckDB-Wasm npm build lags the server | Tested 21 Dec 2026: `latest` reports 1.5.4, `next` reports 2.0.1 |
| Rattle is a research preview: x86-64 Linux without glibc, Bazel, no registry, unmaintained, not for deployment | Rattle README |
| Rattle bootstrap takes 4–6 h and 32 GiB of RAM | README figures quoted by two builders, who measured 5 h 13 min and 2 h 37 min |
| Calling C through FFI cancels Rattle's proof for the whole binary | Rattle README |
| dbt v2 is GA, and its open-source distribution `dbt-oss` is Apache-2.0. The `dbt` package is proprietary | dbt docs and PyPI |
| `openlineage-dbt` supports the duckdb adapter | OpenLineage docs. Live support for dbt v2 was validated on Snowflake and Databricks, not DuckDB |
| Most performance claims in this market come from the vendor being measured | Step 2 review |

### Hypotheses killed in step 2

| Claim | Why |
| --- | --- |
| Many users on DuckDB means one process per file, or MotherDuck | Quack and at least five self-hostable servers now cover it |
| Write-back needs a separate app and database | MotherDuck Dives and Windmill offer it inside the platform |
| Lineage stops at the edge of dbt | dbt, Airflow and Dagster can emit OpenLineage, and Windmill draws a cross-tool graph |
| The new dbt engine's DuckDB adapter is in beta | dbt's docs list it as supported on v2.0+. Feature gaps remain |

### Hypotheses still open

| Claim | Planned check |
| --- | --- |
| Small teams will pick one integrated stack over glue code | User interviews, and benchmark workload 9 (time to first app) |
| Small teams prefer self-hosting for cost and sovereignty | User interviews, plus a cost model against MotherDuck's $250 Business plan |
| Quack is fast enough to serve app traffic | Benchmark workloads 3 and 4 |
| Users want lineage that reaches the API and the app | Prototype, then interviews |
| Proved kernels make incoming data more trustworthy in practice | Benchmark workload 7, against DuckDB's CSV reader and dbt tests |
| DuckDB-Wasm can speak Quack from a browser | Documented, but an open bug reports failures on a 2.0 build. Test in step 4 |
| Evidence and Rill have no app write-back | Based on not finding it in their docs. Recheck before publishing the comparison |
| Typed API writes feel faster than MotherDuck's Flight runs | Measure in step 5, if MotherDuck's terms allow it |

## Risks and open questions

The largest risk is scope. A full stack, full dbt compatibility, multi-node and hosting recipes add up to a lot for a solo side project, so the roadmap must ship something useful at every milestone. Releases are therefore numbered 0.x.y, with no date for v1. The 0.x releases target one server, with dbt, the HTTP API, the example app with login, and the console. Multi-node is required before v1: two API nodes and two DuckDB nodes must pass a 250-user run. General row-level security and hosting recipes come later.

| Risk | Mitigation |
| --- | --- |
| Scope is too large for the available time | Milestones that each ship a usable release, and the non-goals above |
| Windmill already combines apps, DuckLake, dbt runs and lineage, with a large community | Lead on licence, ordinary code, typed APIs and OpenLineage. Include Windmill in the benchmarks |
| MotherDuck or the DuckDB team ships a self-hosted multi-user product | Compete on apps and ownership, not on the server |
| AWS owns DuckLabs, the company that develops DuckDB, which sits awkwardly with a sovereignty message | Say so openly. DuckDB, DuckLake and Quack are MIT-licensed under the DuckDB Foundation, versions are pinned, and nothing requires an AWS service |
| DuckLake 2.0 plans roles and access control that would overlap ours | Keep access rules in a thin, replaceable layer. Review when DuckLake 2.0 has a date |
| Quack allows everything by default to any client with the token | Never expose it directly. Put a gateway or authorization hooks in front, deny by default, and test it in CI |
| Rattle's README says not to deploy it | Ship the Rust build in production until Rattle is deployable. Run the Rattle build in CI, and never describe the production binary as proved |
| Rattle is abandoned or stalls | Kernels kept portable to Rust, with a planned move if Rattle stalls |
| "Full dbt compatibility" moves as dbt changes (1.x Jinja versus the v2 engine) | A conformance suite built from public dbt projects, run in CI against Core 1.12 and `dbt-oss` v2 |
| The Quack protocol changes in DuckDB 2.0.x patches | Pinned versions, protocol tests, and the HTTP API as a stable layer for clients |

Open questions:

- [x] **Which dbt is the reference?** Updated on 21 Dec 2026: dbt Core 1.12 with dbt-duckdb is the default engine, and `dbt-oss` v2 runs as a CI lane. This replaces the first decision, which was to target v2. The reason is that v2's bundled DuckDB driver can't load extensions yet.
- [x] **What is the hosted service?** Decided on 21 Dec 2026: open source only, as deployment recipes, with no commercial offer.
- [x] **Is EU data sovereignty part of the headline?** Decided on 21 Dec 2026: yes. Sharpened on 22 Dec 2026 to "EU-operable end to end, with no required vendor service".
- [x] **Which platforms do we support?** Decided on 21 Dec 2026: development on Linux and macOS, servers on Linux.
- [x] **Do we build our own multi-user gateway?** Decided on 22 Dec 2026: test quack-on-demand in step 4 first.
- [x] **What language is the core written in?** Decided on 24 Dec 2026: Python for the core, Rattle and Rust for kernels.
- [x] **Is PostgreSQL part of the default stack?** Decided on 24 Dec 2026: yes. Edits are saved there first and then flushed to the lake. See [04-architecture.md](04-architecture.md).
- [x] **Is MCP or other agent access included?** Decided on 22 Dec 2026: a read-only MCP server, as a Should. Local connections come first, and remote ones follow single sign-on. Writes through MCP are not planned before v1.

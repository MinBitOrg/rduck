# RattleDuck: requirements (v1.0, approved)

24 December 2026 · Mauro

*Step 3 of the kickoff. Builds on [01-vision-and-positioning.md](01-vision-and-positioning.md) (v0.3) and [02-competitor-landscape.md](02-competitor-landscape.md). It says what RattleDuck must do and how we check it. How it is built is decided in step 4, Architecture.*

## Summary

- **The product is proved by one app.** Store managers enter monthly sales targets, compare them with actuals from the lake, and never lose an edit when two people change the same number.
- **Releases are 0.x.y until it is ready.** 0.x must handle 25 users and 100 writes per second on one server. Larger loads are measured from the start and published, but don't block a 0.x release.
- **The design must scale out later without a rewrite.** API nodes hold no state, and any node can be replaced.
- **The main finding while writing this:** DuckLake detects conflicts per table and per data file, not per row. It cannot provide the row-level version check on its own, so accepted writes need a transactional store in front of the lake. This supports the PostgreSQL hypothesis, which step 4 still has to test.

Mauro approved this document on 24 December 2026, with the changes listed in [Approval decisions](#approval-decisions).

## How to read this

- **Must:** the stage is not complete without it. **Should:** planned, but the first thing to cut. **Could:** only if it is cheap.
- **Stage 0.x** means some 0.x release delivers it. **Stage v1** means it may be missing during 0.x but not in v1. Step 6, Roadmap, assigns requirements to releases.
- **(provisional)** marks an accepted performance number that will be fixed after the step 4 measurements.
- **(proposed)** marks a newer number that still needs a measurement behind it.

## Decided in the interview

| Topic | Decision (22 December 2026) |
| --- | --- |
| Example app | Retail targets per store, product category and month, compared with actual sales. Data comes from a seeded synthetic generator that also makes the benchmark datasets |
| Concurrent edits | Optimistic concurrency is the API standard. Stale writes get `412 Precondition Failed` with the current value. Last-write-wins is an explicit opt-in per table |
| History | Every accepted write is kept in an append-only history. Rejected attempts are stored as conflicts |
| Versions | 0.x.y releases, with no date for v1. A 0.x release every 2–3 weeks |
| Scale | 25 users and 100 writes per second on one server are 0.x gates. 250, 1,000 and 5,000 users and 500+ writes per second are benchmarked from the start |
| Multi-node | Required for v1: at least two API nodes and two DuckDB nodes passing the 250-user run. 1,000 and 5,000 users stay published results |
| Machine identity | OpenBao for certificates and secrets in the production profile. Local development uses an automatic local CA |
| People | Email and password, plus generic OIDC single sign-on (Keycloak, Authentik) |
| Agent access | A read-only MCP server is a Should |
| Time | 24+ hours a week, about half on features. Several full days over Christmas go to the step 4 spikes |

**Identity in 0.x (confirmed 24 December 2026):** email and password login is a Must in 0.x. OIDC is optional and OpenBao is opt-in until v1, when all three must be tested.

## The example app

**Users:** a *store manager* enters targets, an *analyst* reads and compares, and an *admin* manages users and roles.

**Main flow:**

1. A manager logs in and opens a grid of targets for their own store, by product category and month, with actual sales beside each target.
2. They change a target and save. The new value and its difference from actuals appear at once.
3. If a colleague saved the same cell first, the app shows both values. The manager keeps the colleague's value or saves their own on top of it.
4. Anyone with access can open a cell's history: who changed it, when, the old value and the new one.
5. Targets reach the lake, where dbt models and BI tools can use them.

**Datasets.** All use 200 stores, 30 categories and 36 months, which gives 216,000 target cells.

| Name | Sales lines | Use |
| --- | --- | --- |
| `dev` | 1 million | `rduck new`, tests, CI |
| `r10` | 60 million, about the size of the largest TPC-H SF10 table | Workloads 4 and 5 |
| `r100` | 600 million | Scale runs |

TPC-H SF10 stays the starting point for workload 1, because it can be compared with other engines. The retail data is ours, so it cannot.

## Functional requirements

### Project and developer experience

| ID | Requirement | Priority | Stage | How we check it |
| --- | --- | --- | --- | --- |
| DX-1 | `rduck new` creates a complete project that runs locally with one more command, on Linux and macOS | Must | 0.x | End-to-end test on both systems |
| DX-2 | The project is ordinary code: a standard dbt project, API code and a web app that can be edited and versioned in git | Must | 0.x | The dbt project runs with plain `dbt build`, without `rduck` |
| DX-3 | One config file covers development and production profiles. Secrets are never stored in it | Must | 0.x | Secret scan in CI |
| DX-4 | A second app or write-back table can be added by following a documented guide | Must | 0.x | The guide runs as a test |
| DX-5 | Upgrading between 0.x releases has written steps, and data migrations run automatically | Must | 0.x | CI upgrades a project from the previous release |

### Data generator

| ID | Requirement | Priority | Stage | How we check it |
| --- | --- | --- | --- | --- |
| GEN-1 | The same seed, size and generator version give identical data | Must | 0.x | Checksums compared in CI |
| GEN-2 | Data has seasonality, promotions, store differences and a controlled share of bad rows, with the expected bad rows listed | Must | 0.x | Counts match the generator's report |
| GEN-3 | It generates write traffic too: normal edits and deliberate conflicts | Must | 0.x | Used by workloads 4 and 5 |

### Ingestion and kernels

| ID | Requirement | Priority | Stage | How we check it |
| --- | --- | --- | --- | --- |
| ING-1 | Load CSV and Parquet files into the lake. Loading the same file twice does not duplicate rows | Must | 0.x | Repeat-load test |
| ING-2 | Load from HTTP APIs and databases | Should | 0.x | One connector test each |
| ING-3 | Bad rows go to a quarantine table with the reason. They are never dropped silently | Must | 0.x | Every bad row from GEN-2 is found |
| KER-1 | The CSV validation kernel has a written contract and builds from one source as both Rattle and Rust | Must | 0.x | Both builds agree on the same test files |
| KER-2 | Production ships the Rust build and never describes it as proved | Must | 0.x | Release checklist |

### Transformation

| ID | Requirement | Priority | Stage | How we check it |
| --- | --- | --- | --- | --- |
| DBT-1 | dbt Core 1.12 with dbt-duckdb is the default engine, writing to DuckLake | Must | 0.x | Conformance suite passes |
| DBT-2 | `dbt-oss` v2 runs the same suite as a second CI lane. Known gaps are published | Must | 0.x | CI report. It does not block a release |
| DBT-3 | An existing dbt-duckdb project can be brought in without changing its models | Must | v1 | Tested on at least three public projects |
| DBT-4 | Builds can run on a schedule and on demand, and never leave half-updated tables visible | Must | 0.x | Interrupted-build test |
| DBT-5 | The project can also be run from Dagster or Airflow | Should | v1 | Documented example |

### API and write-back

| ID | Requirement | Priority | Stage | How we check it |
| --- | --- | --- | --- | --- |
| API-1 | A typed HTTP API with generated OpenAPI docs, and a generated client for the web app | Must | 0.x | The client is regenerated in CI without differences |
| API-2 | Every editable row has a version, returned as an `ETag`. Updates send it back in `If-Match` | Must | 0.x | Contract tests |
| API-3 | A stale update gets `412`, with the current value and its version in the body | Must | 0.x | Workload 5 |
| API-4 | An update without `If-Match` is refused with `428 Precondition Required` | Must | 0.x | Contract tests |
| API-5 | A client can safely repeat a write after a timeout by sending an idempotency key. Otherwise its own first write looks like someone else's conflict | Must | 0.x | Dropped-connection test |
| API-6 | Each accepted write adds a history entry in the same transaction: who, when, old value, new value | Must | 0.x | History always replays to the current state |
| API-7 | Each rejected write is stored as a conflict: who, when, the version they had, the value they tried and the value that won | Must | 0.x | Conflicts stored equal `412` responses sent |
| API-8 | Last-write-wins is off by default and turned on per table in code. Its writes still go into the history | Must | 0.x | Contract tests |
| API-9 | Saving several cells at once is all or nothing. If any cell is stale, nothing is saved and the response lists every stale cell | Must | 0.x | Contract tests |
| API-10 | An accepted write is visible through the API at once, and in the lake within 60 seconds (provisional) | Must | 0.x | Measured in workload 4 |
| API-11 | An accepted write survives a crash of any single process, and is applied to the lake exactly once | Must | 0.x | Processes are killed during workload 4 |

### Serving and agents

| ID | Requirement | Priority | Stage | How we check it |
| --- | --- | --- | --- | --- |
| SRV-1 | BI tools, notebooks and DuckDB clients can query the lake remotely with their own credentials | Must | 0.x | Tests with a DuckDB client and one BI tool |
| SRV-2 | Raw Quack is never reachable from outside. A gateway in front denies by default | Must | 0.x | Network and permission tests in CI |
| SRV-3 | Direct SQL clients cannot change write-back tables. Changes go through the API, so the history stays complete | Must | 0.x | Permission test |
| MCP-1 | A read-only MCP server exposes the lake with the same permissions as the API, starting with local connections and an API token | Should | 0.x | A write attempt is refused |
| MCP-2 | Remote MCP connections use OAuth, as the MCP specification describes | Should | v1 | Tested with the OIDC providers |

MCP-2 waits for the single sign-on work because remote MCP authorization needs an OAuth server.

### Web console

| ID | Requirement | Priority | Stage | How we check it |
| --- | --- | --- | --- | --- |
| CON-1 | Browse tables, models, runs and lineage | Must | 0.x | End-to-end test |
| CON-2 | Run SQL in the browser with DuckDB-Wasm on data the user may read | Must | 0.x | End-to-end test |
| CON-3 | See history and conflicts for write-back tables | Should | 0.x | End-to-end test |
| CON-4 | Query the server live over Quack from the browser | Could | v1 | Depends on an open DuckDB-Wasm bug |

### Identity and access

| ID | Requirement | Priority | Stage | How we check it |
| --- | --- | --- | --- | --- |
| IAM-1 | Email and password login with secure password storage, reset and login rate limits | Must | 0.x | Security tests |
| IAM-2 | OIDC single sign-on that works with any standard provider | Should in 0.x, Must for v1 | v1 | Tested against Keycloak and Authentik |
| IAM-3 | Three starting roles (admin, editor, reader) with table-level permissions, applied equally to the API, SQL and MCP | Must | 0.x | One permission test suite run against all three |
| IAM-4 | API tokens that belong to a user or service, expire and can be revoked | Must | 0.x | Contract tests |
| IAM-5 | Row-level rules on lake tables | Must | Later | Out of scope until multi-node |
| IAM-6 | In the example app, managers can edit only the targets of their own store. The app's API code checks this on every write | Must | 0.x | Writes to another store are refused, including inside a multi-cell save |
| SEC-1 | In the production profile, connections between services use mutual TLS with certificates issued by OpenBao, valid for 24 hours at most and renewed automatically | Must | v1, opt-in during 0.x | A service without a valid certificate is refused |
| SEC-2 | In the production profile, OpenBao holds S3 keys, database credentials and Quack tokens. They can be rotated without downtime | Must | v1, opt-in during 0.x | Rotation test under load |
| SEC-3 | Local development creates its own CA and certificates with no manual step | Must | 0.x | Part of DX-1 |
| SEC-4 | OpenBao can restart without a cloud key service. Running services survive an OpenBao outage until their certificates expire | Must | v1, opt-in during 0.x | Restart and outage tests |

### Lineage and operations

| ID | Requirement | Priority | Stage | How we check it |
| --- | --- | --- | --- | --- |
| LIN-1 | OpenLineage events for ingestion, dbt models and write-back tables, with one graph from source file to app | Must | 0.x | Events pass the OpenLineage schema |
| LIN-2 | Write-back events are sent per batch flushed to the lake, not per edit | Must | 0.x | Event count under workload 4 |
| OPS-1 | Metrics, structured logs and health checks for every service, in open formats | Must | 0.x | Checked in the deployment test |
| OPS-2 | One command backs up the database, catalog and lake files as one consistent set, and one command restores it | Must | 0.x | Restore test before every release |
| OPS-3 | Lake compaction and snapshot clean-up run automatically | Must | 0.x | Workload 6 |

## Performance requirements

**Reference server (provisional):** one EU-hosted Linux VM with 8 vCPU, 32 GB of RAM and local SSD. The load generator runs on a second machine. Everything RattleDuck needs runs on the reference server, including storage.

**A "user"** is a simulated person following the example app's main flow, with one request every 10 seconds on average (provisional). 25 users therefore create only 2 or 3 requests per second. The write gate is a separate and much heavier test.

### 0.x gates

| Gate | Workload | Must achieve on dataset `r10` |
| --- | --- | --- |
| P-1 | 4a: 25 users, while P-2 runs in the background | App pages and grids p95 ≤ 300 ms, dashboards p95 ≤ 1.5 s (provisional) |
| P-2 | 4b: 100 single-row writes per second and 900 reads per second, for 30 minutes | Writes p95 ≤ 200 ms and p99 ≤ 500 ms, no server errors, lake delay ≤ 60 s throughout (provisional) |
| P-3 | 5: 2, 8 and 16 writers updating the same rows through the API | **No lost updates.** Accepted writes equal version increases, and refused writes equal stored conflicts. Accepted writes p95 ≤ 300 ms (provisional) |
| P-4 | 9a: time to first app on a developer laptop | One write saved in ≤ 10 minutes and ≤ 5 manual steps, excluding the Docker install (provisional) |
| P-5 | 9b: time to first app on an empty VM, with TLS and login | ≤ 30 minutes and ≤ 10 manual steps (provisional) |

**When each gate starts.** A gate applies from the release that introduces its feature, and is protected against regressions from then on.

| Gate | Applies from the first release that has |
| --- | --- |
| P-1 | The example app's grid and dashboard |
| P-2 | The write-back API and its flush to the lake |
| P-3 | Row versions and stored conflicts |
| P-4 | `rduck new` with the example app |
| P-5 | The server deployment with TLS and login |

**P-2 is demanding.** 1,000 requests per second on 8 vCPU leaves about 8 ms of CPU time per request for the whole stack. That is only realistic if most reads are small. The provisional mix is 880 grid or row lookups and 20 dashboard queries per second. If step 4 shows this doesn't fit, we change the read mix or the server openly rather than drop the gate.

### Regression gates

| ID | Requirement | Priority | Stage |
| --- | --- | --- | --- |
| REG-1 | A release is blocked if p95 latency or throughput on any gated workload is more than 10% worse (proposed) than in the previous release | Must | 0.x |
| REG-2 | Benchmarks run every night and feed a public trend page | Must | 0.x |
| REG-3 | A comparison uses the median of at least five runs, on the same server type, dataset and settings | Must | 0.x |

REG-3 is there because rented servers vary from run to run. If the normal spread turns out to be close to 10%, the threshold or the server must change, or the gate will block good releases. The absolute limits above still apply, so several small regressions in a row cannot add up unnoticed past them.

### Efficiency targets

Measured from the first release and shown on the trend page. They are targets, not release gates.

| ID | Measure | Target (proposed) |
| --- | --- | --- |
| EFF-1 | Idle memory of the whole stack, five minutes after start with the `dev` dataset | ≤ 4 GB, an eighth of the reference server |
| EFF-2 | Total compressed size of all container images | ≤ 2 GB |
| EFF-3 | Cold start: from starting the stack, with images already downloaded, to a working login | ≤ 60 seconds |
| EFF-4 | Cost of one nightly run and one full release run, in euros of server time | None yet. Set after the first month of runs |

With the OpenBao profile turned on, EFF-1 to EFF-3 are reported separately, so its cost is visible.

### Scale benchmarks, published but not 0.x gates

| Run | Load | From when |
| --- | --- | --- |
| S-1 | 250, 1,000 and 5,000 users | Every release that includes the example app, on one server first |
| S-2 | 250 and 500 writes per second, then upwards until it fails | Same |
| S-3 | S-1 and S-2 on several nodes | From the first multi-node release |
| S-4 | TPC-H at SF10, then SF100 | SF10 from the first release |

The 250-user run on several nodes becomes a gate for v1 (SCA-6). Each run reports the highest load that still meets the 0.x latency limits, and what gave way first. The other landscape workloads (2, 3, 6, 7 and 8) are reported without gates. Step 5 sets the full method and the competitor runs.

## Scale-out requirements

These constrain the design from the first release, even on one server.

| ID | Requirement | Stage | How we check it |
| --- | --- | --- | --- |
| SCA-1 | API nodes keep no state in memory or on disk that another node needs | 0.x | The end-to-end tests pass with two API nodes behind a proxy |
| SCA-2 | All lasting state lives in the database, the DuckLake catalog or S3-compatible storage | 0.x | Every other container can be deleted and recreated without data loss |
| SCA-3 | DuckDB nodes are interchangeable and reached only through the gateway | 0.x | A DuckDB node is killed under load, and new queries succeed on another |
| SCA-4 | Background jobs such as flushing and compaction are safe when two copies run by accident | 0.x | Two-copy test |
| SCA-5 | Moving from one server to several is a deployment change, not a project change | v1 | The same project runs on both |
| SCA-6 | Two API nodes and two DuckDB nodes serve 250 users within the 0.x latency limits | v1 | S-1 at 250 users, run on several nodes |

Running two API nodes in CI from the start costs little and catches hidden state early.

## Ownership and privacy

| ID | Requirement | Priority | Stage |
| --- | --- | --- | --- |
| OWN-1 | A deployed system runs with outbound internet blocked. DuckDB extensions are packaged in the images, not downloaded at start | Must | 0.x |
| OWN-2 | No telemetry is sent, including dbt's own usage statistics | Must | 0.x |
| OWN-3 | Every default component is open source and can be self-hosted, with licences listed for each release | Must | 0.x |
| OWN-4 | All data can be exported in open formats: Parquet, SQL and OpenLineage JSON | Must | 0.x |
| PRV-1 | History stores a user ID, not a name or email, so a person's details can be erased while the history stays intact | Must | 0.x |
| PRV-2 | How long conflicts and history are kept is configurable. The default is to keep everything | Should | 0.x |

## Quality gates

| ID | Requirement | Priority | Stage |
| --- | --- | --- | --- |
| QUA-1 | Every requirement marked Must has an automated check before its stage closes, or a named manual one | Must | 0.x |
| QUA-2 | Every release publishes its benchmark results with configuration, scripts and raw timings, including those it loses | Must | 0.x |
| QUA-3 | Third-party versions are pinned. Dependencies are scanned for known vulnerabilities on every change, and high or critical ones block a release | Must | 0.x |
| QUA-4 | Core packages keep test coverage of at least 85% of lines (proposed), and a change cannot lower it below that | Must | 0.x |
| QUA-5 | Type checks and linting pass on all code we ship, including the generated project | Must | 0.x |
| QUA-6 | A licence scan blocks any dependency whose licence is not on the approved list | Must | 0.x |

"Core packages" means the framework code (CLI, runtime and libraries), and not the example app, which is covered by end-to-end tests. Step 4 names the packages once the core language is chosen.

## What v1 means

v1 has no date. It is called v1 only when all of these hold:

1. Every Must for 0.x and v1 is met.
2. Both login methods and the OpenBao production profile have been tested, including restart and rotation.
3. All 0.x performance gates have passed in three releases in a row.
4. The 250-user run passes on at least two API nodes and two DuckDB nodes (SCA-6, decided 22 December 2026).
5. The API and project layout have been stable for two releases, and breaking changes from then on need a new major version.
6. At least one team other than you has run it with real data. Demand is still our least tested assumption.

## Out of scope

The vision doc's non-goals still apply. These are also not planned before v1: writes through MCP, approval workflows, offline editing, live co-editing (as in Google Sheets), and a hosted service.

## Does this fit your time?

At 24 hours a week with half on features, a 2–3 week release has about **24–36 feature hours**. That is room for one thin slice, not a whole layer. Two consequences:

- The first release should be the narrowest path that saves a target: generator, one dbt model, one editable table, password login and the grid. The console, lineage and connectors follow.
- OpenBao is the best candidate to come later within 0.x. It adds setup, restart and renewal work, and one server with a local CA can already be tested without it. That is why SEC-1, SEC-2 and SEC-4 are opt-in until v1.

## Facts checked for this document

Checked on 22 December 2026 in documentation, not by running anything.

| Fact | Consequence |
| --- | --- |
| DuckLake reports conflicts [per table and per data file](https://ducklake.select/docs/stable/duckdb/advanced_features/conflict_resolution). Two deletes from the same file conflict, even for different rows | Row versions (API-2, API-3) need a transactional store in front of the lake |
| DuckLake [stores small inserts in its catalog](https://ducklake.select/docs/stable/duckdb/advanced_features/data_inlining), 10 rows or fewer by default, until they are flushed | A real alternative for buffering writes, though not for row versions |
| In [DuckLake's own test](https://ducklake.select/2026/04/02/data-inlining-in-ducklake/), one writer took 375 s for 30,000 small batches, or about 80 commits per second | One writer committing row by row may miss 100 writes per second. The hardware differs from ours, so we must measure |
| Quack [speaks plain HTTP](https://duckdb.org/docs/2.0/quack/setup/reverse_proxy), and DuckDB's docs put a reverse proxy in front for TLS | Mutual TLS for Quack (SEC-1) needs a proxy |
| OpenBao is [MPL-2.0](https://github.com/openbao/openbao) and under the [Linux Foundation's OpenSSF](https://infoq.com/news/2026/11/vault-fork-openbao-27) | Fits OWN-3 as a separate service |
| OpenBao can [unseal itself with a local key](https://openbao.org/docs/configuration/seal/static/) | SEC-4 is possible without a cloud provider. Whoever holds that key can open the store, so where it is kept matters |
| quack-on-demand [runs with Docker Compose and includes PostgreSQL](https://starlake-ai.github.io/quack-on-demand/getting-started/quickstart). Its clients connect over Arrow Flight SQL | It can be tested on one server. Whether plain DuckDB clients can use it (SRV-1) must be checked |
| MCP authorization is optional, but [HTTP servers should follow its OAuth rules](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) | Local MCP first, remote after single sign-on |

## Hypotheses for step 4

In this order, because the first two decide the architecture:

1. **Write path.** Compare writes buffered in PostgreSQL and flushed in micro-batches with DuckLake inlining, against P-2, P-3 and API-11.
2. **Gateway.** Does quack-on-demand cover SRV-1, SRV-2, IAM-3 and SCA-3, and what does it cost in memory and latency?
3. **Reading fresh targets.** How does a dashboard join targets that are not yet in the lake with actuals that are?
4. **Storage.** Does DuckLake work correctly on SeaweedFS, including under concurrent writes?
5. **Certificates.** What do the proxies and OpenBao add in latency, memory and setup steps?
6. **Browser.** Does the current DuckDB-Wasm `next` build connect over Quack?

## Approval decisions

Taken by Mauro on 24 December 2026.

| Topic | Decision | Where |
| --- | --- | --- |
| Store access | Managers edit only their own store, checked in the example app's API code in 0.x. General row-level rules come later | IAM-6 |
| Saving several cells | All or nothing | API-9 |
| Performance numbers | Accepted as provisional, and fixed after the step 4 measurements | Performance requirements |
| Identity in 0.x | Password login is a Must. OIDC is optional and OpenBao is opt-in until v1 | IAM-1, IAM-2, SEC-1 to SEC-4 |
| Gates phase in | Each gate starts with the release that introduces its feature, and is regression-protected after that | 0.x gates |
| Regression gates | More than 10% worse (proposed) blocks the release. Nightly runs feed a public trend page | REG-1 to REG-3 |
| Efficiency targets | Memory, image sizes, cold start and benchmark cost, measured from the first release | EFF-1 to EFF-4 |
| Code quality gates | Coverage, type checks, linting, dependency and licence scans | QUA-3 to QUA-6 |

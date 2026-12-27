# RattleDuck: architecture (v1.0)

25 December 2026 · Mauro

*Step 4 of the kickoff. Builds on [03-requirements.md](03-requirements.md) (v1.0). Approved by Mauro on 25 December 2026.*

## Summary

- **Write path: your PostgreSQL hypothesis holds.** Edits go to PostgreSQL and are flushed to the lake in small batches. Writing row versions straight into DuckLake reached at most 29 accepted writes per second, against a gate of 100.
- **No accepted write was lost or duplicated**, even when we repeatedly killed the API, PostgreSQL, the flush job and the storage server.
- **Gateway: quack-on-demand passed the tests we ran.** We don't need to write our own. Its main risk is that one person maintains it.
- **Jobs run in one small Python worker** with its queue in PostgreSQL. When we killed a worker, another one took over its job after 23 seconds.
- **Backups must copy PostgreSQL as a whole.** Restoring a plain SQL dump would silently stop the flush to the lake.
- **The full P-2 load ran for 5 minutes on 4 cores** with no errors and a write p95 of 6 ms. This is encouraging, but it is not the gate: the run was short, on one machine, with a 10-second dashboard cache.

## Proposed design

```
 Browser ──> Proxy ──> API (FastAPI, no state) ──> PostgreSQL
                │          │                        app data, job queue,
                │          │ dashboards             gateway data, lake catalog
                │          v                                ^
 BI, DuckDB ────┴──> quack-on-demand ──> DuckDB nodes ──────┤
                                              │             │
                                              v             │
                      SeaweedFS (S3): lake files <── Worker: flush, compaction,
                                                     ingestion, dbt builds
```

- **Saving an edit** is one PostgreSQL transaction. It checks the row version, updates the target, and writes the history entry and the idempotency key. A stale edit stores a conflict instead.
- **App pages read PostgreSQL**, so an edit is visible at once. Monthly actuals are copied there after each dbt build, because the grid shows them beside the targets.
- **Dashboards read the lake** through the gateway and may be a few seconds behind.
- **The flush job** records how far it got inside the same DuckLake commit as the data. After a crash it continues from there, so nothing is applied twice.

## Decision 1: write path (ADR-0007)

**Approved by Mauro on 24 December 2026: option A, PostgreSQL first, then flush.**

| | A. PostgreSQL first, then flush | B. DuckLake only |
| --- | --- | --- |
| Accepted writes on different rows | 100 per second held for 5 minutes. Limit not reached | 26 per second with 1 writer, 29 with 8, 18 with 16 |
| 16 writers on the same 4 rows | 656 accepted per second, p95 7 ms | 18 accepted per second, p95 166 ms |
| What a stale edit gets | The current value, as API-3 requires | Often a conflict on the whole data file, even when another row changed |
| Lost updates | None | None |
| Cost | A flush job, and targets stored twice | None extra |

DuckLake's inlining doesn't rescue option B. Simple appends stayed at about 95 per second whether 1 or 16 writers were sending, because every commit takes the next snapshot number in turn.

**Why A:** it meets the gate and lost nothing in the crash tests. It also confirms PostgreSQL in the default stack for app state and the DuckLake catalog.

### What we tried to break

| Test | Result |
| --- | --- |
| API killed 3 times, PostgreSQL crashed 3 times and the flush job killed 25 times, during 6,330 writes | Every write applied exactly once. Clients retried 121 times with the same idempotency key |
| Two flush jobs running at once, without a lock | No duplicates. One succeeds and the other is refused |
| Storage server killed 3 times during writes | Writes unaffected (p95 3 ms). The flush caught up afterwards |
| 16 writers saving 5 overlapping cells at a time | All or nothing held. 7,245 stale cells reported, 7,245 conflicts stored |
| 2, 8 and 16 writers on the same rows (P-3) | Accepted-write p95 of 2, 4 and 7 ms. Counts matched |

### Rules the design must follow

We learned these from two 5-minute runs that failed their latency limits.

1. **Compact every minute, including files with a single deleted row.** This includes the small table that holds the flush position. With a small tolerance, files piled up from 30 to 56 and dashboards slowed until requests timed out.
2. **Keep old lake files longer than the longest query.** Deleting them after 5 seconds broke 7 running dashboards. 10 minutes worked. The final value should exceed the gateway's query time limit.
3. **Open a small, fixed set of gateway connections when the API starts.** Each login costs about 0.4 seconds, and many at once overloaded the gateway.
4. **Compact halfway between two flushes.** Found on 27 December 2026: when both jobs started in the same second, the flush won every time, and compaction never finished its first step.
5. **The flush must never replace a newer version with an older one.** Transaction ids don't follow the order of the versions, so an older version can arrive in a later batch. The merge compares versions.

## Decision 2: gateway (ADR-0008)

**Approved by Mauro on 24 December 2026: adopt quack-on-demand behind a thin layer of our own.**

Tested with quack-on-demand 0.19.0, two DuckDB nodes and our existing lake.

| Requirement | Result |
| --- | --- |
| SRV-1, remote clients | A plain DuckDB client and an Arrow Flight SQL client both worked. **No BI tool tested yet** |
| SRV-2, deny by default | A reader was refused on 14 attempts, including ungranted tables, direct S3 and local files, secrets and `ATTACH`. The node ports listen on all addresses, so the deployment must keep them on a private network |
| SRV-3, no direct changes to targets | Insert, update and drop were refused |
| IAM-3, same roles everywhere | Table permissions work, and so did one row rule. Our API still needs its own checks, so roles must be kept in step between the two |
| SCA-3, replaceable nodes | We killed one of two nodes under load: 699 queries, no errors. The node was replaced automatically |

**Cost:** 10–35 ms more per query with one connection, and about 0.8 GB of memory for the manager plus 0.17 GB per node.

**Risks:**

- One person wrote at least 280 of its last 300 commits. Our fallback is our own thin gateway, so the API should use only plain SQL over Quack and no features specific to this product.
- It moves fast. Its changelog lists fixes for two security problems in the version we tested: admin sessions outliving a locked account, and two databases sharing one data folder. Version 0.20.0, released on 27 December 2026, has both fixes. We can develop on 0.19.0, but no RattleDuck release should ship with it. We pin 0.20.0 or later and rerun these tests before release 0.3.
- Its database holds the storage keys and catalog password, so backups of that database must be protected like secrets.

## Decision 3: core language (ADR-0009)

**Approved by Mauro on 24 December 2026: Python core, Rust kernels.**

| | A. Python core, Rust kernels | B. Rust core |
| --- | --- | --- |
| Speed | The Python API used about 0.6 cores for 1,000 requests per second, with a write p95 of 6 ms | Likely lower CPU and memory. Not measured |
| Fit with the stack | dbt Core is Python, and FastAPI generates the OpenAPI docs | dbt still brings Python into the images |
| For users | Data teams usually know Python and can change the generated app | Fewer data teams can change the code |
| Your time | One main language for the CLI, API and jobs | More work per feature, in my judgement |

Kernels stay in Rattle and Rust, as in ADR-0003. If one API path becomes too slow, it can move to Rust later without changing the HTTP API.

## Storage: SeaweedFS works with DuckLake

Loading, updates, flushes, compaction and clean-up all worked, including while other jobs were reading and writing. Data stayed correct after three forced stops. The 60-million-row sales table takes 493 MB. I see no reason to switch to RustFS.

## dbt: works while edits are being flushed

Tested with dbt Core 1.12.8 and dbt-duckdb 1.12.0, writing to the same lake as the flush job and compaction.

- **Four full builds in a row passed** while 100 edits per second arrived. Write p95 stayed at 6 ms.
- **We killed four more builds**, two of them while tables were being built. A reader checking both tables throughout always saw complete ones, and the next build passed.
- **Three of 61 flushes and one compaction step were refused** because another job had just committed. All succeeded on a later try, and the lake matched PostgreSQL at the end. Jobs that write to the lake must therefore retry.
- **Each table is replaced as a whole, but the build is not.** After a killed build, some tables can be new and others old until the next one. This meets DBT-4 as written. If you want the whole build to appear at once, it needs extra design.

## Browser: DuckDB-Wasm works over Quack

The `next` build (1.33.1-dev136.0, engine 2.0.1) ran queries in Chromium against a DuckDB node and through the gateway, with the user's permissions. Queries took 46–85 ms once connected, and connecting took about 0.5 seconds. The bug noted in the vision doc did not appear in this test.

- CON-4 is a Could for v1 because of that bug. It could now come earlier.
- The engine file is 33 MB before compression, so the console should load it only when someone opens the SQL page.
- The browser must use a short-lived token, never the user's password.
- We serve the browser extensions ourselves, which OWN-1 needs anyway.

## Certificates: cheap to run, more to set up

Tested with OpenBao 2.7.1 and an nginx proxy on each side of the gateway connection, because DuckDB's Quack client has no option for a client certificate.

| Check | Result |
| --- | --- |
| Connection without a certificate | Refused |
| Extra latency through both proxies | None we could measure. Differences were within normal variation |
| PostgreSQL with mutual TLS | 0.03 ms more per query |
| New certificates during a run | No errors |
| OpenBao restarted after a kill | Unsealed itself with a local key |
| Memory | 117 MB for OpenBao and 7 MB for nginx |

The real cost is setup: the unseal key file, one proxy per service and a renewal job. That supports keeping it opt-in until v1. We have not tested an OpenBao outage that lasts until certificates expire, or connections to SeaweedFS.

## Decision 4: running jobs (ADR-0010)

**Approved by Mauro on 25 December 2026: a small Python worker with its queue in PostgreSQL.**

Flushing, compaction, ingestion and dbt builds need something to start them, retry them and prevent double runs (DBT-4, OPS-3, SCA-4).

| | A. Small Python worker with its queue in PostgreSQL | B. Dagster inside the stack |
| --- | --- | --- |
| New services | One worker, using our own database | A web server, a daemon and a code server |
| Schedules, retries, history | A library such as Procrastinate (MIT) covers queueing, schedules and retries. We build the run pages in the console | Included, with a mature interface |
| Fit | Matches one server, 4 GB of idle memory and one login | A second interface, and its open-source version has no user accounts |
| Risk | We maintain more code | Heavier for small teams, and it overlaps with our console |

Every job also runs as a plain command, so teams that already use Dagster or Airflow can call those commands instead (DBT-5).

We then tested Procrastinate 3.12 with two workers:

- Each scheduled flush ran once, not twice: 21 ticks, 21 runs.
- We killed a worker during a build. The other worker noticed after 23 seconds and ran the build again. The library doesn't do this by itself, so we need our own short rescue job.
- Flush and compaction share one lock, so they never overlap. A killed flush can therefore delay the lake by about 30 seconds, which still fits the 60-second limit.

## Lineage: one graph from file to app

`openlineage-dbt` 1.56 produced correct events for our dbt project on DuckLake, including column-level lineage. It read `main.targets` and `main.target_history`, the tables the flush job writes, so the graph can continue into the app.

**One fix is needed.** It names the database `duckdb://:memory:` for every project, so two projects would be mixed up. All events therefore go through one endpoint in our API, which replaces that name with a fixed one per project and stores the event in PostgreSQL. Ingestion and the flush job send theirs to the same endpoint, one event per batch (LIN-2). An external tool such as Marquez can receive a copy.

## Backup and restore

We took a backup of PostgreSQL while 200 edits per second were arriving and restored it as a second server. The restored lake was 318 edits behind the app data. The first flush applied exactly those 318, and everything matched.

- **Copy the whole PostgreSQL server, not one database at a time.** App data, lake catalog and gateway data must come from the same moment.
- **Don't use SQL dumps for backups or upgrades.** The flush remembers its position as a PostgreSQL transaction number, and a new server starts counting again (730 against 173,500 in our test). It would wait without an error and flush nothing. The flush job must check for this at start and stop with a clear message.
- **Copy the lake files after PostgreSQL, with clean-up paused.** Lake files never change once written, so a later copy always contains what the catalog needs.

We tested the PostgreSQL part. The restored server read the original lake files, so copying those files still needs its own test.

## Parts and containers

| Container | Does | Keeps data? |
| --- | --- | --- |
| `proxy` | TLS, and the only one reachable from outside | No |
| `api` | HTTP API, login, web app files, lineage endpoint. Two or more copies possible | No |
| `worker` | Flush, compaction, ingestion, dbt, backups. Two copies are safe | No |
| `gateway` | quack-on-demand and its DuckDB nodes | No, its data is in PostgreSQL |
| `postgres` | App data, job queue, gateway data, lake catalog | **Yes** |
| `seaweedfs` | Lake files. Replaceable by any S3-compatible store | **Yes** |
| `openbao` | Certificates and secrets, only in the production profile | **Yes** |

- **`api` and `worker` share one Python image**, which helps the 2 GB limit on image size (EFF-2). DuckDB extensions are built in (OWN-1).
- **Node ports are open only on the private network**, because the DuckDB nodes listen on every address.
- **Each part gets its own PostgreSQL user** with access only to its own database. The spike used one superuser for everything.

## Roles and permissions

- **Our app is the source of truth** for users and roles (admin, editor, reader). The worker copies them to the gateway, where all three roles can only read. Editing goes through the API.
- **People log in to the app and create tokens for BI tools and DuckDB clients.** Passwords are never used in connection strings.
- **One test suite checks the same rules** through the API, SQL and MCP (IAM-3).
- quack-on-demand has its own MCP server, but it also exposes administration. Before using it for MCP-1 we must test that a reader's token cannot reach those tools.

## Kernels and the Rattle toolchain image

- A kernel is a small command-line program with a written contract. The worker runs it on each incoming file. It writes valid rows and quarantined rows as separate Parquet files.
- One source builds twice: with Rust for production, and with Rattle in CI. Both must agree on the same test files (KER-1).
- According to the project's README and two other builders, the Rattle bootstrap takes 2.5 to 6 hours and 32 GB of RAM. So we build it once on a rented server, publish it as a pinned image, and rebuild it only when we change the Rattle version.
- None of this has been tested in step 4. If the toolchain image fails, the Rust build still ships.

## Repository layout

```
rattleduck/
  packages/
    core/       config, lake access, flush, compaction, jobs (Python)
    api/        versioned writes, login, tokens, lineage (Python, FastAPI)
    cli/        the rduck command (Python)
  kernels/      validation kernels (Rattle and Rust)
  web/          console and shared components (TypeScript, React)
  template/     what `rduck new` copies: dbt project, example app, deployment
  bench/        generator, load tests, competitor runs
  docs/adr/     one file per decision
```

`core`, `api` and `cli` are published as packages. A generated project depends on them and contains only what a team would change, so an upgrade is mostly a version bump (DX-5).

React and TypeScript follow full-stack-fastapi-template, the model named in the vision doc.

## How the Must requirements are covered

| Group | Covered by | Evidence so far |
| --- | --- | --- |
| API-2 to API-7, API-9 to API-11 | Decision 1 | Tested |
| API-1, API-8 | FastAPI, and a per-table setting | Design only |
| SRV-1 to SRV-3, SCA-3 | Decision 2 | Tested, except with a BI tool |
| DBT-1, DBT-4 | dbt in the worker | Tested on three small models |
| DBT-2, DBT-3 | A second CI lane and public test projects | Design only |
| SCA-1, SCA-2, SCA-4 | Containers and worker above | Two flushes and two workers tested. Two API servers not yet |
| OPS-2, OPS-3 | Backup and compaction | Tested, except copying the lake files |
| LIN-1, LIN-2 | Lineage endpoint | dbt events tested. The rest is design only |
| SEC-1 to SEC-4 | OpenBao and proxies, local CA | Gateway and PostgreSQL connections tested. Secret rotation, SeaweedFS and local CA not yet |
| CON-1, CON-2 | Web console | Browser SQL tested. The rest is design only |
| IAM-1, IAM-3, IAM-4, IAM-6 | Roles and permissions above | Gateway table permissions tested. The rest is design only |
| ING, KER, GEN | Worker, kernels, generator | Design only |
| OWN, PRV, QUA, REG | Images, CI and step 5 | Step 5 sets the method |

Nothing we found makes a Must requirement impossible. The least tested parts are kernels, login and the generated project.

## First baseline

**Machine:** 4 virtual cores and 15 GB of RAM, with the load generator on the same machine. The reference server has 8 cores and 32 GB, with a separate load generator.

**Load:** 100 writes, 800 row reads, 80 grids and 20 dashboards per second for 5 minutes on the `r10` data.

| Measure | Provisional limit | Measured |
| --- | --- | --- |
| Writes, p95 and p99 | 200 ms and 500 ms | 6 ms and 12 ms |
| Grids, p95 | 300 ms | 7 ms |
| Dashboards, p95 | 1.5 s | 84 ms, with results cached for 10 seconds |
| Delay to the lake | 60 s | 10 s at most |
| Server errors | None | None in 300,000 requests |
| CPU, without the load generator | | 1.8 cores |
| Memory just after the run | 4 GB idle (EFF-1) | 2.2 GB, without a web app or proxy |

**Don't fix the performance limits yet.** The results leave a lot of room, but they flatter us:

- There was no TLS between services and no login check on each request.
- The test disk confirms a write in about 0.06 ms. Rented servers are often slower.
- Without the dashboard cache, a 20-second run through the gateway overloaded this machine: writes p99 reached 803 ms.
- The run lasted 5 minutes, not the 30 that P-2 requires.

I suggest fixing the limits after a 30-minute run on the real reference server.

## Still open

| Topic | Status |
| --- | --- |
| quack-on-demand 0.20.0 | Released on 27 December 2026 with both security fixes. The load runs on it (`bench/step4`). Rerun the other gateway tests before 0.3 |
| A real BI tool through the gateway | Not tested |
| Performance limits | Fix them after a 30-minute run on the reference server |
| Copying the lake files in a backup | Not tested |
| Rattle toolchain image | Not tested |

The test code is in `spikes/step4/` in the project files. It is throwaway code, not the start of the product.

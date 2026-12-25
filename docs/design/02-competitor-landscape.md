# RattleDuck competitor landscape

Dec 21, 2026 · @Mauro

## Summary

The gap RattleDuck aims at still exists, but it is narrower than the vision doc says. A self-hosted, multi-user DuckDB server is no longer a differentiator. None of the products reviewed documents the full combination: a dbt project, a DuckLake lake, a typed API, write-back apps, user auth and OpenLineage events in one Apache-2.0 template.

Five findings should change the plan:

1. **Self-hosted multi-user DuckDB is now common.** DuckDB 2.0 documents it [through Quack or DuckLake on PostgreSQL](https://duckdb.org/docs/2.0/connect/concurrency). [quack-on-demand](https://github.com/starlake-ai/quack-on-demand), [LakeHold](https://github.com/skuirrels/LakeHold), [Limnos](https://github.com/naaico-tech/limnos) and [DuckHaven](https://github.com/tamasmrtn/duckhaven) add access control on top.
2. **MotherDuck has write-back.** Since 23 October, Dives can [run Flights from buttons and forms](https://motherduck.com/docs/about-motherduck/release-notes/).
3. **Windmill is the closest complete product, and the vision doc doesn’t mention it.** It combines apps, scheduling, DuckLake, dbt runs and lineage, and it can be self-hosted. Its limits are an AGPL core, a capped free edition and [pipelines still in alpha](https://www.windmill.dev/docs/core_concepts/pipelines).
4. **`pip install dbt` now installs proprietary software.** The Apache-2.0 build of v2 is a separate distribution, [`dbt-oss`](https://docs.getdbt.com/docs/dbt-licensing), and the v2 DuckDB adapter still has gaps.
5. **Rattle’s own README says not to use it for deployment.** It also says the project is [not maintained and not accepting contributions](https://github.com/anthropics/rattle).

**Recommendation:** lead with write-back data apps on a lake you own, and treat the multi-user server as plumbing to reuse. Take proved kernels out of the headline.

## Comparison

Of the products you listed, only MotherDuck combines a multi-user lake with write-back, and it is not open source. The last six rows are products you did not list. “Not found” means the pages I read don’t mention it, which is weaker than proof that it is missing.

### What each one is

| Product | What it does | Licence | Self-hosting | Maturity and community |
| --- | --- | --- | --- | --- |
| [dbt-duckdb](https://pypi.org/project/dbt-duckdb/) (dbt 1.x) | SQL and Python models on DuckDB or DuckLake | Apache-2.0 | Yes, a Python package | Since 2020. 1.12.0 on 14 Dec 2026. [About 1.4k stars](https://duckdb.org/2026/09/22/dbt-fusion) |
| [dbt v2](https://docs.getdbt.com/docs/dbt-licensing) (Fusion engine) | Rust engine with a built-in DuckDB adapter | `dbt-oss`: Apache-2.0. `dbt`: proprietary | Yes, a single binary | GA on [14 Sep 2026](https://docs.getdbt.com/docs/dbt-versions). DuckDB [parity still being tracked](https://docs.getdbt.com/docs/local/connect-data-platform/duckdb-setup) |
| [SQLMesh](https://github.com/SQLMesh/sqlmesh) | Models with virtual environments and plan/apply | Apache-2.0 | Yes. [Postgres advised for state](https://sqlmesh.readthedocs.io/en/latest/integrations/engines/duckdb/) | Linux Foundation since Mar 2026. 0.237.0 on 11 Dec. 3.3k stars |
| [MotherDuck](https://motherduck.com/product/pricing/) | Managed DuckDB warehouse, data apps and pipelines | Proprietary service | No. [Compute in your AWS account](https://motherduck.com/docs/about-motherduck/bring-your-own-compute/) on Enterprise only | GA product. Free tier, then $250 a month plus usage |
| [Evidence](https://evidence.dev/blog/evidence-core) | Reports as code in SQL and Markdown | [MIT](https://github.com/evidence-dev/evidence) core, commercial Studio | [Docker image](https://docs.evidence.dev/self-host) with reduced features | Core rebuilt in Aug 2026. 7.1k stars. Studio Team [$2,500 a month](https://evidence.dev/pricing) |
| [Rill](https://github.com/rilldata/rill) | Metrics layer and dashboards on DuckDB or ClickHouse | Apache-2.0, plus a commercial cloud | Local tool. No server guide found | [0.93 on 30 Nov 2026](https://docs.rilldata.com/notes/0.93). 3.0k stars |
| [Dagster](https://github.com/dagster-io/dagster) + DuckDB | Asset orchestrator that runs dbt and Python | Apache-2.0, plus commercial Dagster+ | Yes | 1.13.35 on 18 Dec. 16.5k stars |
| [Airflow](https://airflow.apache.org/docs/apache-airflow/3.4.1/core-concepts/auth-manager/index.html) + DuckDB | General orchestrator. Runs dbt through Cosmos | Apache-2.0 | Yes | 3.4.1 on 11 Dec 2026 |
| [full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template) | Web app template: FastAPI, React, PostgreSQL | MIT | Yes, Docker Compose and Traefik | 46.2k stars |
| [Windmill](https://github.com/windmill-labs/windmill/blob/main/README.md) | Scripts, flows and apps, with DuckLake pipelines | AGPLv3, with proprietary code in the free images | Yes, Compose or Helm | 18.1k stars. Pipelines are in alpha |
| [quack-on-demand](https://github.com/starlake-ai/quack-on-demand) | SQL gateway over pools of DuckDB nodes | Apache-2.0 | Yes | 161 stars, 3,694 commits |
| [LakeHold](https://github.com/skuirrels/LakeHold) | Multi-tenant DuckLake with a web workbench | Apache-2.0 | Yes, Compose | 5 stars, 355 commits |
| [Limnos](https://github.com/naaico-tech/limnos) | DuckLake platform with a gateway and dbt runs | Apache-2.0 | Yes, Compose or Helm | Unreleased, 16 commits |
| [DuckHaven](https://github.com/tamasmrtn/duckhaven) | Governed Iceberg lakehouse on DuckDB | AGPL-3.0 | Yes, Compose | 3 stars, 748 commits |
| [GizmoSQL](https://docs.gizmosql.com/) | DuckDB server over Arrow Flight SQL | Apache-2.0 core, paid add-ons | Yes | 1.42.5 on 1 Dec. DuckDB 2 on an experimental channel |

### Features RattleDuck would compete on

| Product | Write-back from apps | Lineage | Auth and access rules | Performance claims and method |
| --- | --- | --- | --- | --- |
| dbt-duckdb | None, it only transforms | Model graph. OpenLineage through [`dbt-ol`](https://openlineage.io/docs/integrations/dbt/) | None | None found |
| dbt v2 | None | Model graph, plus [local column lineage](https://duckdb.org/2026/09/22/dbt-fusion) | None locally | “Fast builds”, no figures for DuckDB |
| SQLMesh | None | Column level | None found | [9x against dbt](https://tobikodata.com/blog/tobiko-dbt-benchmark-databricks). Vendor test on Databricks, extrapolated, code published |
| MotherDuck | [Yes, through Flights](https://motherduck.com/docs/key-tasks/dives/run-flights-from-dives/). Not in embedded Dives | None found | Roles, SSO, secure views for row rules | None checked |
| Evidence | None found | None found | Self-hosted: [one shared password](https://docs.evidence.dev/self-host/authentication). Studio: SSO and row rules | None found |
| Rill | None found in dashboards. [DuckLake write mode](https://docs.rilldata.com/developers/build/connectors/olap/ducklake) serves its models | None found | [Row and column policies](https://docs.rilldata.com/developers/build/metrics-view/security), documented for Rill Cloud | None checked |
| Dagster | None | Asset graph. OpenLineage through a [community plugin](https://dagster.io/docs/integrations/libraries/openlineage) | [Build your own](https://dagster.io/blog/when-to-move-from-dagster-oss-to-dagster) in open source | None checked |
| Airflow | None | Official OpenLineage provider | Default manager is for [development and testing](https://airflow.apache.org/docs/apache-airflow/3.4.0/core-concepts/auth-manager/simple/index.html) | None checked |
| full-stack-fastapi-template | Yes, to PostgreSQL | None | JWT login and password recovery | None |
| Windmill | Yes, to Postgres data tables and DuckLake | Asset graph. Column level [inferred for DuckDB](https://www.windmill.dev/docs/core_concepts/pipelines) | SSO and groups, [capped in the free edition](https://www.windmill.dev/pricing) | 13x against Airflow. Vendor test |
| quack-on-demand | SQL only, no app layer | None found | OIDC, tokens, table, row and column rules | None found |
| LakeHold | SQL and APIs, no app layer | Connector runs only | OIDC, three roles, no row rules | None published |
| Limnos | SQL only | None found | OIDC, schema and table grants | Small operational tests only |
| DuckHaven | None found | Column level, imports dbt lineage | OIDC, LDAP, table grants | None published |
| GizmoSQL | SQL only | None found | Password, JWT, mTLS. SSO is paid | None in the pages read |

Versions and dates come from PyPI or release notes on 21 December. Star counts come from cached GitHub pages captured between October and December, so treat them as approximate.

## Verdicts

The facts in each paragraph are sourced here or in the tables. The win and lose calls are my judgement.

### The products you listed

**dbt-duckdb: build on it, don’t compete with it.** It is a Python adapter that runs inside dbt Core 1.x and drives an in-process DuckDB. Version 1.12.0 (14 December) improved DuckLake incremental builds and added DuckDB 2.0 extension repositories. Its source has no Quack support, so running dbt against a live Quack server is work RattleDuck would have to do. RattleDuck wins on everything after `dbt build`: serving, apps, auth and lineage. It loses if the team only needs transformation.

**dbt v2: support it, but don’t depend on it yet.** Adapters are compiled into one Rust binary and reach DuckDB through an ADBC driver. That bundled driver [cannot load extensions](https://docs.getdbt.com/docs/local/connect-data-platform/duckdb-setup) unless a separate driver is installed. Python models, plugins and external materializations are [not documented for v2](https://datapace.ai/blog/dbt-v2-duckdb-adapter). [SQL comprehension and linting](https://docs.getdbt.com/blog/comparing-dbt-and-dbt-oss) come only with the proprietary build. RattleDuck wins by being fully open, and loses if v2’s proprietary features become what dbt users expect.

**SQLMesh: a strong tool that is not a direct threat.** It plans changes against stored state and gives each environment its own virtual views. It moved to the Linux Foundation in March 2026 after [Fivetran bought its maker](https://dagctl.io/blog/sqlmesh-is-not-going-anywhere/). Its current package still requires DuckDB below version 2. RattleDuck wins on dbt familiarity and the app layer. It loses on environments, change planning and column lineage, which SQLMesh does better than plain dbt.

**MotherDuck: the product to beat on experience.** Each user gets managed DuckDB compute, with DuckLake or native storage. Dives are the apps and Flights are the pipelines. Write-back starts a Flight run for every click and the Dive then refetches, so a typed API with direct writes could feel faster. That still needs measuring. RattleDuck wins on ownership, openness and embedded write-back. It loses on setup time, polish, support and row-level security, which MotherDuck already ships on paid plans.

**Evidence: a possible front end more than a rival.** Evidence Core now queries sources live from a server, where the older version built static sites. Self-hosting [leaves out SSO, access control, row rules and embedding](https://docs.evidence.dev/self-host). RattleDuck wins on per-user auth in the self-hosted version and on write-back. It loses on charts and reports, so it should not try to match them.

**Rill: a good dashboard tool with little overlap.** Metrics are defined in YAML over SQL models and queried live. Sharing, alerts and project access [belong to Rill Cloud](https://docs.rilldata.com/developers/deploy/cloud-vs-developer). RattleDuck wins on self-hosted multi-user access and write-back. It loses on interactive exploration and the metrics layer.

**Dagster + DuckDB: the main do-it-yourself alternative.** It models tables as assets and schedules them from a web server and daemon backed by a database. Its dbt v2 support reached [beta on 4 December](https://dagster.io/blog/dbt-v2-dagster-update). RattleDuck wins for a small team that needs scheduling but not a second platform. It loses once pipelines go far beyond dbt, so projects should be able to run under Dagster.

**Airflow + DuckDB: the safe choice in larger organisations.** Schedulers and workers run DAGs, and Cosmos turns a dbt project into tasks. It has the strongest official OpenLineage support of the orchestrators reviewed. RattleDuck wins on simplicity. It loses where Airflow is already in place, and there it should be easy to call from a DAG.

**full-stack-fastapi-template: the right model, with the hard part missing.** It has a FastAPI backend, a React frontend with a generated client, and PostgreSQL. It has no lake, models or lineage. RattleDuck wins by adding those. It loses on maturity and on transactional writes, where PostgreSQL is the better tool.

### Products to add to the list

**Windmill: the closest competitor overall.** Workers run scripts from a Postgres-backed queue. DuckLake tables, apps, schedules and [unmodified dbt projects](https://www.windmill.dev/docs/core_concepts/pipelines) share one asset graph. RattleDuck wins on licence, on a project that lives as ordinary code and on standard OpenLineage events. It loses on breadth, maturity and an existing community.

**quack-on-demand: the strongest multi-user layer, and a candidate to reuse.** A gateway parses each statement, applies table, row and column rules, then routes it to a DuckDB node. It is Apache-2.0. RattleDuck loses if it builds its own version of this, and wins by adding dbt, apps and lineage above it.

**LakeHold, Limnos and DuckHaven: small projects with nearly the same pitch.** All three are self-hosted lakehouses on DuckDB, and LakeHold calls itself a MotherDuck alternative. Limnos already runs dbt from an admin panel. DuckHaven targets small teams but uses Iceberg. None describes an application layer. Their communities are tiny, so the threat is a crowded message more than lost users.

**GizmoSQL: a server to benchmark against.** It exposes DuckDB over Arrow Flight SQL, which many tools can already use through ADBC and JDBC. RattleDuck wins on the full stack. It loses for teams that only want a remote SQL endpoint.

## Hypotheses from the vision doc

Of the 15 claims below, 6 are confirmed, 4 are killed and 5 are still open. Where a vision-doc row made two claims, I split it.

### Confirmed

| Claim | Evidence | What it still needs |
| --- | --- | --- |
| DuckLake supports several writers through a shared catalog | [DuckDB docs](https://duckdb.org/docs/2.0/connect/concurrency) describe concurrent read-writes through a PostgreSQL catalog. [Definite](https://www.definite.app/blog/duckdb-quack-ducklake-catalog) ran 8 writers and 2M rows without errors on a Quack-served catalog | Our own test with conflicting writes, not only separate key ranges |
| Evidence and Rill are mostly read-only | No app write-back found in [Evidence’s 2026 changelog](https://docs.evidence.dev/changelog) or Rill’s docs. Based on absence, so moderate confidence | Recheck before publishing the claim |
| The Wasm engine version lags the server | I ran both npm builds today. `latest` (1.33.1-dev57.0) reports v1.5.4. `next` (dev136) reports v2.0.1 | Pin a `next` build, or wait for it to become `latest` |
| Rattle bootstrap takes 4–6 h and 32 GiB of RAM | Two builders quote those README figures. One measured [5 h 13 min on 8 vCPUs](https://geekcoding101.com/posts/build-anthropic-rattle-from-source), the other [2 h 37 min on 32 vCPUs](https://computingforgeeks.com/anthropic-rattle-language-linux/) with a 48 GB peak | Nothing. Plan for a prebuilt toolchain image |
| Calling C through FFI cancels the proof for the whole binary | The [Rattle README](https://github.com/anthropics/rattle) says no theorem covers the resulting executable | Nothing. Kernels must stay separate programs |
| Vendors publish most performance claims themselves | [DuckLake 1.1](https://ducklake.select/2026/10/21/ducklake-11/), [Quack](https://duckdb.org/2026/05/12/quack-remote-protocol) and SQLMesh figures all come from their makers. Some do publish scripts | Don’t claim that nobody else is reproducible |

### Killed

| Claim | Why |
| --- | --- |
| Many users on DuckDB means one process per file, or MotherDuck | DuckDB 2.0 supports several writing processes through Quack. At least five self-hostable servers now exist |
| Write-back needs a separate app and database | [MotherDuck Dives](https://motherduck.com/docs/key-tasks/dives/run-flights-from-dives/) and Windmill both offer it inside the platform |
| Lineage stops at the edge of dbt | `dbt-ol`, Airflow and a Dagster plugin emit OpenLineage. Windmill draws one graph across scripts, tables and dbt |
| The new dbt engine’s DuckDB adapter is in beta | dbt’s docs now list DuckDB as [supported on v2.0+](https://docs.getdbt.com/docs/local/connect-data-platform/duckdb-setup) with no beta label. Feature gaps remain |

### Still open

| Claim | What we know | How to settle it |
| --- | --- | --- |
| Small teams will pick one integrated stack over glue code | Several new projects make the same bet, but their adoption is tiny | 5–8 interviews, then time-to-first-app tests |
| Quack is fast enough for app traffic | DuckDB’s test reached [5,434 inserts/s at 8 threads](https://duckdb.org/2026/05/12/quack-remote-protocol). An [independent localhost test](https://dev.to/alexgeorgiev17/duckdb-20s-quack-server-lets-ten-writers-share-one-file-for-under-2ms-a-query-1ged) peaked near 700/s at 5 clients and fell to about 350/s at 20. Neither reports p95 for mixed traffic | Workloads 3 and 4 below |
| End-to-end lineage, from source file through API to app, is a gap | I found no product that emits OpenLineage events for app writes. Support for dbt v2 [merged on 28 October](https://github.com/OpenLineage/OpenLineage/pull/5064) and was validated on Snowflake and Databricks, not DuckDB | Prototype it, then ask users if they want it |
| Proved kernels make incoming data more trustworthy in practice | No competitor offers this. No sign yet that users ask for it, and Rattle says not to deploy it | Compare with DuckDB’s CSV reader and dbt tests on malformed files |
| Small teams prefer self-hosting for cost and residency | I found no survey of data teams that answers this. MotherDuck offers [Frankfurt and Dublin](https://motherduck.com/docs/concepts/security-and-access/security/), so EU storage alone is not a reason to leave it | Interviews, plus a cost model against the $250 Business plan |

### Validated facts that need an update

- **dbt v2 is Apache-2.0 and GA.** This holds only for the open-source distribution. On PyPI, `dbt` 2.0.20 is marked proprietary and `dbt-oss` 2.0.15 is Apache-2.0. `dbt-core` still installs 1.12.8 by default, with 2.0 as a release candidate.
- **DuckDB-Wasm can speak Quack over HTTP.** The docs say so, but an [open bug report](https://github.com/duckdb/duckdb-wasm/issues/2305) shows attaching to a 2.0 server failing on dev114. I have not tested the newer build.
- **DuckLake maturity was “not checked yet”.** DuckLake [1.0 shipped in April 2026](https://duckdb.org/history/) as production-ready, and 1.1 shipped with DuckDB 2.0. For several users, the docs [recommend PostgreSQL](https://ducklake.select/docs/stable/duckdb/usage/choosing_a_catalog_database) as the catalog.

## Gaps, threats and positioning

### Threats the vision doc does not cover

1. **Amazon now owns the company behind DuckDB.** DuckLabs became an AWS subsidiary in September 2026. DuckDB, DuckLake and Quack [stay MIT-licensed under the DuckDB Foundation](https://duckdb.org/2026/08/26/ducklabs-to-join-aws). For an EU sovereignty headline, expect the question and prepare an answer.
2. **DuckDB is getting its own multi-node engine.** [DuckDB Scales](https://ducklabs.com/news/2026/12/01/duckdb-scales) is in preview in Amazon Athena, with an open-source release planned for the first half of 2027. This supports your non-goal of not building a distributed engine.
3. **DuckLake plans its own access control.** Roles, branching and a REST API are [top priorities for DuckLake 2.0](https://ducklake.select/roadmap), with no date. Table and row rules written now may be replaced later.
4. **MinIO’s community edition is gone.** The repository was [archived in April 2026](https://ttlab.hopto.org/blog/2026-07-17-minio-archived-garage-seaweedfs-ceph-rgw?lang=en). SeaweedFS and RustFS are Apache-2.0 replacements, and Garage is AGPLv3.
5. **Quack allows everything by default.** Any client with the token gets [full read and write SQL](https://duckdb.org/docs/2.0/quack/security). Roles need custom authorization hooks or a gateway in front.

### Gaps in the plan

- **PostgreSQL is missing from the stack.** Logins, app state and a multi-user DuckLake catalog all point to it. Including it also gives write-back a safe transactional store.
- **The dbt v2 decision needs a second look.** Extension loading, Python models and DuckLake all work today in dbt-duckdb on Core 1.12, which has [active support until July 2027](https://docs.getdbt.com/docs/dbt-versions).
- **Agents are now part of the category.** MotherDuck, Evidence, LakeHold and quack-on-demand all ship MCP servers or built-in agents. An OpenAPI-first template could add MCP cheaply.

### Recommended positioning changes

| Today | Change to | Why |
| --- | --- | --- |
| “The full-stack lakehouse framework for DuckDB” | “Data apps that write back, on a lakehouse you own” | Several projects already claim the lakehouse. None of those leads with apps |
| Self-hosted alternative to MotherDuck | Keep, but argue ownership of every component, including the control plane | Even MotherDuck’s customer-account option [keeps sign-in and operations](https://motherduck.com/docs/about-motherduck/bring-your-own-compute/) with MotherDuck |
| “EU sovereignty” as data residency | EU-operable from end to end, with no required vendor service | MotherDuck already stores data in the EU |
| Compared with Evidence and Rill, it writes back | Compare with Windmill and MotherDuck Dives on typed APIs, ordinary code and licence | Those are the products that write back |
| Proved ingestion as a differentiator | Keep Rattle as the kernel standard, but don’t lead with it | Rattle’s README rules out deployment use |
| Performance is measured | Keep, and publish competitors’ tuned settings too | It is credible only if rivals can check it |

### Decisions taken

1. **Reuse or build the multi-user layer?** Decided on 22 December 2026: test quack-on-demand in step 4 before writing a gateway.
2. **Which dbt runs by default in v1?** Decided on 21 December 2026: dbt-duckdb on Core 1.12, with `dbt-oss` as a second lane in CI. This replaces the earlier choice of v2 as the engine.
3. **Does Rattle stay the standard for kernels?** Decided on 22 December 2026: yes. ADR-0003 stands, with Rust as the exit if Rattle fails. The README warns against deployment, so production ships the Rust build until Rattle is deployable.

## Benchmark candidates

Benchmark by layer, because no single competitor covers the whole stack. This is input to step 5, and every size and threshold is a proposal.

### Systems

| Layer | Compare against | Role |
| --- | --- | --- |
| Query engine | Plain in-process DuckDB 2.0.x | The floor. Shows the overhead RattleDuck adds |
| Transformation | dbt-duckdb on Core 1.12, `dbt-oss` v2, SQLMesh | SQLMesh must run on DuckDB 1.5, so report it separately |
| Serving | Bare Quack, quack-on-demand, GizmoSQL | Same DuckDB version wherever possible |
| App writes | full-stack-fastapi-template on PostgreSQL, Windmill | PostgreSQL is the honest upper bound for small writes |
| Whole stack | Dagster + dbt-duckdb + Evidence, wired by hand | The “glue code” baseline from the vision doc |
| Managed reference | MotherDuck | Check its terms on publishing benchmarks first |

### Workloads

1. **Analytical queries:** TPC-H at scale factors 10 and 100, on Parquet over S3-compatible storage, cold and warm.
2. **dbt builds:** a full build, an incremental build and a no-change build of one public project. TPC-DI is an option, since SQLMesh’s maker published models for it.
3. **Concurrent reads:** dashboard queries from 1, 8, 32 and 64 clients. Report p50, p95 and p99 latency.
4. **Mixed app traffic:** 90% reads and 10% single-row writes, from 1 to 500 writes per second. This covers the vision doc’s stated write range.
5. **Conflicting writers:** 2, 8 and 16 processes updating the same rows, with a PostgreSQL catalog and then a Quack-served one. Count retries and errors.
6. **Small-file growth:** a day of micro-batches, then query time before and after compaction.
7. **Ingestion checks:** valid and malformed CSV files through the Rust kernel, the Rattle kernel and DuckDB’s reader. Measure speed and bad rows missed.
8. **Browser start-up:** time to first query for DuckDB-Wasm, on a snapshot and over Quack if it connects.
9. **Time to first app:** minutes and manual steps from an empty VM to a logged-in app that writes one row.

Workloads 4, 5 and 9 matter most, because they test the parts of the pitch nobody else measures in public, as far as I found.

### Rules for credible results

- Pin every version, and publish hardware, configuration, scripts and raw timings.
- Run at least five times, and report the median and the spread.
- Show default and tuned settings, and invite competitors to correct theirs.
- Publish the workloads RattleDuck loses.

## Method and limits

I read docs, release notes, repositories and pricing pages on 21 December 2026, and checked package versions on PyPI and npm. Some claims rest on weaker evidence:

- **Only one thing was tested by running it:** the engine version in the two DuckDB-Wasm builds. Quack and DuckLake could not run here, because this environment blocks DuckDB’s extension server.
- **Several GitHub pages were cached copies**, some from October. Small projects may have moved on since.
- **Four points rest on secondary sources:** the MinIO timeline, the gaps in dbt v2’s DuckDB adapter, SQLMesh’s ownership history and the Rattle README’s build figures. The first and last were consistent across more than one source.
- **Performance figures are quoted, not reproduced.** Most come from the vendor being measured.
- **Community size is approximate.** I could not get download counts, so it relies on GitHub stars.
- **Demand is untested.** Nothing here shows that small teams want this product. Interviews are the cheapest way to find out.

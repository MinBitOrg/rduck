# RattleDuck: quality and benchmark plan (v0.2, starting point)

25 December 2026 · Mauro

*Step 5 of the kickoff. Builds on [03-requirements.md](03-requirements.md) (v1.0) and [04-architecture.md](04-architecture.md) (v1.0). It sets how we test, how we measure, and what blocks a release. Step 6, Roadmap, decides which release each part lands in.*

**Status:** Mauro accepted this on 25 December 2026 as good enough to continue. It does not yet fully match the quality level he wants, so we raise it step by step. Which parts fall short is still to be named. Decisions 2, 3 and 4 are used as recommended until he changes them. Decision 1 is taken: **the reference run waits for the first release**, so the performance limits stay provisional until then. No spending is approved, and decision 5 is still open.

## Summary

- **Three levels of checks.** Every change gets fast tests, every night gets fault tests and benchmarks, and every release must pass the gates that apply to it.
- **The 10% regression rule needs three additions to work.** We need a separate test for throughput, a minimum difference in milliseconds, and old and new versions measured side by side.
- **The load generator must send requests on a fixed schedule.** In our test, a server that froze for 2 seconds looked fine (p99 of 4 ms) with the more common method. The right method showed 1.8 seconds.
- **The step 4 dashboard cache halved the work but didn't hide slow queries.** I recommend allowing it in the gates, plus one gate with the cache off.
- **The reference run costs about €2 in server time.** Mauro decided on 25 December 2026 to do it with the first release, not now.

## Decisions for you

| # | Question | Recommendation |
| --- | --- | --- |
| 1 | May we rent two servers for one day of measurements? | **Decided 25 December 2026: wait for the first release** (I had recommended renting once, up to €10) |
| 2 | Does the dashboard cache count in the performance gates? | Yes, as shipped, plus a gate with the cache off for 25 users |
| 3 | How exactly does the 10% rule block a release? | More than 10% **and** at least 5 ms worse, with old and new measured side by side |
| 4 | Which load generator? | k6 |
| 5 | Where do nightly benchmarks run? | On rented servers, about €22 a month before VAT, starting with the first release |

Each one becomes a short ADR once it is final. The plan is reviewed again at every release, and gates can be added or tightened there.

## Decision 1: the reference run

Step 4 ran on 4 virtual cores for 5 minutes, with the load generator on the same machine. The limits stay provisional until we repeat it properly.

| | A. Rent two servers once | B. Your own hardware | C. Wait for the first release |
| --- | --- | --- | --- |
| Cost | About €2, with a limit of €10 | None | None now |
| Result | Limits fixed on the server type we publish | Only useful if it is close to 8 cores and 32 GB, and others can't rent the same machine | Limits stay provisional while we build |
| Your work | A Hetzner account and one command | Two Linux machines on a wired network | None |

**Decided by Mauro on 25 December 2026: C, wait for the first release.** The recommendation was A. The rest of this section is the plan for that later run, whose cost still needs approval. The choice of server also settles where all later results come from.

| Role | Server | Price per hour, Germany, before VAT |
| --- | --- | --- |
| RattleDuck | Hetzner CCX33: 8 dedicated vCPU, 32 GB, 240 GB NVMe | [€0.222](https://costgoat.com/pricing/hetzner) |
| Load generator | Hetzner CCX23: 4 dedicated vCPU, 16 GB | [€0.138](https://costgoat.com/pricing/hetzner) |

Together that is about €0.36 an hour, so six hours cost about €2.20. The prices come from a comparison site dated 1 December, so check them when you order. Hetzner [bills until a server is deleted](https://docs.hetzner.com/cloud/billing/faq/), even when it is switched off, so the script deletes both at the end. The 8 vCPU are [4 physical cores](https://sparecores.com/server/hcloud/ccx33).

**What we run in that day:**

1. The P-2 load for 30 minutes, on the step 4 test code with TLS and a login check added.
2. The P-3 conflict test with 2, 8 and 16 writers.
3. The 25-user load with the dashboard cache off.
4. The same short benchmark ten times without changing anything. This shows how much results vary on their own.
5. The disk's time to confirm a write. It was 0.06 ms on the test machine, which rented servers may not match.

**How the limits are then fixed.** A provisional limit becomes final if the result is at most half of it. Otherwise we look at the cause and decide openly. We don't lower the limits to match good results: they describe what users need, and the regression rule already catches slowdowns.

This run uses throwaway code, so it shows the limits are realistic. The product itself must still pass each gate.

## Decision 2: the dashboard cache

In step 4, each dashboard result was reused for 10 seconds. I calculated what that did to the load:

| | Value |
| --- | --- |
| Dashboards requested | 20 per second |
| Dashboards that really queried the lake | About 8.7 per second (43%) |
| Dashboards that 25 users can request at most | 2.5 per second |

Two things follow. The p95 of 84 ms was real, because far more than 5% of requests queried the lake. The capacity was flattered, because more than half the work was skipped.

| | A. Cache on, plus a gate with it off | B. Cache off everywhere | C. Cache on, no conditions |
| --- | --- | --- | --- |
| Measures | What users get, and the real cost of a query | The worst case only | What users get |
| Risk | One more run | P-2 may fail. Without the cache, the 4-core machine was overloaded in 20 seconds | A slow query can hide behind the cache |

**Recommendation: A**, with these rules:

- P-1 must also pass with the cache off, at 25 users.
- P-2 runs with the cache as shipped. We publish the share of dashboards that queried the lake, and a P-2 run with the cache off, without a gate.
- The cache key includes the user's permissions, so nobody sees another person's results.
- The cache is off in every comparison of query speed with a competitor.

## Decision 3: the regression rule

REG-1 blocks a release when p95 or throughput is more than 10% worse. Working through it showed three problems.

**1. P-2 cannot show a throughput loss.** It always sends 1,000 requests per second, so its throughput is 1,000 until the system breaks. Throughput needs its own test: raise the load in steps and record the highest one that still meets the limits. P-3 measures throughput directly, because its writers go as fast as they can.

**2. 10% of a very small number is noise.** Writes had a p95 of 6 ms, so 0.6 ms would block a release. I propose that a slowdown must also be at least 5 ms.

**3. Natural variation can trigger it.** I simulated the rule with five runs of each version and eight measures. "Variation" is the normal spread between identical runs.

| Variation between runs | Chance that an unchanged release is blocked | Chance that a real 20% slowdown is caught, per measure |
| --- | --- | --- |
| 3% | Under 1% | Over 99% |
| 5% | 5% | 99% |
| 8% | 37% | 93% |
| 10% | 58% | 88% |

So 10% works if the variation is 5% or less. We don't know ours yet, and the reference run measures it.

**Recommended procedure:**

- Run the previous and the new release **on the same rented server, taking turns**, five times each. [Research on cloud benchmarks](https://research.spec.org/icpe_proceedings/2020/proceedings/p100.pdf) found that running both versions at the same moment is far more accurate than separate runs. Our load needs the whole server, so taking turns is the closest we can get.
- Each run is a 2-minute warm-up and 6 measured minutes, then one minute for each P-3 writer count.
- Compare the medians. If the rule blocks, run five more of each and judge all ten. We never pick the better set.
- Judge dashboards on the P-2 traffic. 25 users produce so few dashboards in 6 minutes that chance alone moves the p95 by about 8%.
- An intended slowdown, such as a security fix, can pass only with your written reason in the release notes.
- If variation turns out above 5%, we add runs first and raise the threshold only if that fails.

## Decision 4: the load generator

I tested the method today against a small server that freezes for 2 seconds every 20 seconds. Each row saw the same freezes.

| Method | Reported p99 | Reported problem |
| --- | --- | --- |
| k6, fixed number of users who wait for each answer | 4 ms | None |
| k6, fixed schedule, enough virtual users | 1,800 ms | None needed, the p99 shows it |
| k6, fixed schedule, too few virtual users | 4 ms | 3,906 requests never sent |
| Our step 4 load program, fixed schedule | 1,795 ms | None needed, the p99 shows it |

**Rule:** P-1, P-2 and the capacity test use a fixed schedule, and any [dropped request](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/dropped-iterations/) makes a run invalid. P-3 has no schedule by design, so its latency describes conflicts only.

| | A. k6 | B. Our own Go program |
| --- | --- | --- |
| Trust | Widely known, so others can check our scripts | Readers must check our code first |
| Fit | Handles row versions and mixed traffic in JavaScript | Does exactly what we need |
| Cost | About 0.4 cores and 0.7 GB at 1,000 requests per second | Lighter, but ours to maintain |
| Licence | AGPL-3.0. It is a test tool and is not part of a RattleDuck install | Ours |

**Recommendation: A.** A separate Python checker compares PostgreSQL, the history and the lake after every run, because a load generator can't prove that nothing was lost.

## Decision 5: nightly benchmarks

| | A. Rented servers | B. GitHub's free runners |
| --- | --- | --- |
| Machine | The reference server | [4 vCPU, 16 GB of RAM and 14 GB of disk](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), shared with the load generator |
| Cost | About 2 hours a night: €0.72, or €22 a month before VAT | Free for public repositories |
| Value | Comparable with release runs | Catches large slowdowns only |

**Recommendation: A**, from the first release that has a gate. Until then nothing is worth trending. Nightly results warn but don't block, and a night without new commits is skipped. If €22 is too much, the fallback is B every night and A once a week, about €3 a month. That changes REG-2, so it would be your call.

## What runs when

| Level | When | Contents | Target time |
| --- | --- | --- | --- |
| 1. Change | Every pull request | Lint, types, unit and property tests, contract tests, permission tests, scans, one end-to-end run on `dev` data with two API nodes | 15 minutes |
| 2. Night | Every night with new commits | Fault tests, dbt lanes, upgrade test, generated project from scratch, both kernel builds, five benchmark runs | 3 hours |
| 3. Release | Every 2–3 weeks | Gates, regression comparison, capacity, TPC-H, restore test, manual checks | 1 day, mostly unattended |

Target times are proposals. If level 1 grows past 15 minutes, tests move to level 2 rather than being dropped.

**A failing test is fixed or removed with a reason, never just repeated until it passes.** A test that sometimes fails gets an issue the same day and blocks the next release until it is resolved.

## Code quality gates

| Check | Tool (proposed) | Blocks |
| --- | --- | --- |
| Python lint and format | Ruff | Change |
| Python types | mypy, strict on core packages | Change |
| TypeScript | `tsc` strict, ESLint | Change |
| Rust kernels | `clippy`, `rustfmt` | Change |
| SQL and dbt | `dbt parse`, plus dbt tests on the example project | Change |
| Coverage of at least 85% of lines (QUA-4) | coverage.py, on `core`, `api` and `cli` | Change |
| Known vulnerabilities (QUA-3) | OSV-Scanner for packages, Trivy for images | Change and release |
| Licences (QUA-6) | Trivy, against an approved list in the repository | Change |
| Secrets (DX-3) | Gitleaks | Change |

- **The generated project gets the same lint and type checks** as our own code (QUA-5).
- **85% is a floor, not proof.** The write path also gets property tests: random sequences of saves, retries, conflicts and crashes, checked against the rules below.
- **An unfixable vulnerability** can be waived for 30 days with a written reason. Otherwise one upstream delay would stop every release.

## Rules that must always hold

The checker tests these after every load, fault and upgrade run. Any violation blocks a release, however fast it was.

1. The number of accepted writes equals the number of version increases.
2. Replaying the history gives the current value of every row.
3. Every `412` response has one stored conflict, and every stored conflict has one response.
4. After the last flush, the lake equals PostgreSQL. No edit is missing or applied twice.
5. A multi-cell save is either complete or absent.
6. No request changes another store's targets, whatever its route.
7. Every bad row planted by the generator is in quarantine with a reason.

A client that times out may not know its result. It repeats the write with the same idempotency key before the check, so rules 1 and 3 can be exact.

## Fault tests

| Fault, under P-2 load | Must hold | Tested in step 4? |
| --- | --- | --- |
| Kill the API, worker, PostgreSQL or storage | Rules 1–5 | Yes, except the worker in the full stack |
| Kill a DuckDB node or the gateway | New queries succeed after recovery | Node only |
| Two workers, two flushes, two API nodes | Rules 1–5 | Except two API nodes |
| Kill a dbt build | No half-written table visible | Yes |
| Disk full on PostgreSQL or storage | Clear errors, and no accepted write lost | No |
| Restore a full backup, including lake files | Rules 2 and 4 | PostgreSQL only |
| Restore from an SQL dump | The flush refuses to start, with a clear message | The silent stop was seen. The refusal isn't built yet |
| Stop OpenBao, rotate secrets | Services keep running | Partly |

## Performance gates and runs

| Run | Load | Passes when |
| --- | --- | --- |
| P-1 | 25 users while P-2 runs | Limits in the requirements |
| P-1, cache off | 25 users alone | The same limits |
| P-2 | 100 writes, 800 row reads, 80 grids and 20 dashboards per second for 30 minutes | Limits in the requirements, every 5-minute window within them, and no dropped requests |
| P-3 | 2, 8 and 16 writers on the same rows | Rules 1 to 3, and the p95 limit |
| P-4, P-5 | Someone follows the public guide with a stopwatch | Minutes and manual steps |
| Capacity (S-2) | 250 and 500 writes per second, then upwards | Published. Feeds the throughput part of REG-1 |
| Users (S-1) | 250, 1,000 and 5,000 users | Published. 250 becomes a v1 gate on several nodes |

- **P-2 checks every 5-minute window** because one step 4 run slowed down steadily as small files built up. An average over 30 minutes can hide that.
- **5,000 users send only 500 requests per second,** half the P-2 rate. They are hard only if many open dashboards, so S-1 must publish its mix of pages.
- **P-4 and P-5 can't be fully automated.** A script times the machine's part every night. At release, a person follows the guide. You know the product too well to be a fair tester, so someone else should do it at least once before we publish the number.

## Workloads and competitors

| # | Workload | Compared with | When |
| --- | --- | --- | --- |
| 1 | Queries derived from TPC-H, SF10, cold and warm | Plain DuckDB on the same files | Every release |
| 2 | dbt full, incremental and unchanged builds | dbt-oss v2. SQLMesh separately, because it needs an older DuckDB | Twice a year |
| 3 | 1, 8, 32 and 64 dashboard clients | Bare Quack, GizmoSQL | Twice a year |
| 4 | Mixed app traffic | full-stack-fastapi-template on PostgreSQL, Windmill | Ours every release, others twice a year |
| 5 | Conflicting writers | The same two | As above |
| 6 | A day of small flushes | Ourselves, before and after compaction | Every release |
| 7 | Valid and malformed CSV files | DuckDB's CSV reader | When the kernel ships |
| 8 | First query in the browser | Ourselves | When the console ships |
| 9 | Time to first app | Windmill, and Dagster + dbt-duckdb + Evidence by hand | First public comparison, then yearly |

**First public comparison: workloads 4, 5 and 9 against full-stack-fastapi-template and Windmill.** These test the main promise. We should expect the PostgreSQL template to win on plain write speed, because it does less work, and we publish that.

Products differ in what they do on a stale write. Workload 5 therefore reports lost updates next to speed, so a fast product that loses edits is visible.

**Rules for a fair comparison:**

- The same server, data, durability and number of runs. Default and tuned settings are both shown.
- Each maintainer gets our scripts and two weeks to correct the setup before we publish.
- We publish raw timings, versions, settings and the workloads we lose.
- Workload 1 is labelled "derived from TPC-H" and never compared with official TPC results. DuckDB says its generator has [small differences](https://duckdb.org/docs/2.0/core_extensions/tpch) from the specification.

**Terms:**

- **MotherDuck** [allows published benchmarks](https://motherduck.com/terms-of-service/) if we include everything needed to repeat them and send it to MotherDuck. In return it may benchmark us. It costs money and runs on other hardware, so I would leave it out of the first comparison.
- **Windmill:** I found no benchmark clause in its [licence file](https://raw.githubusercontent.com/windmill-labs/windmill/HEAD/LICENSE). I could not read its terms page, so check that before publishing.
- **TPC:** I could not open the text of its fair-use rules. Check the wording above against them before publishing.

## Publishing results

Each run writes one JSON file with the commit, versions, server type, settings, raw latency distribution, cache share and checker result. The files live in the repository, and a static page shows the trend. Invalid runs stay visible and marked, so nobody can suspect we hid them.

The page also shows EFF-1 to EFF-4: idle memory, image size, cold start and cost per run.

## How every requirement is checked

QUA-1 asks for an automated or named manual check for every Must. Shoulds and Coulds use the check in the requirements when they are built.

| Requirements | Check | Level |
| --- | --- | --- |
| DX-1, SEC-3 | New project started from scratch. Linux automated, **macOS manual** | Night, release |
| DX-2, DX-3, DX-4 | Plain `dbt build`, secret scan, guide run as a test | Change, night |
| DX-5 | Upgrade from the previous release, then all seven rules | Night |
| GEN-1 to GEN-3 | Checksums, planted-row counts, conflict counts | Change |
| ING-1, ING-3, KER-1 | Repeat load, rule 7, both kernels on the same files | Change, night |
| KER-2 | **Manual:** the release text never calls the Rust build proved | Release |
| DBT-1, DBT-2, DBT-4 | Both dbt lanes, interrupted build | Night |
| DBT-3 (v1) | Three public projects, unchanged | Release |
| API-1 to API-9 | Contract and property tests, regenerated client | Change |
| API-10, API-11 | Lake delay in P-2, fault tests | Night, release |
| SRV-1 | DuckDB client automated. **One BI tool manual** until it can be scripted | Night, release |
| SRV-2, SRV-3, IAM-1, IAM-3, IAM-4, IAM-6 | One permission suite through API, SQL and MCP, plus a port scan | Change |
| IAM-2, SEC-1, SEC-2, SEC-4 (v1) | Keycloak and Authentik, certificate, rotation and outage tests | Night once built |
| CON-1, CON-2 | Browser tests with Playwright | Change |
| LIN-1, LIN-2 | OpenLineage schema check, event count in P-2 | Change, night |
| OPS-1, OPS-2, OPS-3 | Health check, restore test, workload 6 | Night, release |
| SCA-1 to SCA-4 | Two API nodes, deleted containers, killed node, doubled jobs | Change, night |
| SCA-5, SCA-6 (v1) | Same project on several servers, 250 users | Release |
| OWN-1, OWN-2 | Whole stack started with outbound traffic blocked. Any attempt fails the test | Night |
| OWN-3, OWN-4, PRV-1 | Licence list, export and re-import, erase a person and replay the history | Night, release |
| REG-1 to REG-3 | Decisions 3 and 5 | Night, release |
| QUA-1 to QUA-6 | Checks above. QUA-1 through a script that fails if a Must has no test linked to it | Change, release |

IAM-5 (row rules on lake tables) is out of scope until multi-node.

**Why macOS is manual:** GitHub's Apple-silicon runners [don't support nested virtualization](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), so the container stack can't be expected to run there. The CLI's own tests can.

## What to build first

All of this at once would use up several releases. Before the first release we need only:

1. The level 1 checks and code quality gates. They are cheap at the start and expensive to add later.
2. The generator, the seven-rule checker and the P-2 and P-3 loads, for whichever parts that release contains.
3. Kill tests for the API, worker and PostgreSQL.
4. The script that rents a server, runs, saves results and deletes it.

The trend page, competitor runs and browser tests follow with the features they measure.

## Risks and what is not checked

| Risk or gap | What we do |
| --- | --- |
| Variation on the rented servers is unknown | Measured in the reference run, with the first release. Until then the 10% rule is unproven |
| Hetzner changes prices or processors | Every result records both. A change of processor starts a new trend line |
| quack-on-demand 0.19.1 | Its release notes were [merged today](https://github.com/starlake-ai/qod/pull/548), but I could not confirm a release. Rerun the gateway tests when it is out |
| The Rattle toolchain image is untested | Until it exists, KER-1's comparison can't run, so the kernel requirement stays open |
| Tools in the code quality table | Chosen from general knowledge, not tested together here |

The regression table is a simulation that assumes normally distributed variation. The load-generator table is one 45-second run of each method, on one machine.

# RattleDuck: roadmap (v1.0, approved)

25 December 2026 · Mauro

*Step 6 of the kickoff, and the last one before development. Builds on [03-requirements.md](03-requirements.md) (v1.0), [04-architecture.md](04-architecture.md) (v1.0) and [05-quality-and-benchmarks.md](05-quality-and-benchmarks.md) (v0.2). It assigns every requirement to a release and raises the quality bar with each one.*

## Summary

- **Eight releases, 0.1 to 0.8, cover every Must for 0.x.** Three more add the v1 Musts: single sign-on, OpenBao and several nodes. Two stable releases then lead to v1.
- **0.1 saves a target safely.** You create a project, log in, edit a target in a grid, and nobody's edit is lost. Sending targets to the lake follows in 0.2.
- **0.4 is the first release meant for real data on a server.** 0.1 to 0.3 are previews for local use, because backup and TLS arrive in 0.4.
- **Every release adds checks that never switch off again.** Some go further than the step 5 plan, since you want a higher bar than it sets.
- **At your pace, 0.8 is about 18–25 weeks after we start, and v1 is at least 28–40 weeks.** This is a size check and not a promise. v1 still has no date.

## Decision: what is in 0.1

**Decided by Mauro on 25 December 2026: option A, save targets in the app, with the lake in 0.2.**

The requirements say the first release should be the narrowest path that saves a target. Even that is larger than a normal release.

| | A. Save targets in the app, lake in 0.2 | B. Also send targets to the lake in 0.1 |
| --- | --- | --- |
| What 0.1 shows | Safe editing next to actuals that come from the lake | The full promise: apps that write back to the lake |
| Feature work (my estimate) | About 48 hours, or 4 weeks | About 66 hours, or 5 to 6 weeks |
| Gates | P-3 and P-4 | P-2, P-3 and P-4 |
| Risk | The first release doesn't show the tagline yet | The first feedback comes later, and more can go wrong at once |

**Why A:** it gives you something that works sooner. It also puts the whole flush, with its fault tests and the hardest gate, in a release of its own.

## The releases

"Hours" are feature hours, and they are my estimates, not measurements. You have about 12 a week, so a 2–3 week release holds 24–36. The other half of your time goes to tests, benchmarks and docs. After 0.1 we compare estimates with reality and resize the rest.

| Release | What a user can do | Hours | New gates |
| --- | --- | --- | --- |
| **0.1** Save a target | Create a project and edit targets without losing an edit | 48 | P-3, P-4 |
| **0.2** Reach the lake | Find saved targets in the lake within 60 seconds, and save several cells at once | 34 | P-2 without dashboards |
| **0.3** Compare and query | Open a dashboard, and connect a BI tool or DuckDB client | 32 | P-1, full P-2 |
| **0.4** Run it on a server | Deploy with TLS, back up and restore | 32 | P-5 |
| **0.5** Load your own files | Load CSV and Parquet safely, with bad rows set aside | 31 | |
| **0.6** Build your own app | Add a table and an app by following a guide | 31 | |
| **0.7** See where data comes from | Browse tables, models, runs and lineage | 34 | |
| **0.8** Explore | Run SQL in the browser and connect an AI agent | 16, plus 24 for Shoulds | |
| **0.9** Fit your organisation | Use single sign-on and bring an existing dbt project | 24, plus 12 for Shoulds | |
| **0.10** Harden | Run with OpenBao certificates and secrets | 30 | |
| **0.11** Scale out | Run on several nodes | 26 | SCA-6, 250 users |
| **0.12, 0.13** Settle | Upgrade without breaking changes | Fixes only | |
| **1.0** | Rely on it | | All v1 conditions |

### 0.1 Save a target

- `rduck new` creates the project, and one more command starts it with PostgreSQL and SeaweedFS.
- The generator fills the lake with sales. One dbt model totals them, and the actuals are copied to PostgreSQL for the grid.
- One editable table has row versions, history, stored conflicts and idempotency keys.
- Email and password login. Managers can edit only their own store.
- A grid shows targets beside actuals. On a conflict, the user sees both values and chooses.
- **Not included:** the flush to the lake, dashboards, the gateway and TLS between services. Password reset is done by an admin until 0.4.

**The reference run happens here**, as you decided on 25 December. It takes one day on two rented servers and uses the step 4 test code with TLS and login added, because the product has no flush or dashboards yet. It also measures how much results vary between identical runs. We then fix the performance limits with you. The same day runs 0.1 itself through P-3 and the first published scale runs.

### 0.2 Reach the lake

- The worker flushes edits every few seconds, compacts files, and runs dbt builds on a schedule or on demand.
- Saving several cells is all or nothing.
- Projects upgrade from 0.1 with written steps, and data migrates automatically.

**One gate starts in two parts.** P-2 includes 20 dashboards per second, which need the gateway from 0.3. In 0.2 it runs with the other 980 requests per second and the same limits. In 0.3 we run it both ways, so the 0.2 comparison stays fair.

### 0.3 Compare and query

- quack-on-demand goes in front of the DuckDB nodes, with our roles copied to it.
- The dashboard compares targets with actuals.
- Users create tokens for BI tools and DuckDB clients. We test one real BI tool, which step 4 did not.

**This release waits for quack-on-demand 0.19.1.** On 25 December only a test build of it (`0.19.1-SNAPSHOT`) was available. No earlier release needs the gateway. If 0.19.1 is late, 0.3 and 0.4 swap places.

### 0.4 Run it on a server

- One guide takes an empty Linux server to a working login with TLS. Local development gets its own certificates.
- One command backs up PostgreSQL and the lake files together, and one restores them. Copying lake files is still untested.
- Metrics, logs and health checks, password reset by email, and no need for outbound internet.

**From here we look for a first outside team.** v1 needs one using real data, and finding one can take longer than any feature. It also tests demand, our weakest assumption.

### 0.5 Load your own files

- CSV and Parquet loading that never duplicates a file. Bad rows go to quarantine with a reason.
- The validation kernel, from one source built as Rust and as Rattle. Production ships the Rust build.

**The Rattle toolchain image is the main risk.** Its bootstrap needs 32 GB of RAM and 2.5–6 hours, so it needs a rented server. If it fails, the Rust build still ships and KER-1 stays open, visibly.

### 0.6 Build your own app

- A guide for adding a second table and app, run as a test. Last-write-wins can be switched on for a table.
- The dbt conformance suite runs on dbt Core 1.12 and, as a second lane, on `dbt-oss` v2.
- We prepare the first public comparison, against full-stack-fastapi-template and Windmill. Their maintainers get two weeks to respond, and we publish with 0.7.

### 0.7 See where data comes from

- OpenLineage events from ingestion, dbt and the flush, joined in one graph.
- The console shows tables, models, runs and that graph.

### 0.8 Explore

- SQL in the browser on data the user may read, and export of everything in open formats.
- **Shoulds, cut first if time is short:** read-only MCP, the history and conflict view, HTTP and database connectors, and retention settings.
- **Could:** live queries from the browser over Quack (CON-4). It worked in step 4, so we add it if it stays cheap.

**All 0.x Musts are met here.** That is a good moment to look at the whole plan again.

### 0.9 to 1.0

- **0.9** adds OIDC, tested with Keycloak and Authentik, and imports three public dbt projects unchanged. Remote MCP and a Dagster or Airflow example are Shoulds.
- **0.10** makes the OpenBao profile complete: certificates, secrets, rotation, restart and outage.
- **0.11** runs the same project on several servers. Two API nodes and two DuckDB nodes must serve 250 users.
- **0.12 and 0.13** change no API or project layout. v1 requires two stable releases, so any breaking change must land by 0.11.

## How the quality bar rises

A gate that is on stays on. **If a release is late, features move to the next one and gates don't move.** Only you can waive a gate, with a reason in the release notes.

The third column goes beyond the step 5 plan. Everything in it is a proposal.

| Release | From the step 5 plan | Beyond it (proposed) |
| --- | --- | --- |
| 0.1 | All checks on every change, the 85% coverage floor, property tests on saving, rules 1, 2, 3 and 6, and kill tests for the API and PostgreSQL | **Test the checker:** we plant a bug for each rule and it must be caught |
| 0.2 | Rules 4 and 5, worker and flush kill tests, upgrade test, the 10% regression rule, nightly runs and the trend page | **Mutation tests** on saving and flushing: small faults are put into the code to see if tests notice. Reported only |
| 0.3 | Permission suite over API and SQL, port scan, node and gateway kills, P-1 with the cache off | **No unprotected endpoint:** a new route without a permission rule fails the build |
| 0.4 | Restore test, disk-full test, start without internet | **A 24-hour run** before each release, signed images with a parts list (SBOM), and someone else follows the guide |
| 0.5 | Rule 7, both kernel builds compared, workload 7 | **Fuzzing:** the CSV kernel gets random broken input every night |
| 0.6 | dbt conformance, first public comparison | **The mutation score becomes a gate**, at a level set from the 0.2–0.5 results |
| 0.7 | Lineage schema and event counts | **Accessibility checks** on the grid and console, against WCAG 2.2 AA |
| 0.8 | Browser tests, workload 8, permission suite over MCP if it ships | **A heavier write gate:** 250 writes per second, if the capacity runs show room |
| 0.9 | Tests with both sign-on providers | **Security self-check** of login and API against OWASP ASVS level 2 |
| 0.10 | Certificate, rotation and outage tests | **Security review by someone other than the author** |
| 0.11 | 250 users on several nodes | **Lose a whole server** under load without losing an accepted write |
| 0.12, 0.13 | All gates passed in three releases in a row | No open high-severity bug at release |

**Two notes on this table:**

- You haven't said yet which part of the step 5 plan falls short. When you do, that part moves to the front.
- Losing a whole server in 0.11 covers API and DuckDB nodes. PostgreSQL and storage still run on one server each, and making them survive a server loss is not a requirement today.

**Every release ends with a short review:** what the tests missed, whether a gate should tighten, and which release comes next.

## Costs that need your approval

Approving the roadmap did not approve any spending. I'll ask before each cost. Prices are the ones in the step 5 plan, before VAT.

| When | What | About |
| --- | --- | --- |
| 0.1 | Reference run, two servers for one day | €2–3, with a limit of €10 |
| Every release from 0.2 | Release run, two servers for about 8 hours. The 24-hour run from 0.4 adds about €9 | €3, then €12 |
| From 0.2 | Nightly benchmarks | €22 a month, or €3 with the weekly fallback |
| 0.5 | Building the Rattle toolchain image | €1–2 for each build |
| 0.11 | Runs on several servers | To be estimated then |

**Without approval, development continues but the gates cannot close.** The performance limits would stay provisional, and we would say so in the release notes.

I moved nightly runs from 0.1 to 0.2, because 0.1 has no earlier release to compare with. Until then the conflict test runs every night on GitHub's free runners, for correctness only. This assumes the repository is public.

## What could change the order

| Event | What we do |
| --- | --- |
| quack-on-demand 0.19.1 is late | Swap 0.3 and 0.4 |
| It fails our tests, or its maintainer stops | Build our own thin gateway, as ADR-0008 says. Expect at least one extra release |
| DuckDB 2.0.2, [planned for 13 January 2027](https://duckdb.org/release_calendar.html) | Test it during 0.1 and pin it if it passes |
| DuckDB 2.1, planned for the first half of 2027 | Test it in CI, and stay on 2.0 LTS for all 0.x releases unless we need something from it |
| dbt Core 1.12 leaves active support in July 2027, possibly before v1 | Decide in 0.9 between a newer Core and `dbt-oss` v2. The second lane shows which is ready |
| 0.1 takes much longer than 48 hours | Resize every later release before starting 0.2 |
| An outside team needs something else first | Reorder 0.5 to 0.8. They depend little on each other |

## Where every requirement lands

The release is where the requirement is **complete** and its check starts blocking. Parts that start earlier are listed below the table.

| Release | Requirements |
| --- | --- |
| 0.1 | DX-1, DX-2, DX-3, GEN-1, GEN-3, API-1, API-2, API-3, API-4, API-5, API-6, API-7, IAM-6, SCA-1, OWN-2, OWN-3, PRV-1, QUA-1, QUA-2, QUA-3, QUA-4, QUA-5, QUA-6, P-3, P-4, EFF-1, EFF-2, EFF-3, S-1, S-2, S-4 |
| 0.2 | DX-5, API-9, API-10, API-11, DBT-4, OPS-3, SCA-2, SCA-4, REG-1, REG-2, REG-3, EFF-4 |
| 0.3 | SRV-1, SRV-2, SRV-3, IAM-3, IAM-4, SCA-3, P-1, P-2 |
| 0.4 | SEC-3, IAM-1, OPS-1, OPS-2, OWN-1, P-5 |
| 0.5 | ING-1, ING-3, KER-1, KER-2, GEN-2 |
| 0.6 | DX-4, API-8, DBT-1, DBT-2 |
| 0.7 | LIN-1, LIN-2, CON-1 |
| 0.8 | CON-2, OWN-4. Shoulds: MCP-1, CON-3, ING-2, PRV-2. Could: CON-4 |
| 0.9 | IAM-2, DBT-3. Shoulds: MCP-2, DBT-5 |
| 0.10 | SEC-1, SEC-2, SEC-4 |
| 0.11 | SCA-5, SCA-6, S-3 |
| After v1 | IAM-5 |

**Started earlier:**

- **P-2** runs without dashboards from 0.2.
- **IAM-1** has login, secure password storage and rate limits in 0.1. Reset by email comes in 0.4.
- **IAM-3** has roles in the API from 0.1, SQL in 0.3, and MCP when it ships.
- **GEN-2** has seasonality and store differences in 0.1. Planted bad rows come in 0.5, when something can catch them.
- **DBT-1** is used from 0.1, but we claim conformance only in 0.6.
- **OPS-1** has health checks from 0.1.

**SEC-3 comes later than DX-1**, although the requirements list them together. Until 0.4, local services talk without TLS on one machine.

## Before the first line of code

1. Done: Mauro approved this roadmap on 25 December 2026.
2. Done: the repository is [MinBitOrg/rduck](https://github.com/MinBitOrg/rduck), given by Mauro on 25 December 2026.
3. We reserve the package names. `rattleduck` and `rduck` were both free on PyPI on 25 December.
4. The ten decisions made so far go into the repository as ADR files, with this set of documents.

## What is not checked

- All hours are my judgement. Nothing like this has been built here yet, so 0.1 is the first real measurement.
- I haven't tried the tools for mutation testing, fuzzing, accessibility or image signing with this stack.
- The kernel, login and the generated project are still the least tested parts of the architecture. Two of the three are in 0.1, on purpose.

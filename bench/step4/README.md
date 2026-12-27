# Step 4 test code

**This is not part of the product.** It is the test code from the architecture phase, made to
start on any machine and with TLS and a login check added. `bench/reference_run.sh` uses it to
check the performance limits before RattleDuck has a lake flush and dashboards. Remove it once the
product itself runs the P-2 load.

    bench/step4/start.sh                                     # builds and starts everything
    uv run python bench/step4_run.py mixed --seconds 60      # the P-2 load, needs k6
    docker compose --project-directory bench/step4 down --volumes

| Connection | Protected by |
| --- | --- |
| Load generator to API | TLS up to the proxy, on the same machine as the API |
| API to gateway | TLS with a certificate on both sides, between two listeners in the proxy |
| API, flush job and compaction to PostgreSQL | TLS |
| API to the proxy, the proxy to the API and the gateway, and all services to the storage server | Nothing: this traffic stays inside the machine |

One proxy plays both ends of the gateway connection. That measures the cost of the encryption, but
it would not protect a gateway on another machine.

Every request looks up its session and the user's rights in PostgreSQL, as the product does.

Differences from step 4: PostgreSQL 18.7 instead of 16.16, SeaweedFS 4.59 instead of 4.52,
quack-on-demand 0.20.0 instead of 0.19.0 (it has the security fixes we were waiting for), and k6
instead of our own load generator.

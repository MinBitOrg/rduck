# Working on RattleDuck

You need Docker, [uv](https://docs.astral.sh/uv/) and Node.js 24.

## Checks on every change

    uv sync
    uv run ruff check . && uv run ruff format --check .
    uv run mypy
    uv run pytest -n 4 --cov          # starts PostgreSQL and SeaweedFS in Docker

    cd template/web
    npm ci && npm run lint && npm test && npm run build

After a change to an API route, refresh the web client:

    cd template
    uv run python -m rattleduck_api.openapi app.main:app > web/openapi.json
    cd web && npm run generate

After a change to a version in `template/pyproject.toml`, build the wheels and lock again:

    for p in core api cli; do uv build --wheel --out-dir dist packages/$p; done
    uv pip compile template/pyproject.toml --find-links dist --universal --python-version 3.13 \
      --no-header --output-file template/requirements.txt

## Tests against a running project

    export COMPOSE_FILE=compose.yaml:$PWD/tests/stack/two-nodes.yaml
    tools/new_project.sh /tmp/shop
    RDUCK_PROJECT=/tmp/shop uv run pytest tests/stack       # kills servers while saving
    cd tests/browser && npm ci && RDUCK_PROJECT=/tmp/shop npx playwright test

The second file runs two API nodes behind a proxy, which shows hidden state early.

## Load tests

    uv run python bench/run.py conflict --project /tmp/shop      # gate P-3
    uv run python bench/run.py writes --project /tmp/shop
    uv run python bench/run.py users --project /tmp/shop
    bench/tpch.sh /tmp/shop 10

`bench/reference_run.sh` rents two servers and runs all of these on them. It costs money: it shows
the price first, and deletes the servers at the end. It also runs the [step 4 test
code](bench/step4/README.md), which stands in for the lake flush and the dashboards until the
product has them.

These need [k6](https://grafana.com/docs/k6/latest/set-up/install-k6/). Numbers from a laptop are
for finding problems. Only runs on the reference server are published.

## Rules

- Every requirement marked Must has a check. Mark its test with `@pytest.mark.req("API-3")`, or
  list it in `docs/checks.toml`. A test fails if a requirement of the current release has none.
- A failing test is fixed, or removed with a reason. It is never just repeated until it passes.
- A migration that has been released never changes. Add a new one.
- Every dependency has an exact version, and a licence on the list in `tools/licences.py`.

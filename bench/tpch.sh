#!/bin/sh
# Usage: bench/tpch.sh PROJECT_DIRECTORY SCALE_FACTOR > result.json
# The data stays in the project's lake, so that a second run can use it again.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
extensions=$(mktemp -d)
cd "$1"
version=$(docker compose run --rm --no-deps -T setup python -c 'import duckdb; print("v" + duckdb.__version__)')
platform=$(docker compose run --rm --no-deps -T setup python -c 'import duckdb; print(duckdb.sql("pragma platform").fetchall()[0][0])')
# The project's containers have no internet access, so the extension is fetched here.
curl --fail --silent --show-error \
  "https://extensions.duckdb.org/$version/$platform/tpch.duckdb_extension.gz" \
  | gunzip > "$extensions/tpch.duckdb_extension"
chmod -R a+rX "$extensions"
docker compose run --rm --no-deps -T \
  --volume "$extensions:/extensions:ro" --volume "$here/tpch.py:/tpch.py:ro" \
  setup python /tpch.py "$2"

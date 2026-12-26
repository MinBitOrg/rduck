#!/bin/sh
# Builds the packages, creates a project from them the way a user would, and starts it.
# Usage: tools/new_project.sh DIRECTORY
# Set COMPOSE_FILE to add files, such as tests/stack/two-nodes.yaml, to the project's own.
set -eu
repository=$(cd "$(dirname "$0")/.." && pwd)
wheels=$(mktemp -d)
for package in core api cli; do
  uv build --quiet --wheel --out-dir "$wheels" "$repository/packages/$package"
done
uv venv --quiet "$wheels/venv"
uv pip install --quiet --python "$wheels/venv" "$wheels"/*.whl
"$wheels/venv/bin/rduck" new "$1" --wheels "$wheels"
cd "$1"
started=$(date +%s)
"$wheels/venv/bin/rduck" up
echo "Started in $(($(date +%s) - started)) seconds"

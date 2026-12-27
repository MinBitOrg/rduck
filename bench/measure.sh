#!/bin/bash
# Runs every measurement of the reference run and puts the results in a directory.
# `reference_run.sh` starts it on the load generator.
#
#   bench/measure.sh ADDRESS_OF_THE_APP_SERVER RESULTS_DIRECTORY
#
# The repository must be at the same path on both servers, and this one needs ssh access to the
# other. A measurement that fails is written down, and the next one still runs.
set -uo pipefail
app=$1
results=$2
repository=$(cd "$(dirname "$0")/.." && pwd)
project=${PROJECT:-/root/shop}
# Shorter times are only for trying out this script.
long=${LONG:-1800} medium=${MEDIUM:-300} short=${SHORT:-60}
sales=${SALES_ROWS:-60000000} scale_factor=${SCALE_FACTOR:-10}
mkdir -p "$results"
cd "$repository" || exit 1

exec 3>&1 # progress goes here, because the output of a step goes to a file
say() { echo "$(date -u +%H:%M:%S) $*" >&3; }
on_app() { ssh -n "root@$app" "$1"; }
step() { # name, command
  local name=$1
  shift
  say "$name"
  if "$@" 2> "$results/$name.log"; then return; fi
  say "$name: FAILED, see $name.log"
}
step4() { # file, then the arguments of step4_run.py
  local file=$1
  shift
  step "$file" uv run python bench/step4_run.py "$@" --project "$repository/bench/step4" \
    --ssh "root@$app" --url "https://$app:8443" --out "$results/$file.json" > "$results/$file.txt"
}
product() { # file, then the arguments of run.py
  local file=$1
  shift
  step "$file" uv run python bench/run.py "$@" --seconds "$short" --project "$project" \
    --ssh "root@$app" --url "http://$app:8000" --out "$results/$file.json" > "$results/$file.txt"
}

# How long the disk takes to confirm a write. A save cannot be faster than this.
step fsync on_app "docker run --rm postgres:18.7-alpine pg_test_fsync -s 2" > "$results/fsync.txt"

# The step 4 test code, for the limits of parts that the product does not have yet.
step step4-start on_app "SALES_ROWS=$sales $repository/bench/step4/start.sh $app" > /dev/null
step4 step4-25-users-no-cache users --cache off --seconds "$medium"
step4 step4-p2 mixed --seconds "$long"
step4 step4-p2-no-cache mixed --cache off --seconds "$medium"
step step4-logs on_app "cd $repository/bench/step4 && docker compose logs --no-color --tail 2000 api flush compact proxy gateway" > "$results/step4-logs.txt"
step step4-stop on_app "cd $repository/bench/step4 && docker compose down --volumes" > /dev/null

# RattleDuck itself. It listens on the private network, which only the load generator shares.
step project on_app "set -e
  printf 'services:\n  api:\n    ports: !override [\"$app:8000:8000\"]\n' > $project.yaml
  export COMPOSE_FILE=compose.yaml:$project.yaml
  $repository/tools/new_project.sh $project
  echo COMPOSE_FILE=\$COMPOSE_FILE >> $project/.env" > /dev/null
product conflict conflict
product writes writes --rate 100 250 500 750 1000
product users users --users 25 250 1000 5000
# The same run ten times shows how much results differ when nothing changes.
for n in $(seq 10); do product "same-$n" writes --rate 100; done
step efficiency on_app "cd $repository && uv run python tools/efficiency.py $project" > "$results/efficiency.json"
step tpch on_app "$repository/bench/tpch.sh $project $scale_factor" > "$results/tpch.json"
find "$results" -name '*.log' -empty -delete
say "Finished"

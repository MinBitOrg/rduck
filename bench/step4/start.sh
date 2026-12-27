#!/bin/bash
# Builds and starts the step 4 test code. The first argument is the address to listen on.
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  umask 077
  printf 'PASSWORD=%s\nADDRESS=%s\nSALES_ROWS=%s\n' \
    "$(openssl rand -hex 16)" "${1:-127.0.0.1}" "${SALES_ROWS:-60000000}" > .env
elif [ -n "${1:-}" ] && ! grep -qx "ADDRESS=$1" .env; then
  echo "This runs on another address. Remove it first, in $PWD:" >&2
  echo "  docker compose down --volumes && rm .env" >&2
  exit 1
fi
docker compose build --quiet certs
docker compose up --detach --quiet-pull
for _ in $(seq 120); do
  if docker compose exec -T api python ready.py 2>/dev/null; then exit 0; fi
  sleep 3
done
docker compose ps --all
docker compose logs --tail 40
exit 1

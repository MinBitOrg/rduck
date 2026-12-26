#!/bin/bash
# Rents two servers at Hetzner, measures this commit on them, and deletes them again.
# THIS COSTS MONEY: about 0.36 euro per hour before VAT in December 2026. Check the current prices.
#
#   HCLOUD_TOKEN=... bench/reference_run.sh
#
# Needs the hcloud command and ssh. The commit must be on GitHub. Results go to bench/results.
# The servers are deleted when the script ends, also after an error or Ctrl-C. If this machine
# itself stops, delete them by hand: they cost money until they are gone, even when switched off.
set -euo pipefail

repository=https://github.com/MinBitOrg/rduck
here=$(cd "$(dirname "$0")" && pwd)
commit=$(git -C "$here" rev-parse HEAD)
name="rduck-bench-$(date +%Y%m%d-%H%M%S)"
location=${LOCATION:-nbg1}
work=$(mktemp -d)
results="$here/results/$name"
export HCLOUD_TOKEN

git -C "$here" fetch --quiet origin
if [ -z "$(git -C "$here" branch --remotes --contains "$commit")" ]; then
  echo "Push commit $commit first. The servers get it from GitHub." >&2
  exit 1
fi
read -r -p "Rent a CCX33 and a CCX23 for up to four hours? Type yes: " answer
[ "$answer" = yes ] || exit 1

clean_up() {
  trap - EXIT INT TERM
  echo "Deleting the servers"
  hcloud server delete "$name-app" "$name-load" || true
  hcloud network delete "$name" || true
  hcloud ssh-key delete "$name" || true
  rm -rf "$work"
  if [ -n "$(hcloud server list --output noheader --output columns=name | grep "$name")" ]; then
    echo "A SERVER IS STILL THERE AND COSTS MONEY. Delete it at https://console.hetzner.cloud" >&2
  fi
}
trap clean_up EXIT
trap 'exit 130' INT TERM

ssh-keygen -q -t ed25519 -N "" -f "$work/key"
hcloud ssh-key create --name "$name" --public-key-from-file "$work/key.pub"
hcloud network create --name "$name" --ip-range 10.0.0.0/16
hcloud network add-subnet "$name" --type cloud --network-zone eu-central --ip-range 10.0.0.0/24
for role in app:ccx33 load:ccx23; do
  hcloud server create --name "$name-${role%%:*}" --type "${role##*:}" --image ubuntu-24.04 \
    --location "$location" --ssh-key "$name" --network "$name"
done
app=$(hcloud server ip "$name-app")
load=$(hcloud server ip "$name-load")
private=$(hcloud server describe "$name-app" --output format='{{(index .PrivateNet 0).IP}}')

options=(-i "$work/key" -o StrictHostKeyChecking=accept-new -o "UserKnownHostsFile=$work/hosts"
  -o ServerAliveInterval=30)
on() { ssh "${options[@]}" "root@$1" "$2"; }

for server in "$app" "$load"; do
  for _ in $(seq 60); do on "$server" true 2>/dev/null && break; sleep 5; done
  on "$server" "set -e
    curl -fsSL https://get.docker.com | sh >/dev/null
    curl -LsSf https://astral.sh/uv/0.11.32/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh
    git clone --quiet $repository /root/rduck
    cd /root/rduck && git checkout --quiet $commit && uv sync --quiet
    ln -s /root/rduck/.venv/bin/rduck /usr/local/bin/rduck"
done

# The app listens on the private network, which only the load generator shares.
on "$app" "set -e
  printf 'services:\n  api:\n    ports: !override [\"$private:8000:8000\"]\n' > /root/private.yaml
  export COMPOSE_FILE=compose.yaml:/root/private.yaml
  /root/rduck/tools/new_project.sh /root/shop
  echo COMPOSE_FILE=\$COMPOSE_FILE >> /root/shop/.env"
scp -q "${options[@]}" "$work/key" "root@$load:/root/.ssh/id_ed25519"
on "$load" "set -e
  ssh-keyscan -H $private >> /root/.ssh/known_hosts 2>/dev/null
  curl -fsSL https://github.com/grafana/k6/releases/download/v2.4.0/k6-v2.4.0-linux-amd64.tar.gz \
    | tar xz -C /usr/local/bin --strip 1"

mkdir -p "$results"
measure() { # file, then the arguments of bench/run.py
  local file=$1
  shift
  # A load past the limit is a result, and one failed gate should not stop the other runs.
  on "$load" "cd /root/rduck && uv run python bench/run.py $* \
    --project /root/shop --ssh root@$private --url http://$private:8000 --out /tmp/$file.json" \
    || echo "$file did not pass"
  scp -q "${options[@]}" "root@$load:/tmp/$file.json" "$results/" || true
}

# How long the disk takes to confirm a write. A save cannot be faster than this.
on "$app" "docker run --rm postgres:18.7-alpine pg_test_fsync -s 2" > "$results/fsync.txt"
measure conflict conflict
measure writes writes --rate 100 250 500 750 1000
measure users users --users 25 250 1000 5000
# The same run ten times shows how much results differ when nothing changes.
for n in $(seq 10); do measure "same-$n" writes --rate 100; done
on "$app" "cd /root/rduck && uv run python tools/efficiency.py /root/shop" > "$results/efficiency.json"
on "$app" "/root/rduck/bench/tpch.sh /root/shop 10" > "$results/tpch-sf10.json"
echo "Results are in $results"

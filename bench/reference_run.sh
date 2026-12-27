#!/bin/bash
# Rents two servers at Hetzner, measures this commit on them, and deletes them again.
# THIS COSTS MONEY. It shows the current price, and asks before it rents anything.
#
#   HCLOUD_TOKEN=... bench/reference_run.sh
#
# Needs the hcloud command and ssh. The commit must be on GitHub. Results go to bench/results.
# It takes about two hours, and gives up after HOURS (4). The servers are deleted when
# the script ends, also after an error or Ctrl-C. Keep this machine awake and online: if it stops,
# nobody deletes the servers, and they cost money until they are gone, even when switched off.
set -euo pipefail

repository=https://github.com/MinBitOrg/rduck
here=$(cd "$(dirname "$0")" && pwd)
commit=$(git -C "$here" rev-parse HEAD)
name="rduck-bench-$(date +%Y%m%d-%H%M%S)"
location=${LOCATION:-nbg1}
work=$(mktemp -d)
app='' load=''
results="$here/results/$name"
hours=${HOURS:-4}
most=${MOST:-10} # euro
export HCLOUD_TOKEN

git -C "$here" fetch --quiet origin
if [ -z "$(git -C "$here" branch --remotes --contains "$commit")" ]; then
  echo "Push commit $commit first. The servers get it from GitHub." >&2
  exit 1
fi
price() {
  hcloud server-type describe "$1" --output \
    format="{{range .Pricings}}{{if eq .Location.Name \"$location\"}}{{.Hourly.Gross}}{{end}}{{end}}"
}
hourly=$(echo "$(price ccx33) $(price ccx23)" | awk 'NF == 2 { printf "%.3f", $1 + $2 }')
if [ -z "$hourly" ]; then
  echo "Hetzner gave no price for both servers in $location. Set LOCATION to another place." >&2
  exit 1
fi
# A started hour counts as a whole one.
total=$(awk -v price="$hourly" -v hours="$hours" 'BEGIN { printf "%.2f", price * (hours + 1) }')
if awk -v total="$total" -v most="$most" 'BEGIN { exit !(total > most) }'; then
  echo "This could cost $total euro, which is more than $most." >&2
  exit 1
fi
echo "A CCX33 and a CCX23 in $location cost $hourly euro per hour with VAT."
echo "They are deleted after $hours hours at the latest, so this costs at most $total euro."
read -r -p "Rent them? Type yes: " answer
[ "$answer" = yes ] || exit 1

options=(-i "$work/key" -o StrictHostKeyChecking=accept-new -o "UserKnownHostsFile=$work/hosts"
  -o ServerAliveInterval=15 -o ConnectTimeout=10)
on() { ssh -n "${options[@]}" "root@$1" "$2"; }

fetch_results() {
  [ -n "$load" ] || return 0
  mkdir -p "$here/results"
  scp -q -r "${options[@]}" "root@$load:/root/results" "$results" &
  local copy=$!
  # A stuck copy must not keep the servers. macOS has no `timeout` command.
  for _ in $(seq "${COPY_SECONDS:-180}"); do
    kill -0 "$copy" 2>/dev/null || break
    sleep 1
  done
  kill -KILL "$copy" 2>/dev/null || true
  if wait "$copy"; then
    echo "Results are in $results"
  else
    echo "The results could not be copied completely" >&2
  fi
}

clean_up() {
  trap - EXIT
  trap '' INT TERM # a second Ctrl-C must not stop this
  [ -z "${watchdog:-}" ] || kill "$watchdog" 2>/dev/null || true
  fetch_results || true
  echo "Deleting the servers"
  hcloud server delete "$name-app" "$name-load" || true
  hcloud network delete "$name" || true
  hcloud ssh-key delete "$name" || true
  rm -rf "$work"
  local left
  if ! left=$(hcloud server list --output noheader --output columns=name) \
    || grep -q "$name" <<< "$left"; then
    echo "A SERVER MAY STILL BE THERE AND COST MONEY. Check https://console.hetzner.cloud" >&2
  fi
}
trap clean_up EXIT
trap 'exit 130' INT TERM

# Ends this script when the time is up. It looks at the clock, as `sleep` stands still while a
# laptop sleeps.
deadline=$(($(date +%s) + hours * 3600))
(
  while [ "$(date +%s)" -lt "$deadline" ]; do sleep 20; done
  echo "The time is up" >&2
  kill -TERM $$
  pkill -TERM -P $$ # bash handles a signal only after the running command has ended
) &
watchdog=$!
if command -v caffeinate >/dev/null; then caffeinate -i -w $$ & fi # keeps a Mac awake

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

for server in "$app" "$load"; do
  for _ in $(seq 60); do on "$server" true 2>/dev/null && break; sleep 5; done
  on "$server" "set -e
    export DEBIAN_FRONTEND=noninteractive
    cloud-init status --wait >/dev/null || true
    # Updates in the background would disturb the measurements.
    systemctl disable --quiet --now unattended-upgrades apt-daily.timer apt-daily-upgrade.timer || true
    echo 'DPkg::Lock::Timeout \"300\";' > /etc/apt/apt.conf.d/99wait
    apt-get update -qq && apt-get install -qq git curl >/dev/null
    curl -fsSL https://get.docker.com | sh >/dev/null 2>&1
    docker version >/dev/null
    curl -LsSf https://astral.sh/uv/0.11.32/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh
    git clone --quiet $repository /root/rduck
    cd /root/rduck && git checkout --quiet $commit && uv sync --quiet
    ln -s /root/rduck/.venv/bin/rduck /usr/local/bin/rduck"
done

scp -q "${options[@]}" "$work/key" "root@$load:/root/.ssh/id_ed25519"
on "$load" "set -e
  ssh-keyscan -H $private >> /root/.ssh/known_hosts 2>/dev/null
  curl -fsSL https://github.com/grafana/k6/releases/download/v2.4.0/k6-v2.4.0-linux-amd64.tar.gz \
    | tar xz -C /usr/local/bin --strip 1
  # It runs on its own, so a short loss of this connection does no harm.
  mkdir -p /root/results
  nohup /root/rduck/bench/measure.sh $private /root/results > /root/results/progress.txt 2>&1 < /dev/null &"

shown=0
while true; do
  sleep 20
  progress=$(on "$load" "cat /root/results/progress.txt; pgrep -f [b]ench/measure.sh >/dev/null || echo Ended" \
    2>/dev/null) || continue
  tail -n "+$((shown + 1))" <<< "$progress"
  shown=$(wc -l <<< "$progress")
  case $progress in *Ended) break ;; esac
done

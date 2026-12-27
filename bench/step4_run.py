"""Runs a load against the step 4 test code, checks that no edit was lost, and writes the result.

    bench/step4/start.sh
    python bench/step4_run.py mixed --seconds 1800     # the P-2 load
    python bench/step4_run.py users --cache off        # 25 users without the dashboard cache

Needs k6. When the load runs on another machine than the test code, pass `--url` and
`--ssh user@host`, and `--project` is the directory over there.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from run import GRID_P95, WRITE_P99, Host

HERE = Path(__file__).parent / "step4"

# Requests per second. The users load is the most that 25 people can cause with one request every
# 10 seconds, sent once as grids and once as dashboards.
LOADS: dict[str, dict[str, float]] = {
    "mixed": {"write": 100, "row": 800, "grid": 80, "dashboard": 20},
    "users": {"write": 0, "row": 0, "grid": 2.5, "dashboard": 2.5},
}
# Provisional limits from docs/design/03-requirements.md: a percentile and its milliseconds.
LIMITS = {
    "write": {"p(95)": 200, "p(99)": WRITE_P99},
    "grid": {"p(95)": GRID_P95},
    "dashboard": {"p(95)": 1500},
}
LAKE_DELAY = 60  # seconds
WARM_UP = 20  # seconds in which the rates rise. Their times don't count
WINDOW = 300  # seconds: every window must pass, because an average can hide a slow decline


class Usage(threading.Thread):
    """Samples the processor and memory use of every container until `stop`."""

    def __init__(self, host: Host) -> None:
        super().__init__(daemon=True)
        self.host, self.over, self.samples = host, threading.Event(), []  # type: ignore[var-annotated]

    def run(self) -> None:
        while not self.over.wait(20):
            lines = self.host.run("docker", "stats", "--no-stream", "--format", "json")
            self.samples.append([json.loads(line) for line in lines.splitlines()])

    def stop(self) -> dict[str, dict[str, Any]]:
        self.over.set()
        self.join()
        cores: dict[str, list[float]] = {}
        memory: dict[str, str] = {}
        for sample in self.samples:
            for container in sample:
                cores.setdefault(container["Name"], []).append(
                    float(container["CPUPerc"].rstrip("%")) / 100
                )
                memory[container["Name"]] = container["MemUsage"].split(" / ")[0]
        return {
            name: {"cores": round(sum(used) / len(used), 2), "memory_at_end": memory[name]}
            for name, used in sorted(cores.items())
        }


def python(host: Host, *args: str) -> str:
    return host.run("docker", "compose", "exec", "-T", "flush", "python", *args)


def start_api(host: Host, cache: bool) -> None:
    host.run(
        "env", f"DASHBOARD_CACHE_SECONDS={10 if cache else 0}",
        "docker", "compose", "up", "--detach", "--no-deps", "--force-recreate", "api",
    )  # fmt: skip
    host.run("docker", "compose", "restart", "proxy")  # it looks up the API's address once
    host.run(
        "docker", "compose", "exec", "-T", "api", "sh", "-c",
        "for i in $(seq 30); do python ready.py 2>/dev/null && exit; sleep 1; done;"
        " python ready.py",
    )  # fmt: skip


def measure(host: Host, args: argparse.Namespace) -> dict[str, Any]:
    start_api(host, args.cache == "on")
    before = json.loads(python(host, "check.py"))
    rates = {kind: rate * args.scale for kind, rate in LOADS[args.load].items()}
    started = datetime.now(UTC)
    usage = Usage(host)
    delays: list[float] = []
    probe = threading.Thread(
        target=lambda: delays.extend(
            json.loads(python(host, "probe.py", str(args.seconds + WARM_UP)))
        )
    )
    with tempfile.TemporaryDirectory() as tmp:
        authority, summary = Path(tmp) / "ca.crt", Path(tmp) / "summary.json"
        authority.write_text(
            host.run("docker", "compose", "exec", "-T", "proxy", "cat", "/certs/ca.crt")
        )
        settings = {
            "URL": args.url, "SESSION": "step4-session", "SECONDS": str(args.seconds),
            "WARM_UP": str(WARM_UP), "WINDOW": str(WINDOW),
            "FIRST_WRITE": str(before["saved"]), "RATES": json.dumps(rates),
        }  # fmt: skip
        options = [part for name, value in settings.items() for part in ("-e", f"{name}={value}")]
        in_flush = ("docker", "compose", "exec", "-T", "flush")
        host.run(*in_flush, "rm", "-f", "/tmp/stop-probe")
        usage.start()
        probe.start()
        finished = False
        try:
            subprocess.run(
                [args.k6, "run", "--quiet", "--no-usage-report", "--summary-export", str(summary),
                 *options, str(HERE / "load.js")],
                check=True, stdout=subprocess.DEVNULL,
                env={**os.environ, "SSL_CERT_FILE": str(authority)},
            )  # fmt: skip
            finished = True
        finally:
            if not finished:
                host.run(*in_flush, "touch", "/tmp/stop-probe")
            probe.join()
            used = usage.stop()
        metrics = json.loads(summary.read_text())["metrics"]
    after = json.loads(python(host, "check.py"))

    def count(name: str) -> int:
        return int(metrics.get(name, {}).get("count", 0))

    def times(name: str) -> dict[str, float] | None:
        found = metrics.get(name)
        if not found or not found.get("count"):
            return None
        return {k: round(found[k], 1) for k in ("count", "med", "p(95)", "p(99)", "max")}

    windows = -(-args.seconds // WINDOW)
    result: dict[str, Any] = {
        "load": args.load,
        "dashboard_cache": args.cache,
        "requests_per_second": rates,
        "seconds": args.seconds,
        "warm_up_seconds": WARM_UP,
        "started": started.isoformat(timespec="seconds"),
        **{f"{kind}_ms": times(f"{kind}_ms") for kind in ("write", "row", "grid", "dashboard")},
        "windows": {
            kind: [times(f"{kind}_ms{{window:{n}}}") for n in range(windows)]
            for kind in LIMITS
            if rates[kind]
        },
        "failed": count("failed"),
        "stale": count("stale"),
        "not_sent": count("dropped_iterations"),
        "dashboards_that_queried_the_lake": round(1 - metrics["cache_hit"]["value"], 3),
        "lake_delay_seconds": {"measured": len(delays), "max": max(delays), "all": delays},
        "edits": {
            "accepted": count("accepted"),
            "stored": after["saved"] - before["saved"],
            **{name: number for name, number in after.items() if name != "saved"},
        },
        "containers": used,
    }
    result["problems"] = judge(result)
    return result


def judge(result: dict[str, Any]) -> list[str]:
    """Why this run misses the limits. An empty list is a pass."""
    problems = []
    if result["not_sent"]:
        problems.append(f"invalid: {result['not_sent']} requests were never sent")
    if result["failed"]:
        problems.append(f"{result['failed']} requests failed")
    for kind, windows in result["windows"].items():
        for name, times in [("all", result[f"{kind}_ms"]), *enumerate(windows)]:
            if times is None:
                problems.append(f"invalid: no {kind} succeeded in window {name}")
                continue
            for percentile, limit in LIMITS[kind].items():
                if times[percentile] > limit:
                    problems.append(f"{kind} {percentile} is {times[percentile]} ms, window {name}")
    if result["lake_delay_seconds"]["max"] > LAKE_DELAY:
        problems.append(f"the lake was {result['lake_delay_seconds']['max']} s behind")
    return problems + lost_edits(result["edits"])


def lost_edits(edits: dict[str, int]) -> list[str]:
    problems = []
    if edits["accepted"] != edits["stored"]:
        problems.append(f"{edits['accepted']} edits accepted, but {edits['stored']} stored")
    problems += [
        f"{name}: {number}"
        for name, number in edits.items()
        if name not in ("accepted", "stored") and number
    ]
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("load", choices=list(LOADS))
    parser.add_argument("--cache", choices=["on", "off"], default="on")
    parser.add_argument("--project", default=str(HERE))
    parser.add_argument("--ssh", help="user@host of the machine that runs the test code")
    parser.add_argument("--url", default="https://localhost:8443")
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--scale", type=float, default=1, help="multiplies the request rates")
    parser.add_argument("--k6", default="k6")
    parser.add_argument("--out", type=Path, help="write the result to this JSON file")
    args = parser.parse_args()

    host = Host(args.project, args.ssh)
    result = measure(host, args)
    result["project_machine"] = host.describe()
    result["load_on_same_machine"] = args.ssh is None
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2) + "\n")
    shown = {k: v for k, v in result.items() if k not in ("windows", "containers")}
    shown["lake_delay_seconds"] = {
        k: v for k, v in result["lake_delay_seconds"].items() if k != "all"
    }
    print(json.dumps(shown, indent=2))
    # Going past a time limit is a result. A lost edit is a failure.
    if lost_edits(result["edits"]):
        sys.exit(1)


if __name__ == "__main__":
    main()

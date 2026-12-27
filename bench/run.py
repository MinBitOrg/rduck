"""Runs a load against a running project, checks that no edit was lost, and writes the result.

    python bench/run.py conflict --project ~/shop             # gate P-3: 2, 8 and 16 writers
    python bench/run.py writes --rate 250 --project ~/shop    # S-2
    python bench/run.py users --users 250 --project ~/shop    # S-1

Needs k6 and the `rduck` command. When the load runs on another machine than the project, pass
`--url` and `--ssh user@host`, and `--project` is the directory over there.
"""

from __future__ import annotations

import argparse
import json
import platform
import shlex
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent

# Provisional limits from docs/design/03-requirements.md, in milliseconds.
ACCEPTED_WRITE_P95 = {"conflict": 300, "writes": 200, "users": 200}
WRITE_P99 = 500
GRID_P95 = 300


class Host:
    """The machine that runs the project: this one, or another one over SSH."""

    def __init__(self, project: str, ssh: str | None) -> None:
        self.project, self.ssh = project, ssh

    def run(self, *args: str, text: str | None = None) -> str:
        command = [*args]
        if self.ssh:
            command = ["ssh", self.ssh, f"cd {shlex.quote(self.project)} && {shlex.join(args)}"]
        done = subprocess.run(
            command,
            cwd=None if self.ssh else self.project,
            input=text,
            capture_output=True,
            text=True,
        )
        if done.returncode != 0:
            raise SystemExit(f"{shlex.join(args)} failed:\n{done.stdout}{done.stderr}")
        return done.stdout

    def env(self) -> dict[str, str]:
        lines = (line.partition("=") for line in self.run("cat", ".env").splitlines())
        return {name: value for name, sep, value in lines if sep and not name.startswith("#")}

    def ids(self, table: str) -> list[int]:
        where = "where version > 1" if table == "target_history" else ""
        sql = f"select id from app.{table} {where}"
        psql = ("psql", "-U", "postgres", "-d", "app", "-Atc", sql)
        return [
            int(i) for i in self.run("docker", "compose", "exec", "-T", "postgres", *psql).split()
        ]

    def describe(self) -> dict[str, str]:
        cpu = self.run("sh", "-c", "grep -m1 'model name' /proc/cpuinfo | cut -d: -f2; nproc")
        model, _, cores = cpu.strip().partition("\n")
        memory = self.run("sh", "-c", "grep MemTotal /proc/meminfo | tr -dc 0-9")
        return {"cpu": model.strip(), "cores": cores, "memory_gb": f"{int(memory) / 1024**2:.0f}"}


def run_k6(host: Host, args: argparse.Namespace, load: str, **settings: str) -> dict[str, Any]:
    env = host.env()
    url = args.url or f"http://localhost:{env['RDUCK_PORT']}"
    before = {t: set(host.ids(t)) for t in ("target_history", "target_conflict")}
    started = datetime.now(UTC)
    with tempfile.TemporaryDirectory() as tmp:
        traffic, summary, log = (Path(tmp) / n for n in ("traffic", "summary.json", "log"))
        # The conflict load meets on 4 cells, and one edit in 20 is refused on purpose.
        cells = ["--cells", "4", "--stale-percent", "5"] if load == "conflict" else []
        traffic.write_text(
            subprocess.run(
                ["rduck", "traffic", "--count", "20000", "--seed", str(args.seed), *cells],
                check=True, capture_output=True, text=True,
            ).stdout
        )  # fmt: skip
        variables = {
            "LOAD": load, "URL": url, "PASSWORD": env["RDUCK_DEMO_PASSWORD"],
            "TRAFFIC": str(traffic), "SECONDS": str(args.seconds), "RUN": f"run-{time.time_ns()}",
            **settings,
        }  # fmt: skip
        options = [part for name, value in variables.items() for part in ("-e", f"{name}={value}")]
        subprocess.run(
            [args.k6, "run", "--quiet", "--no-usage-report", "--log-format=raw",
             "--console-output", str(log), "--summary-export", str(summary),
             *options, str(HERE / "load.js")],
            check=True, stdout=subprocess.DEVNULL,
        )  # fmt: skip
        metrics = json.loads(summary.read_text())["metrics"]
        answers = [line.split() for line in log.read_text().splitlines()] if log.exists() else []

    told = {
        "saved": sorted(before["target_history"]) + [int(a[1]) for a in answers if a[0] == "saved"],
        "refused": sorted(before["target_conflict"])
        + [int(a[1]) for a in answers if a[0] == "refused"],
    }
    host.run("rduck", "check", "--responses", "-", text=json.dumps({"app.target": told}))

    def count(name: str) -> int:
        return int(metrics.get(name, {}).get("count", 0))

    def times(name: str) -> dict[str, float] | None:
        found = metrics.get(name)
        if not found or not found.get("count"):
            return None
        return {k: round(found[k], 1) for k in ("med", "p(95)", "p(99)", "max")}

    result: dict[str, Any] = {
        "load": load,
        "settings": settings,
        "seconds": args.seconds,
        "started": started.isoformat(timespec="seconds"),
        "accepted": count("accepted"),
        "refused": count("refused"),
        "failed": count("failed"),
        "not_sent": count("dropped_iterations"),
        "accepted_per_second": round(count("accepted") / args.seconds, 1),
        "accepted_write_ms": times("accepted_write_ms"),
        "grid_ms": times("grid_ms"),
        "row_read_ms": times("row_read_ms"),
        "no_edit_lost": True,  # `rduck check` above ends the run otherwise
    }
    result["problems"] = judge(load, result)
    return result


def judge(load: str, result: dict[str, Any]) -> list[str]:
    """Why this run misses the limits. An empty list is a pass."""
    problems = []
    if result["not_sent"]:
        problems.append(f"invalid: {result['not_sent']} requests were never sent")
    if result["failed"]:
        problems.append(f"{result['failed']} requests failed")
    if load == "conflict" and not result["refused"]:
        problems.append("invalid: the writers never met")
    write, grid = result["accepted_write_ms"], result["grid_ms"]
    if write is None:
        problems.append("invalid: nothing was saved")
    elif write["p(95)"] > ACCEPTED_WRITE_P95[load]:
        problems.append(f"accepted writes have a p95 of {write['p(95)']} ms")
    if write and load != "conflict" and write["p(99)"] > WRITE_P99:
        problems.append(f"accepted writes have a p99 of {write['p(99)']} ms")
    if grid and grid["p(95)"] > GRID_P95:
        problems.append(f"grids have a p95 of {grid['p(95)']} ms")
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("load", choices=["conflict", "writes", "users"])
    parser.add_argument("--project", required=True)
    parser.add_argument("--ssh", help="user@host of the machine that runs the project")
    parser.add_argument("--url", help="where the load generator finds the project")
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--writers", type=int, nargs="+", default=[2, 8, 16])
    parser.add_argument("--rate", type=int, nargs="+", default=[250, 500])
    parser.add_argument("--users", type=int, nargs="+", default=[250, 1000, 5000])
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--k6", default="k6")
    parser.add_argument("--out", type=Path, help="write the results to this JSON file")
    args = parser.parse_args()

    host = Host(args.project, args.ssh)
    levels = {
        "conflict": [{"VUS": str(n)} for n in args.writers],
        "writes": [{"RATE": str(n)} for n in args.rate],
        "users": [{"USERS": str(n)} for n in args.users],
    }[args.load]
    commit = subprocess.run(
        ["git", "-C", str(HERE), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    k6 = subprocess.run([args.k6, "version"], capture_output=True, text=True).stdout.split()[1]
    runs: list[dict[str, Any]] = []
    report = {
        "commit": commit,
        "project_machine": host.describe(),
        "load_on_same_machine": args.ssh is None,
        "load_generator": {"k6": k6, "platform": platform.platform()},
        "images": sorted(set(host.run("docker", "compose", "config", "--images").split())),
        "runs": runs,
    }
    for level in levels:
        result = run_k6(host, args, args.load, **level)
        runs.append(result)
        print(json.dumps({k: v for k, v in result.items() if k not in ("started", "load")}))
        if args.out:  # after every level, so that a crash at a higher one keeps the others
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(report, indent=2) + "\n")

    # P-3 is a gate. The other loads look for the limit, so going past it is a result.
    if args.load == "conflict" and any(run["problems"] for run in runs):
        sys.exit(1)


if __name__ == "__main__":
    main()

"""Measures memory, image sizes and cold start of a running project (EFF-1 to EFF-3).

    python tools/efficiency.py PROJECT_DIRECTORY > result.json

It stops and starts the project once. The data stays. These are targets and not gates, so a miss
is reported and does not fail.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time

UNITS = {"B": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}
IDLE_SECONDS = 300


def main(project: str, idle: int) -> None:
    def run(*args: str) -> str:
        done = subprocess.run(args, cwd=project, check=True, capture_output=True, text=True)
        return done.stdout

    run("docker", "compose", "down")
    start = time.monotonic()
    run("docker", "compose", "up", "--detach", "--wait")
    cold_start = time.monotonic() - start

    time.sleep(idle)
    memory = {}
    containers = run("docker", "compose", "ps", "--quiet").split()
    for line in run(
        "docker", "stats", "--no-stream", "--format", "{{.Name}} {{.MemUsage}}", *containers
    ).splitlines():
        name, used = line.split()[:2]
        unit = next(u for u in ("GiB", "MiB", "KiB", "B") if used.endswith(u))
        memory[name] = float(used.removesuffix(unit)) * UNITS[unit]

    sizes = {}
    for image in set(run("docker", "compose", "config", "--images").split()):
        # What a `docker pull` would download.
        saved = subprocess.run(
            f"docker save '{image}' | gzip -1 | wc -c", shell=True, check=True, capture_output=True
        )
        sizes[image] = int(saved.stdout)

    result = {
        "idle_seconds": idle,
        "idle_memory_mb": {name: round(size / 1e6) for name, size in memory.items()},
        "idle_memory_total_gb": round(sum(memory.values()) / 1e9, 2),
        "image_mb": {name: round(size / 1e6) for name, size in sizes.items()},
        "images_total_gb": round(sum(sizes.values()) / 1e9, 2),
        "cold_start_seconds": round(cold_start, 1),
    }
    result["targets_met"] = {
        "EFF-1 memory up to 4 GB": sum(memory.values()) <= 4e9,
        "EFF-2 images up to 2 GB": sum(sizes.values()) <= 2e9,
        "EFF-3 cold start up to 60 s": cold_start <= 60,
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else IDLE_SECONDS)

"""Saves a cell every few seconds and measures how long until the lake has it, in seconds."""

import json
import sys
import time
import uuid
from pathlib import Path

from client import call
from common import lake

CELL = "/targets/200/0/2024-01-01"  # no other load touches store 200
GIVE_UP = 120
STOP = Path("/tmp/stop-probe")  # step4_run.py creates it when the load has failed

STOP.unlink(missing_ok=True)
conn = lake(threads=1, memory="500MB")
end = time.monotonic() + float(sys.argv[1])
delays: list[float] = []
while time.monotonic() < end and not STOP.exists():
    version = call("GET", CELL)["version"]
    headers = {"If-Match": f'"{version}"', "Idempotency-Key": str(uuid.uuid4())}
    call("PUT", CELL, {"amount": len(delays)}, **headers)
    saved = time.monotonic()
    while time.monotonic() - saved < GIVE_UP:
        found = conn.execute(
            "select max(version) from lake.target_history"
            " where store_id = 200 and category_id = 0 and month = '2024-01-01'"
        ).fetchall()[0][0]
        if found is not None and found > version:
            break
        time.sleep(0.5)
    delays.append(round(time.monotonic() - saved, 1))
    time.sleep(3)
print(json.dumps(delays))

"""Succeeds when every page answers through the proxy, with every gateway connection open."""

from concurrent.futures import ThreadPoolExecutor

from client import call

with ThreadPoolExecutor(16) as pool:
    for answer in pool.map(lambda n: call("GET", f"/dashboard/store/{n}"), range(64)):
        assert len(answer) == 36
assert len(call("GET", "/dashboard/all/0")) == 20
assert len(call("GET", "/grid/0/2024")) == 360
print("Ready")

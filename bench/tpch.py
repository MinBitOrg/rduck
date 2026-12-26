"""Queries derived from TPC-H (S-4): the lake, and plain DuckDB reading the same files.

Start it with `bench/tpch.sh PROJECT SCALE`, which runs it inside the project's network.
These are not official TPC results.
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from typing import Any

from rattleduck_core import lake
from rattleduck_core.config import load_settings

TABLES = ("customer", "lineitem", "nation", "orders", "part", "partsupp", "region", "supplier")
WARM_RUNS = 5


def timed(conn: Any, sql: str) -> float:
    start = time.perf_counter()
    conn.execute(sql).fetchall()
    return time.perf_counter() - start


def main(scale: str) -> None:
    schema = f"tpch_{scale.replace('.', '_')}"
    settings = load_settings()
    with lake.connect(settings) as conn:
        conn.execute("load '/extensions/tpch.duckdb_extension'")
        found = conn.execute(
            "select count(*) from duckdb_tables() where database_name = 'lake' and schema_name = ?",
            [schema],
        ).fetchall()
        if found[0][0] < len(TABLES):
            conn.execute("attach '/tmp/tpch.duckdb' as local")
            conn.execute("use local")
            conn.execute(f"call dbgen(sf = {float(scale)})")
            conn.execute("use lake")
            conn.execute(f"create schema if not exists lake.{schema}")
            for table in TABLES:
                conn.execute(
                    f"create or replace table lake.{schema}.{table} as from local.main.{table}"
                )
            conn.execute("detach local")
        # DuckLake keeps very small tables in its catalog. Plain DuckDB needs them as files.
        conn.execute("call ducklake_flush_inlined_data('lake')")
        queries = conn.execute("from tpch_queries()").fetchall()
        files = {
            table: [
                row[0]
                for row in conn.execute(
                    f"select data_file from ducklake_list_files('lake', '{table}',"
                    f" schema => '{schema}')"
                ).fetchall()
            ]
            for table in TABLES
        }

    result: dict[str, Any] = {"scale": float(scale), "queries": {}}
    for target in ("lake", "plain_duckdb"):
        # A new connection has an empty cache, so each query's first run reads from storage.
        for number, sql in queries:
            with lake.connect(settings) as conn:
                if target == "lake":
                    conn.execute(f"use lake.{schema}")
                else:
                    conn.execute("use memory")
                    for table, paths in files.items():
                        listed = ", ".join(lake.quote(path) for path in paths)
                        conn.execute(f"create view {table} as from read_parquet([{listed}])")
                cold = timed(conn, sql)
                warm = [timed(conn, sql) for _ in range(WARM_RUNS)]
            result["queries"].setdefault(number, {})[target] = {
                "cold_s": round(cold, 4),
                "warm_s": [round(t, 4) for t in warm],
            }
    for target in ("lake", "plain_duckdb"):
        times = [query[target] for query in result["queries"].values()]
        result[f"{target}_total_s"] = {
            "cold": round(sum(t["cold_s"] for t in times), 2),
            "warm_median": round(sum(statistics.median(t["warm_s"]) for t in times), 2),
        }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main(sys.argv[1])

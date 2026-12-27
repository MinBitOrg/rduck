"""Installs DuckDB's extensions while the image is built."""

import gzip
import urllib.request
from pathlib import Path

import duckdb

with duckdb.connect() as conn:
    platform = conn.execute("pragma platform").fetchall()[0][0]
    for name in ("httpfs", "postgres_scanner", "ducklake", "quack"):
        url = f"https://extensions.duckdb.org/v{duckdb.__version__}/{platform}/{name}.duckdb_extension.gz"
        request = urllib.request.Request(url, headers={"User-Agent": "rattleduck-bench"})
        file = Path(f"/tmp/{name}.duckdb_extension")
        with urllib.request.urlopen(request, timeout=120) as response:
            file.write_bytes(gzip.decompress(response.read()))
        conn.execute(f"install '{file}'")
        conn.execute(f"load {name}")
        file.unlink()

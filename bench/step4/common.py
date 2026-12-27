"""Connections that the step 4 scripts share."""

import os

import duckdb

# libpq and asyncpg read the password from PGPASSWORD.
POSTGRES = "host=postgres user=postgres sslmode=verify-full sslrootcert=/certs/ca.crt"
SESSION = "step4-session"  # the load generator and the probe use this one


def lake(threads: int = 4, memory: str = "4GB") -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(config={"threads": threads, "memory_limit": memory})
    for name in ("httpfs", "postgres_scanner", "ducklake"):
        conn.execute(f"load {name}")
    conn.execute(
        f"create secret (type s3, key_id 'step4', secret '{os.environ['S3_SECRET']}',"
        " endpoint 'seaweedfs:8333', use_ssl false, url_style 'path', region 'us-east-1')"
    )
    conn.execute(
        f"attach 'ducklake:postgres:{POSTGRES} dbname=retail_lake' as lake (data_path 's3://lake/')"
    )
    return conn


def attach_app(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute(f"attach '{POSTGRES} dbname=app' as pg (type postgres, read_only)")

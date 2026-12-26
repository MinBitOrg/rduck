"""Access to the lake: DuckLake tables on S3-compatible storage, cataloged in PostgreSQL."""

from __future__ import annotations

import gzip
import shutil
import tempfile
import urllib.request
from collections.abc import Iterable
from pathlib import Path

import duckdb

from rattleduck_core import __version__
from rattleduck_core.config import Settings

EXTENSIONS = ("httpfs", "postgres_scanner", "ducklake")
EXTENSION_HOST = "https://extensions.duckdb.org"


def quote(value: str) -> str:
    """A SQL string literal."""
    return "'" + value.replace("'", "''") + "'"


def _dsn_value(value: str) -> str:
    """A value inside a libpq connection string."""
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def install_extensions(directory: Path | None = None, names: Iterable[str] = EXTENSIONS) -> None:
    """Download extensions over HTTPS and install them, so nothing is downloaded at run time.

    DuckDB's own INSTALL uses plain HTTP. It checks the signature either way, on load.
    """
    with duckdb.connect() as conn, tempfile.TemporaryDirectory() as tmp:
        if directory:
            conn.execute(f"set extension_directory = {quote(str(directory))}")
        platform = conn.execute("pragma platform").fetchall()[0][0]
        for name in names:
            file = Path(tmp) / f"{name}.duckdb_extension"
            # The site refuses Python's default User-Agent, so say who is asking.
            request = urllib.request.Request(  # noqa: S310
                f"{EXTENSION_HOST}/v{duckdb.__version__}/{platform}/{file.name}.gz",
                headers={"User-Agent": f"rattleduck/{__version__}"},
            )
            with (
                urllib.request.urlopen(request, timeout=120) as response,  # noqa: S310
                gzip.open(response) as source,
                file.open("wb") as target,
            ):
                shutil.copyfileobj(source, target)
            conn.execute(f"install {quote(str(file))}")
            conn.execute(f"load {name}")


def connect(settings: Settings) -> duckdb.DuckDBPyConnection:
    """A DuckDB connection with the lake attached as `lake` and selected."""
    pg, s3, secrets = settings.profile.postgres, settings.profile.storage, settings.secrets
    conn = duckdb.connect(config={"autoinstall_known_extensions": False})
    for name in EXTENSIONS:
        conn.execute(f"load {name}")
    conn.execute(
        f"create secret (type s3, key_id {quote(secrets.s3_key_id)},"
        f" secret {quote(secrets.s3_secret)}, endpoint {quote(s3.endpoint)},"
        f" region {quote(s3.region)}, use_ssl {s3.use_ssl}, url_style 'path')"
    )
    dsn = (
        f"host={_dsn_value(pg.host)} port={pg.port} dbname={_dsn_value(pg.lake_database)}"
        f" user={_dsn_value(pg.lake_user)} password={_dsn_value(secrets.lake_db_password)}"
    )
    conn.execute(
        f"attach {quote('ducklake:postgres:' + dsn)} as lake"
        f" (data_path {quote(f's3://{s3.bucket}/')})"
    )
    conn.execute("use lake")
    return conn

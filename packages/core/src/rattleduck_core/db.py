"""PostgreSQL connections and migrations."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import asyncpg

from rattleduck_core.config import Settings

FRAMEWORK_MIGRATIONS = Path(__file__).parent / "migrations"
_MIGRATION_LOCK = 0x72_64_75_63_6B  # "rduck"


class MigrationError(Exception):
    """A migration cannot be applied safely."""


def _decode_json(text: str) -> Any:
    return json.loads(text, parse_float=Decimal)


async def _prepare(conn: Any) -> None:
    # Money must not pass through a float on its way out of a jsonb column.
    await conn.set_type_codec(
        "jsonb", schema="pg_catalog", encoder=json.dumps, decoder=_decode_json
    )


async def connect(settings: Settings) -> Any:
    conn = await asyncpg.connect(**settings.app_dsn, timeout=10)
    await _prepare(conn)
    return conn


async def create_pool(settings: Settings, *, min_size: int = 2, max_size: int = 10) -> Any:
    return await asyncpg.create_pool(
        **settings.app_dsn,
        min_size=min_size,
        max_size=max_size,
        timeout=10,
        command_timeout=30,
        init=_prepare,
    )


def sql_files(directory: Path) -> list[Path]:
    return sorted(directory.glob("*.sql"))


async def migrate(conn: Any, stream: str, directory: Path) -> list[str]:
    """Apply the `*.sql` files in `directory` that this database has not seen, in name order.

    Each file runs in its own transaction. A lock makes it safe to start two copies at once.
    A file that was applied before and has changed since is refused.
    """
    applied: list[str] = []
    await conn.execute("select pg_advisory_lock($1)", _MIGRATION_LOCK)
    try:
        await conn.execute(
            """
            create schema if not exists rattleduck;
            create table if not exists rattleduck.migration (
              stream text not null,
              name text not null,
              checksum text not null,
              applied_at timestamptz not null default now(),
              primary key (stream, name)
            )
            """
        )
        rows = await conn.fetch(
            "select name, checksum from rattleduck.migration where stream = $1", stream
        )
        seen = {row["name"]: row["checksum"] for row in rows}
        for path in sql_files(directory):
            sql = path.read_text()
            checksum = hashlib.sha256(sql.encode()).hexdigest()
            if path.name in seen:
                if seen[path.name] != checksum:
                    raise MigrationError(
                        f"{path.name} changed after it was applied. "
                        "Undo the change and add a new migration instead."
                    )
                continue
            async with conn.transaction():
                await conn.execute(sql)
                await conn.execute(
                    "insert into rattleduck.migration (stream, name, checksum) values ($1, $2, $3)",
                    stream,
                    path.name,
                    checksum,
                )
            applied.append(path.name)
    finally:
        await conn.execute("select pg_advisory_unlock($1)", _MIGRATION_LOCK)
    return applied


async def migrate_all(conn: Any, settings: Settings) -> list[str]:
    done = await migrate(conn, "rattleduck", FRAMEWORK_MIGRATIONS)
    return done + await migrate(conn, "project", settings.root / settings.file.setup.migrations)

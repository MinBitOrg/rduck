"""Jobs that prepare a project and keep the app's copy of lake data current.

Each one also runs as a plain command, see `rduck job --help`.
"""

from __future__ import annotations

import asyncio
import importlib
import logging
import os
import sys
from collections.abc import Awaitable, Callable
from typing import Any, cast

from rattleduck_core import db, lake
from rattleduck_core.config import ConfigError, CopyTable, Settings
from rattleduck_core.retail import Retail

log = logging.getLogger("rattleduck.jobs")

_SETUP_LOCK = 0x72_64_75_63_6C


class JobError(Exception):
    """A job failed. The message says which part."""


SeedFunction = Callable[[Any, Settings, Retail], Awaitable[None]]


async def setup(settings: Settings) -> None:
    """Bring the databases and the lake to the state the app needs. Safe to repeat.

    What has finished before is skipped, except new migrations. If the first run is
    interrupted, the next one continues with the step that did not finish.
    """
    conn = await db.connect(settings)
    try:
        await conn.execute("select pg_advisory_lock($1)", _SETUP_LOCK)
        for name in await db.migrate_all(conn, settings):
            log.info("applied migration %s", name)

        data = Retail(settings.file.data.seed, settings.file.data.size)
        if not await _finished(conn, "lake"):
            log.info("generating %s sales lines", f"{data.sales_lines:,}")
            await asyncio.to_thread(load_raw, settings, data)
            await _finish(conn, "lake", data.description)
        if settings.file.setup.seed and not await _finished(conn, "app"):
            log.info("filling the app tables")
            seed = _load_function(settings, settings.file.setup.seed)
            async with conn.transaction():
                await seed(conn, settings, data)
                await _finish(conn, "app", data.description)
        if not await _finished(conn, "build"):
            await build(settings)
            await _finish(conn, "build", "dbt build")
    finally:
        await conn.close()  # also releases the lock


async def _finished(conn: Any, step: str) -> bool:
    found = await conn.fetchval("select true from rattleduck.setup_step where name = $1", step)
    return found is not None


async def _finish(conn: Any, step: str, detail: str) -> None:
    await conn.execute(
        "insert into rattleduck.setup_step (name, detail) values ($1, $2)", step, detail
    )


def _load_function(settings: Settings, reference: str) -> SeedFunction:
    module_name, _, function = reference.partition(":")
    if str(settings.root) not in sys.path:
        sys.path.insert(0, str(settings.root))
    try:
        return cast(SeedFunction, getattr(importlib.import_module(module_name), function))
    except (ImportError, AttributeError) as error:
        raise ConfigError(f"Cannot load '{reference}' from [setup] seed: {error}") from error


def load_raw(settings: Settings, data: Retail) -> None:
    """Load the generated source tables into the lake's `raw` schema."""
    with lake.connect(settings) as conn:
        conn.execute("create schema if not exists lake.raw")
        data.load_sales(conn, "lake.raw.sales")


async def build(settings: Settings) -> None:
    """Run dbt, then copy the tables the app shows to PostgreSQL."""
    directory = settings.root / settings.file.setup.dbt
    # The environment already carries what profiles.yml reads, so plain `dbt build` in this
    # directory does the same.
    process = await asyncio.create_subprocess_exec(
        "dbt",
        "build",
        cwd=directory,
        env={**os.environ, "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"},
    )
    if await process.wait() != 0:
        raise JobError("dbt build failed. Its own output above says why.")
    for table in settings.file.copy_tables:
        rows = await copy_table(settings, table)
        log.info("copied %s rows from %s to %s", f"{rows:,}", table.source, table.target)


async def copy_table(settings: Settings, table: CopyTable) -> int:
    """Replace a PostgreSQL table with the current rows of a lake table.

    Readers see the old rows until the copy commits, and never a mix.
    """
    columns = ", ".join(f'"{column}"' for column in table.columns)
    rows = await asyncio.to_thread(_read_lake, settings, f"select {columns} from {table.source}")
    schema, _, name = table.target.partition(".")
    conn = await db.connect(settings)
    try:
        async with conn.transaction():
            # Two copies at once would otherwise both delete and then collide on insert.
            await conn.execute(f"lock table {table.target} in share row exclusive mode")
            await conn.execute(f"delete from {table.target}")
            await conn.copy_records_to_table(
                name, schema_name=schema, records=rows, columns=list(table.columns)
            )
        await conn.execute(f"analyze {table.target}")
    finally:
        await conn.close()
    return len(rows)


def _read_lake(settings: Settings, query: str) -> list[tuple[Any, ...]]:
    with lake.connect(settings) as conn:
        return conn.execute(query).fetchall()

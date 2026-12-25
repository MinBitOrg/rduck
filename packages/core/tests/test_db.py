import asyncio
from pathlib import Path

import pytest

from rattleduck_core import db
from rattleduck_core.config import Settings


async def test_migrations_run_once_and_in_order(settings: Settings, tmp_path: Path) -> None:
    (tmp_path / "0002_b.sql").write_text("insert into numbers values (2);")
    (tmp_path / "0001_a.sql").write_text("create table numbers (n int);")
    conn = await db.connect(settings)
    assert await db.migrate(conn, "test", tmp_path) == ["0001_a.sql", "0002_b.sql"]
    assert await db.migrate(conn, "test", tmp_path) == []
    assert await conn.fetchval("select count(*) from numbers") == 1
    await conn.close()


async def test_a_changed_migration_is_refused(settings: Settings, tmp_path: Path) -> None:
    file = tmp_path / "0001_a.sql"
    file.write_text("create table numbers (n int);")
    conn = await db.connect(settings)
    await db.migrate(conn, "test", tmp_path)
    file.write_text("create table numbers (n bigint);")
    with pytest.raises(db.MigrationError, match="0001_a"):
        await db.migrate(conn, "test", tmp_path)
    await conn.close()


async def test_a_failed_migration_leaves_nothing(settings: Settings, tmp_path: Path) -> None:
    (tmp_path / "0001_a.sql").write_text("create table numbers (n int); select 1 / 0;")
    conn = await db.connect(settings)
    with pytest.raises(Exception, match="division by zero"):
        await db.migrate(conn, "test", tmp_path)
    assert await conn.fetchval("select to_regclass('numbers')") is None
    await conn.close()


@pytest.mark.req("SCA-1")
async def test_two_servers_can_start_at_once(settings: Settings) -> None:
    first, second = await db.connect(settings), await db.connect(settings)
    done = await asyncio.gather(db.migrate_all(first, settings), db.migrate_all(second, settings))
    assert sorted(len(names) for names in done)[0] == 0
    await first.close()
    await second.close()

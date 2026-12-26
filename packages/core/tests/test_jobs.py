"""The setup and build jobs, against real PostgreSQL, SeaweedFS and dbt."""

from __future__ import annotations

import shutil
import subprocess
import time
import urllib.request
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import asyncpg
import pytest

from conftest import TEMPLATE
from rattleduck_core import checker, db, jobs, lake
from rattleduck_core.config import ConfigError, CopyTable, Data, Secrets, Settings

SEAWEEDFS_IMAGE = "chrislusf/seaweedfs:4.59"
KEY, SECRET = "testkey", "testsecret"


@pytest.fixture(scope="session")
def storage() -> Iterator[str]:
    """The address of an S3 server that has the bucket `lake`."""
    lake.install_extensions()
    container = subprocess.run(
        ["docker", "run", "-d", "--rm", "-p", "127.0.0.1::8333", "--tmpfs", "/data",
         "-e", f"AWS_ACCESS_KEY_ID={KEY}", "-e", f"AWS_SECRET_ACCESS_KEY={SECRET}",
         SEAWEEDFS_IMAGE, "mini", "-dir=/data", "-bucket=lake", "-admin.ui=false",
         "-webdav=false"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip
    try:
        address = subprocess.run(
            ["docker", "port", container, "8333"], check=True, capture_output=True, text=True
        ).stdout.split()[0]
        for _ in range(150):
            try:
                urllib.request.urlopen(f"http://{address}/healthz", timeout=2)
                break
            except OSError:
                time.sleep(0.2)
        yield address
    finally:
        subprocess.run(["docker", "rm", "-f", container], check=False, capture_output=True)


@pytest.fixture
async def project(
    settings: Settings, storage: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Settings]:
    """A copy of the template with little data, an empty database and an empty lake."""
    root = tmp_path / "project"
    shutil.copytree(TEMPLATE, root, ignore=shutil.ignore_patterns("node_modules", "dist"))
    pg = settings.profile.postgres
    catalog = f"lake_{uuid.uuid4().hex}"
    admin = await asyncpg.connect(host=pg.host, port=pg.port, user="postgres", password="postgres")
    await admin.execute(f"create database {catalog}")
    secrets = {
        "RDUCK_APP_DB_PASSWORD": "postgres",
        "RDUCK_LAKE_DB_PASSWORD": "postgres",
        "RDUCK_S3_KEY_ID": KEY,
        "RDUCK_S3_SECRET": SECRET,
    }
    for name, value in {
        **secrets,
        "RDUCK_DEMO_PASSWORD": "demo password 123",
        "RDUCK_S3_ENDPOINT": storage,
        "RDUCK_LAKE_DB_HOST": pg.host,
        "RDUCK_LAKE_DB_PORT": str(pg.port),
    }.items():
        monkeypatch.setenv(name, value)
    # dbt takes the catalog's name from profiles.yml, where a project has it written out.
    profiles = root / "dbt" / "profiles.yml"
    profiles.write_text(
        profiles.read_text().replace("dbname=lake user=lake", f"dbname={catalog} user=postgres")
    )
    profile = settings.profile.model_copy(
        update={
            "postgres": pg.model_copy(update={"lake_database": catalog, "lake_user": "postgres"}),
            "storage": settings.profile.storage.model_copy(update={"endpoint": storage}),
        }
    )
    file = settings.file.model_copy(update={"data": Data(size="tiny", seed=7)})
    yield replace(settings, root=root, file=file, profile=profile, secrets=Secrets(secrets))
    await admin.execute(f"drop database {catalog} with (force)")
    await admin.close()


async def count(project: Settings, table: str) -> int:
    conn = await db.connect(project)
    try:
        return int(await conn.fetchval(f"select count(*) from {table}"))
    finally:
        await conn.close()


@pytest.mark.req("GEN-1", "DBT-1")
async def test_setup_fills_everything_once(
    project: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The first try stops halfway, as if the machine was switched off.
    async def crash(_: Any) -> None:
        raise jobs.JobError("switched off")

    with monkeypatch.context() as patch:
        patch.setattr(jobs, "build", crash)
        with pytest.raises(jobs.JobError):
            await jobs.setup(project)
    await jobs.setup(project)
    copied = await count(project, "app.monthly_sales")
    assert copied > 10_000
    assert await count(project, "app.target") == 216_000

    def twice(*_: Any) -> None:
        raise AssertionError("this step has finished before")

    monkeypatch.setattr(jobs, "load_raw", twice)
    monkeypatch.setattr(jobs, "build", twice)
    await jobs.setup(project)

    with lake.connect(project) as conn:
        (raw, monthly), *_ = conn.execute(
            "select (select sum(quantity * unit_price) from raw.sales),"
            " (select sum(revenue) from analytics.monthly_sales)"
        ).fetchall()
    assert raw == monthly
    conn = await db.connect(project)
    assert await conn.fetchval("select sum(revenue) from app.monthly_sales") == raw
    assert await conn.fetchval("select count(*) from rattleduck.app_user") == 4
    assert await checker.check(conn, await checker.find_tables(conn)) == []
    await conn.close()

    # A copy that fails halfway leaves the rows that were there.
    broken = CopyTable(
        source="analytics.monthly_sales", target="app.monthly_sales", columns=("store_id",)
    )
    with pytest.raises(asyncpg.NotNullViolationError):
        await jobs.copy_table(project, broken)
    assert await count(project, "app.monthly_sales") == copied


async def test_a_failing_model_stops_the_build(project: Settings) -> None:
    (project.root / "dbt" / "models" / "monthly_sales.sql").write_text("select nonsense")
    with pytest.raises(jobs.JobError, match="dbt build failed"):
        await jobs.build(project)


async def test_a_wrong_seed_reference_is_explained(project: Settings) -> None:
    setup = project.file.setup.model_copy(update={"seed": "app.seed:nothing"})
    broken = replace(project, file=project.file.model_copy(update={"setup": setup}))
    with pytest.raises(ConfigError, match=r"app\.seed:nothing"):
        await jobs.setup(broken)


def test_strings_are_quoted() -> None:
    assert lake.quote("it's") == "'it''s'"

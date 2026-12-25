"""A PostgreSQL server for the tests, and an app on an empty database for each test.

Set RDUCK_TEST_POSTGRES to `host:port` to use a running server whose superuser is `postgres`
with password `postgres`. Otherwise a container is started and removed again.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import asyncpg
import httpx
import pytest

from rattleduck_api.accounts import Role, create_user
from rattleduck_core import db
from rattleduck_core.config import Secrets, Settings, read_config

ROOT = Path(__file__).parent
TEMPLATE = ROOT / "template"
sys.path.insert(0, str(TEMPLATE))

POSTGRES_IMAGE = "postgres:18.7-alpine"
PASSWORD = "correct horse battery"
JANUARY = date(2026, 1, 1)


@pytest.fixture(scope="session")
def postgres() -> Iterator[tuple[str, int]]:
    given = os.environ.get("RDUCK_TEST_POSTGRES")
    if given:
        host, _, port = given.partition(":")
        yield host, int(port or 5432)
        return
    container = subprocess.run(
        ["docker", "run", "-d", "--rm", "-e", "POSTGRES_PASSWORD=postgres", "-p", "127.0.0.1::5432",
         "--tmpfs", "/var/lib/postgresql", POSTGRES_IMAGE, "-c", "max_connections=300"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip
    try:
        mapped = subprocess.run(
            ["docker", "port", container, "5432"], check=True, capture_output=True, text=True
        ).stdout.split()[0]
        host, _, port = mapped.partition(":")
        asyncio.run(_wait_until_ready(host, int(port)))
        yield host, int(port)
    finally:
        subprocess.run(["docker", "rm", "-f", container], check=False, capture_output=True)


async def _wait_until_ready(host: str, port: int) -> None:
    good = 0
    for _ in range(300):
        try:
            conn = await asyncpg.connect(
                host=host, port=port, user="postgres", password="postgres", timeout=2
            )
            await conn.close()
            good += 1
            if good == 3:  # the image restarts the server once while it sets itself up
                return
        except (OSError, asyncpg.PostgresError, asyncpg.InterfaceError):
            good = 0
        await asyncio.sleep(0.2)
    raise RuntimeError("PostgreSQL did not start")


@pytest.fixture
async def settings(postgres: tuple[str, int]) -> AsyncIterator[Settings]:
    """Settings that point at a new, empty database."""
    host, port = postgres
    database = f"test_{uuid.uuid4().hex}"
    admin = await asyncpg.connect(host=host, port=port, user="postgres", password="postgres")
    await admin.execute(f"create database {database}")
    file = read_config(TEMPLATE)
    profile = file.profile["development"]
    server = profile.postgres.model_copy(
        update={"host": host, "port": port, "app_database": database, "app_user": "postgres"}
    )
    yield Settings(
        TEMPLATE,
        file,
        "development",
        profile.model_copy(update={"postgres": server}),
        Secrets({"RDUCK_APP_DB_PASSWORD": "postgres"}),
    )
    await admin.execute(f"drop database {database} with (force)")
    await admin.close()


@dataclass
class Shop:
    """The example app's database with two stores, two categories and three months."""

    settings: Settings
    conn: Any
    users: dict[str, int]


@pytest.fixture
async def shop(settings: Settings) -> AsyncIterator[Shop]:
    conn = await db.connect(settings)
    await db.migrate_all(conn, settings)
    await conn.execute(
        """
        insert into app.store values (1, 'North'), (2, 'South');
        insert into app.category values (1, 'Books'), (2, 'Toys');
        insert into app.target (store_id, category_id, month, amount)
          select s, c, date '2026-01-01' + make_interval(months => m), 1000
          from generate_series(1, 2) s, generate_series(1, 2) c, generate_series(0, 2) m;
        insert into app.target_history (store_id, category_id, month, version, new)
          select store_id, category_id, month, 1, jsonb_build_object('amount', amount)
          from app.target;
        insert into app.monthly_sales values (1, 1, '2026-01-01', 900.50);
        """
    )
    users = {}
    for name, role in (
        ("admin", Role.ADMIN),
        ("north", Role.EDITOR),
        ("north2", Role.EDITOR),
        ("south", Role.EDITOR),
        ("reader", Role.READER),
    ):
        user = await create_user(
            conn,
            email=f"{name}@example.com",
            display_name=name.title(),
            role=role,
            password=PASSWORD,
        )
        users[name] = user.id
    await conn.executemany(
        "insert into app.store_manager (user_id, store_id) values ($1, $2)",
        [(users["north"], 1), (users["north2"], 1), (users["south"], 2)],
    )
    yield Shop(settings, conn, users)
    await conn.close()


class Clients:
    """HTTP clients for the example app. Each one keeps its own cookies."""

    def __init__(self, app: Any) -> None:
        self.app = app
        self._open: list[httpx.AsyncClient] = []

    def anonymous(self) -> httpx.AsyncClient:
        transport = httpx.ASGITransport(app=self.app, raise_app_exceptions=False)
        client = httpx.AsyncClient(transport=transport, base_url="http://test")
        self._open.append(client)
        return client

    async def log_in(self, name: str) -> httpx.AsyncClient:
        client = self.anonymous()
        response = await client.post(
            "/api/auth/login", json={"email": f"{name}@example.com", "password": PASSWORD}
        )
        assert response.status_code == 200, response.text
        return client

    async def close(self) -> None:
        for client in self._open:
            await client.aclose()


@pytest.fixture
async def clients(shop: Shop) -> AsyncIterator[Clients]:
    from app import stores, targets
    from rattleduck_api.app import create_app

    app = create_app("Test", [stores.router, targets.router], settings=shop.settings)
    async with app.router.lifespan_context(app):
        clients = Clients(app)
        yield clients
        await clients.close()


def cell(store: int = 1, category: int = 1, month: date = JANUARY) -> dict[str, Any]:
    return {"store_id": store, "category_id": category, "month": month}


def amount(value: str) -> dict[str, Decimal]:
    return {"amount": Decimal(value)}

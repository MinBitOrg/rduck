"""Fills the app's tables the first time the project starts."""

import os
from typing import Any

from rattleduck_api.accounts import Role, create_user
from rattleduck_core.config import ConfigError, Settings
from rattleduck_core.retail import Retail

# Bruno and Carla manage the same store, so you can try what happens when both change a cell.
DEMO_USERS = (
    ("anna@example.com", "Anna Admin", Role.ADMIN, ()),
    ("bruno@example.com", "Bruno Manager", Role.EDITOR, (1,)),
    ("carla@example.com", "Carla Manager", Role.EDITOR, (1, 2)),
    ("dana@example.com", "Dana Analyst", Role.READER, ()),
)


async def fill(conn: Any, settings: Settings, data: Retail) -> None:
    await conn.copy_records_to_table("store", schema_name="app", records=data.stores())
    await conn.copy_records_to_table("category", schema_name="app", records=data.categories())
    await conn.copy_records_to_table(
        "target",
        schema_name="app",
        columns=["store_id", "category_id", "month", "amount"],
        records=data.targets(),
    )
    # The starting value is version 1 of the history, so replaying it gives the current state.
    await conn.execute(
        "insert into app.target_history (store_id, category_id, month, version, new, changed_at)"
        " select store_id, category_id, month, version, jsonb_build_object('amount', amount),"
        " updated_at from app.target"
    )
    if settings.profile.demo_users:
        await _add_demo_users(conn)


async def _add_demo_users(conn: Any) -> None:
    password = os.environ.get("RDUCK_DEMO_PASSWORD")
    if not password:
        raise ConfigError("demo_users is on, so RDUCK_DEMO_PASSWORD must be set")
    for email, name, role, stores in DEMO_USERS:
        user = await create_user(conn, email=email, display_name=name, role=role, password=password)
        await conn.executemany(
            "insert into app.store_manager (user_id, store_id) values ($1, $2)",
            [(user.id, store) for store in stores],
        )

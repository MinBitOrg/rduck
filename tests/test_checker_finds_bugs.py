"""Tests the checker itself. Each bug below breaks one rule, and the checker must say so.

The same traffic runs through the real API every time, so a bug is caught by what it does to
the data and not by how it was planted.
"""

import asyncio
from collections.abc import Callable
from typing import Any

import pytest

from app import targets
from conftest import TEMPLATE, Clients, Shop
from rattleduck_core import checker
from rattleduck_core.versioned import RowState, Saved, Stale, VersionedTable

URL = "/api/targets/{store}/1/2026-01-01"


async def run_traffic(clients: Clients) -> checker.Responses:
    """Three managers save the same two cells and use what each answer tells them."""
    saved: list[int] = []
    refused: list[int] = []

    async def manager(name: str, base: int) -> None:
        client = await clients.log_in(name)
        versions = {1: 1, 2: 1}
        for n in range(12):
            store = n % 2 + 1
            response = await client.put(
                URL.format(store=store),
                json={"amount": str(base + n)},
                headers={
                    "If-Match": f'"{versions[store]}"',
                    "Idempotency-Key": f"{name}-edit-{n}",
                },
            )
            body = response.json()
            if response.status_code == 200:
                saved.append(body["history_id"])
                versions[store] = body["version"]
            elif response.status_code == 412:
                refused.append(body["conflict_id"])
                versions[store] = body["current"]["version"]
            else:
                assert response.status_code == 403, response.text

    await asyncio.gather(manager("north", 100), manager("north2", 200), manager("south", 300))
    return checker.Responses(saved, refused)


async def find(shop: Shop, clients: Clients) -> set[str]:
    responses = await run_traffic(clients)
    assert responses.saved
    violations = await checker.check(
        shop.conn,
        await checker.find_tables(shop.conn),
        responses={"app.target": responses},
        project_checks=TEMPLATE / "checks",
    )
    return {v.rule.partition(":")[0] for v in violations}


async def test_correct_code_breaks_no_rule(shop: Shop, clients: Clients) -> None:
    assert await find(shop, clients) == set()


async def test_the_checker_finds_every_versioned_table(shop: Shop) -> None:
    (table,) = await checker.find_tables(shop.conn)
    assert (table.full_name, list(table.key), list(table.values)) == (
        "app.target",
        ["store_id", "category_id", "month"],
        ["amount"],
    )


class ForgetsHistory(VersionedTable):
    """Saves some edits without writing them down."""

    async def _accept(self, conn: Any, *args: Any) -> Saved:
        saved = await super()._accept(conn, *args)
        if saved.row.version % 3 == 0:
            await conn.execute("delete from app.target_history where id = $1", saved.history_id)
        return saved


class IgnoresVersions(VersionedTable):
    """Overwrites whatever is there and reuses the version the client sent: a lost update."""

    async def _refuse(self, conn: Any, key: Any, new: Any, user: int, had: int, now: Any) -> Any:
        await conn.execute(
            "update app.target set amount = $1 where store_id = $2 and category_id = $3"
            " and month = $4",
            new[0],
            *key,
        )
        return await super()._refuse(conn, key, new, user, had, now)


class RecordsTheWrongValue(VersionedTable):
    """Writes the old value into the history as if it were the new one."""

    async def _accept(self, conn: Any, *args: Any) -> Saved:
        saved = await super()._accept(conn, *args)
        await conn.execute(
            "update app.target_history set new = old where id = $1", saved.history_id
        )
        return saved


class ForgetsConflicts(VersionedTable):
    """Answers 412 but does not keep what the user tried to save."""

    async def _refuse(self, conn: Any, *args: Any) -> Stale:
        stale = await super()._refuse(conn, *args)
        await conn.execute("delete from app.target_conflict where id = $1", stale.conflict_id)
        return stale


class StoresConflictsTwice(VersionedTable):
    async def _refuse(self, conn: Any, *args: Any) -> Stale:
        await super()._refuse(conn, *args)
        return await super()._refuse(conn, *args)


class ShowsTheWrongWinner(VersionedTable):
    """Tells the user that their own value won."""

    async def _refuse(
        self, conn: Any, key: Any, new: Any, user: int, had: int, now: RowState
    ) -> Stale:
        stale = await super()._refuse(conn, key, new, user, had, now)
        await conn.execute(
            "update app.target_conflict set current = tried where id = $1", stale.conflict_id
        )
        return stale


@pytest.mark.req("QUA-1")
@pytest.mark.parametrize(
    ("bug", "rule"),
    [
        (ForgetsHistory, "1"),
        (IgnoresVersions, "2"),
        (RecordsTheWrongValue, "2"),
        (ForgetsConflicts, "3"),
        (StoresConflictsTwice, "3"),
        (ShowsTheWrongWinner, "3"),
    ],
)
async def test_a_planted_bug_is_caught(
    shop: Shop,
    clients: Clients,
    monkeypatch: pytest.MonkeyPatch,
    bug: Callable[..., VersionedTable],
    rule: str,
) -> None:
    good = targets.TARGETS
    broken = bug(schema=good.schema, name=good.name, key=good.key, values=good.values)
    monkeypatch.setattr(targets, "TARGETS", broken)
    assert rule in await find(shop, clients)


@pytest.mark.req("IAM-6")
async def test_a_missing_permission_check_is_caught(
    shop: Shop, clients: Clients, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def anyone(*_: Any) -> bool:
        return True

    monkeypatch.setattr(targets, "may_edit_store", anyone)
    assert await find(shop, clients) == {"rule_6_own_store_only"}

import asyncio
from decimal import Decimal
from typing import Any

import pytest

from app.targets import TARGETS
from conftest import Shop, amount, cell
from rattleduck_core import checker, db
from rattleduck_core.versioned import IdempotencyKeyReused, RowNotFound, Saved, Stale


async def violations(conn: Any) -> list[checker.Violation]:
    return await checker.check(conn, [TARGETS])


@pytest.mark.req("API-2", "API-6")
async def test_an_accepted_write_raises_the_version_and_adds_history(shop: Shop) -> None:
    user = shop.users["north"]
    result = await TARGETS.save(
        shop.conn, key=cell(), expected_version=1, values=amount("1250.75"), user_id=user
    )

    assert isinstance(result, Saved)
    assert (result.row.version, result.row.values) == (2, amount("1250.75"))
    entries = await TARGETS.history(shop.conn, cell(), 10)
    assert [(e.version, e.old, e.new, e.user_id) for e in entries] == [
        (2, amount("1000.00"), amount("1250.75"), user),
        (1, None, amount("1000.00"), None),
    ]
    assert entries[0].changed_at == result.row.changed_at
    assert await TARGETS.get(shop.conn, cell()) == result.row
    assert await violations(shop.conn) == []


@pytest.mark.req("API-3", "API-7")
async def test_a_stale_write_changes_nothing_and_stores_a_conflict(shop: Shop) -> None:
    north, north2 = shop.users["north"], shop.users["north2"]
    won = await TARGETS.save(
        shop.conn, key=cell(), expected_version=1, values=amount("1100"), user_id=north
    )
    lost = await TARGETS.save(
        shop.conn, key=cell(), expected_version=1, values=amount("1300"), user_id=north2
    )

    assert isinstance(won, Saved)
    assert isinstance(lost, Stale)
    assert lost.current == won.row
    stored = await shop.conn.fetchrow("select * from app.target_conflict")
    assert stored["id"] == lost.conflict_id
    assert (stored["user_id"], stored["had_version"], stored["tried"]) == (
        north2,
        1,
        amount("1300"),
    )
    assert (stored["current_user_id"], stored["current_version"], stored["current"]) == (
        north,
        2,
        amount("1100.00"),
    )
    assert await violations(shop.conn) == []


async def test_a_version_from_the_future_is_refused_too(shop: Shop) -> None:
    result = await TARGETS.save(
        shop.conn,
        key=cell(),
        expected_version=99,
        values=amount("1"),
        user_id=shop.users["north"],
    )
    assert isinstance(result, Stale)


@pytest.mark.req("API-5")
async def test_repeating_a_request_returns_the_first_result(shop: Shop) -> None:
    async def save(value: str, version: int, key: str) -> Saved | Stale:
        return await TARGETS.save(
            shop.conn,
            key=cell(),
            expected_version=version,
            values=amount(value),
            user_id=shop.users["north"],
            idempotency_key=key,
        )

    first = await save("1100", 1, "first-key")
    stale = await save("1200", 1, "stale-key")
    await save("1300", 2, "third-key")
    # By now both answers describe the past, and a repeat must still give the same ones.
    again, stale_again = await save("1100", 1, "first-key"), await save("1200", 1, "stale-key")

    assert isinstance(first, Saved)
    assert again == Saved(first.history_id, first.row, replayed=True)
    assert isinstance(stale, Stale)
    assert stale_again == Stale(stale.conflict_id, 1, stale.current, replayed=True)
    with pytest.raises(IdempotencyKeyReused):
        await save("9999", 1, "first-key")
    current = await TARGETS.get(shop.conn, cell())
    assert current is not None
    assert (current.version, current.values) == (3, amount("1300.00"))
    assert await violations(shop.conn) == []


@pytest.mark.req("API-5")
async def test_a_key_belongs_to_one_user(shop: Shop) -> None:
    for version, name in ((1, "north"), (2, "north2")):
        result = await TARGETS.save(
            shop.conn,
            key=cell(),
            expected_version=version,
            values=amount("5"),
            user_id=shop.users[name],
            idempotency_key="same-key",
        )
        assert isinstance(result, Saved)
        assert not result.replayed


async def test_a_missing_row_leaves_the_key_unused(shop: Shop) -> None:
    for _ in range(2):
        with pytest.raises(RowNotFound):
            await TARGETS.save(
                shop.conn,
                key=cell(store=9),
                expected_version=1,
                values=amount("5"),
                user_id=shop.users["north"],
                idempotency_key="missing-row",
            )
    assert await TARGETS.get(shop.conn, cell(store=9)) is None
    assert await shop.conn.fetchval("select count(*) from rattleduck.idempotency") == 0


async def test_wrong_columns_are_a_programming_error(shop: Shop) -> None:
    with pytest.raises(ValueError, match="key columns"):
        await TARGETS.get(shop.conn, {"store_id": 1})
    with pytest.raises(ValueError, match="value columns"):
        await TARGETS.save(
            shop.conn, key=cell(), expected_version=1, values={"price": 1}, user_id=1
        )


@pytest.mark.req("API-3", "API-7", "GEN-3")
async def test_writers_on_the_same_row_never_lose_an_edit(shop: Shop) -> None:
    pool = await db.create_pool(shop.settings, max_size=16)
    results: list[Saved | Stale] = []

    async def writer(user: int, number: int) -> None:
        version = 1
        for n in range(25):
            async with pool.acquire() as conn:
                result = await TARGETS.save(
                    conn,
                    key=cell(),
                    expected_version=version,
                    values={"amount": Decimal(number * 1000 + n)},
                    user_id=user,
                    idempotency_key=f"writer-{number}-{n}",
                )
            results.append(result)
            version = (result.row if isinstance(result, Saved) else result.current).version

    users = [shop.users["north"], shop.users["north2"]]
    async with pool:
        await asyncio.gather(*(writer(users[n % 2], n) for n in range(16)))

    saved = [r.history_id for r in results if isinstance(r, Saved)]
    refused = [r.conflict_id for r in results if isinstance(r, Stale)]
    assert len(saved) + len(refused) == 400
    assert refused, "the writers never met, so this test showed nothing"
    responses = {"app.target": checker.Responses(saved, refused)}
    assert await checker.check(shop.conn, [TARGETS], responses=responses) == []


@pytest.mark.req("API-5")
async def test_the_same_request_twice_at_once_is_applied_once(shop: Shop) -> None:
    pool = await db.create_pool(shop.settings, max_size=8)

    async def save() -> Saved | Stale:
        async with pool.acquire() as conn:
            return await TARGETS.save(
                conn,
                key=cell(),
                expected_version=1,
                values=amount("7"),
                user_id=shop.users["north"],
                idempotency_key="impatient",
            )

    async with pool:
        results = await asyncio.gather(*(save() for _ in range(8)))
    assert sorted(r.replayed for r in results) == [False] + [True] * 7
    assert len({r.history_id for r in results if isinstance(r, Saved)}) == 1

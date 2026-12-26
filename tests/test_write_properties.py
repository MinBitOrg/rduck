"""Random sequences of saves, repeats, conflicts and crashes, compared with a simple model."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import asyncpg
import pytest
from hypothesis import HealthCheck, given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st

from app.targets import TARGETS
from conftest import Shop, cell
from rattleduck_core import checker, db
from rattleduck_core.versioned import Saved, Stale


class Crash(Exception):
    pass


class DyingConnection:
    """Loses its connection to PostgreSQL just before the given statement."""

    def __init__(self, conn: Any, before_statement: int) -> None:
        self._conn, self._left = conn, before_statement

    def transaction(self) -> Any:
        return self._conn.transaction()

    async def _call(self, method: str, *args: Any) -> Any:
        if self._left == 0:
            self._conn.terminate()
            raise Crash
        self._left -= 1
        return await getattr(self._conn, method)(*args)

    async def fetchrow(self, *args: Any) -> Any:
        return await self._call("fetchrow", *args)

    async def fetchval(self, *args: Any) -> Any:
        return await self._call("fetchval", *args)

    async def execute(self, *args: Any) -> Any:
        return await self._call("execute", *args)


@dataclass(frozen=True)
class Step:
    user: str
    store: int
    category: int
    cents: int
    behind: int
    """How many versions old the client's copy is. 0 is up to date."""
    crash_before: int | None
    repeats: int


steps = st.builds(
    Step,
    user=st.sampled_from(["north", "north2"]),
    store=st.integers(1, 2),
    category=st.integers(1, 2),
    cents=st.integers(0, 10**14 - 1),
    behind=st.sampled_from([0, 0, 0, 1, 2]),
    crash_before=st.one_of(st.none(), st.integers(0, 3)),
    repeats=st.integers(0, 2),
)


@pytest.mark.req("API-2", "API-3", "API-5", "API-6", "API-7")
@hypothesis_settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(plan=st.lists(steps, min_size=1, max_size=12))
async def test_any_sequence_keeps_every_edit(shop: Shop, plan: list[Step]) -> None:
    await shop.conn.execute(
        "truncate app.target_conflict, rattleduck.idempotency;"
        "delete from app.target_history where version > 1;"
        "update app.target set amount = 1000, version = 1, updated_by = null"
    )
    model = {(s, c): (1, Decimal("1000.00")) for s in (1, 2) for c in (1, 2)}
    saved: list[int] = []
    refused: list[int] = []

    for number, step in enumerate(plan):
        version, _ = model[step.store, step.category]
        value = Decimal(step.cents).scaleb(-2)
        request: dict[str, Any] = {
            "key": cell(step.store, step.category),
            "expected_version": version + 1 if step.behind == 2 else version - step.behind,
            "values": {"amount": value},
            "user_id": shop.users[step.user],
            "idempotency_key": f"request-{number}",
        }
        if step.crash_before is not None:
            conn = await db.connect(shop.settings)
            # asyncpg may replace our error with its own when it finds the connection closed.
            with pytest.raises((Crash, asyncpg.InterfaceError)):
                await TARGETS.save(DyingConnection(conn, step.crash_before), **request)
            current = await TARGETS.get(shop.conn, request["key"])
            assert current is not None
            assert current.version == version, "a crash must leave nothing behind"

        first = await TARGETS.save(shop.conn, **request)
        assert not first.replayed
        for _ in range(step.repeats):
            again = await TARGETS.save(shop.conn, **request)
            assert again.replayed
            assert type(again) is type(first)

        if step.behind == 0:
            assert isinstance(first, Saved)
            model[step.store, step.category] = (version + 1, value)
            saved.append(first.history_id)
        else:
            assert isinstance(first, Stale)
            refused.append(first.conflict_id)

    for (store, category), (version, value) in model.items():
        current = await TARGETS.get(shop.conn, cell(store, category))
        assert current is not None
        assert (current.version, current.values["amount"]) == (version, value)
    responses = {"app.target": checker.Responses(saved, refused)}
    assert await checker.check(shop.conn, [TARGETS], responses=responses) == []

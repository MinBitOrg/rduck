"""Writes to tables where nobody's edit may be lost.

A versioned table `target` comes with two more, written in the same transaction:

- `target_history` gets one row per accepted write: who, when, the old value and the new one.
- `target_conflict` gets one row per refused write: who, when, the version they had, the value
  they tried and the value that won.

The three tables are plain SQL in the project's migrations. See `template/migrations`.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any


class RowNotFound(Exception):
    """There is no row with this key."""


class IdempotencyKeyReused(Exception):
    """The key was used before for a different request."""


@dataclass(frozen=True)
class RowState:
    version: int
    values: Mapping[str, Any]
    changed_by: int | None
    changed_at: datetime


@dataclass(frozen=True)
class Saved:
    history_id: int
    row: RowState
    replayed: bool = False


@dataclass(frozen=True)
class Stale:
    """The row had moved on. `current` is the value that won."""

    conflict_id: int
    had_version: int
    current: RowState
    replayed: bool = False


@dataclass(frozen=True)
class HistoryEntry:
    id: int
    version: int
    old: Mapping[str, Any] | None
    new: Mapping[str, Any]
    user_id: int | None
    changed_at: datetime


@dataclass(frozen=True)
class VersionedTable:
    """`key` and `values` map column names to their PostgreSQL types.

    Names and types go into SQL as written, so they must be constants in the project's code.
    """

    schema: str
    name: str
    key: Mapping[str, str]
    values: Mapping[str, str]

    @property
    def full_name(self) -> str:
        return f"{self.schema}.{self.name}"

    def _match(self, first: int = 1) -> str:
        """`store_id = $1::int and ...`, one parameter per key column."""
        return " and ".join(
            f"{column} = ${index}::{kind}"
            for index, (column, kind) in enumerate(self.key.items(), first)
        )

    def _json(self) -> str:
        """The value columns as one jsonb object."""
        return "jsonb_build_object(" + ", ".join(f"'{c}', {c}" for c in self.values) + ")"

    def _json_params(self, first: int) -> str:
        parts = (
            f"'{column}', ${index}::{kind}"
            for index, (column, kind) in enumerate(self.values.items(), first)
        )
        return "jsonb_build_object(" + ", ".join(parts) + ")"

    def _key_values(self, key: Mapping[str, Any]) -> list[Any]:
        if key.keys() != self.key.keys():
            raise ValueError(f"{self.full_name} needs the key columns {list(self.key)}")
        return [key[column] for column in self.key]

    async def get(self, conn: Any, key: Mapping[str, Any]) -> RowState | None:
        row = await conn.fetchrow(
            f"select version, {self._json()} as vals, updated_by, updated_at"
            f" from {self.full_name} where {self._match()}",
            *self._key_values(key),
        )
        return _state(row) if row else None

    async def history(self, conn: Any, key: Mapping[str, Any], limit: int) -> list[HistoryEntry]:
        """Accepted writes to one row, newest first."""
        n = len(self.key)
        rows = await conn.fetch(
            f"select id, version, old, new, user_id, changed_at"
            f" from {self.full_name}_history where {self._match()}"
            f" order by version desc limit ${n + 1}",
            *self._key_values(key),
            limit,
        )
        return [HistoryEntry(**dict(row)) for row in rows]

    async def save(
        self,
        conn: Any,
        *,
        key: Mapping[str, Any],
        expected_version: int,
        values: Mapping[str, Any],
        user_id: int,
        idempotency_key: str | None = None,
    ) -> Saved | Stale:
        """Save `values` if the row still has `expected_version`, otherwise store a conflict.

        Everything happens in one transaction. After a crash or a dropped connection the caller
        can repeat the call with the same `idempotency_key`: if the first attempt went through,
        the repeat returns its result and writes nothing.
        """
        if values.keys() != self.values.keys():
            raise ValueError(f"{self.full_name} needs the value columns {list(self.values)}")
        key_values = self._key_values(key)
        new_values = [values[column] for column in self.values]
        async with conn.transaction():
            if idempotency_key is not None:
                request = repr((self.full_name, key_values, expected_version, new_values))
                earlier = await self._claim(
                    conn, user_id, idempotency_key, hashlib.sha256(request.encode()).digest()
                )
                if earlier is not None:
                    return earlier
            # The row lock makes other writers of this row wait until we commit.
            row = await conn.fetchrow(
                f"select version, {self._json()} as vals, updated_by, updated_at"
                f" from {self.full_name} where {self._match()} for update",
                *key_values,
            )
            if row is None:
                raise RowNotFound(self.full_name)
            current = _state(row)
            result: Saved | Stale
            if current.version == expected_version:
                result = await self._accept(conn, key_values, new_values, user_id)
                record_id, outcome = result.history_id, "saved"
            else:
                result = await self._refuse(
                    conn, key_values, new_values, user_id, expected_version, current
                )
                record_id, outcome = result.conflict_id, "stale"
            if idempotency_key is not None:
                await conn.execute(
                    "update rattleduck.idempotency set outcome = $3, record_id = $4"
                    " where user_id = $1 and key = $2",
                    user_id,
                    idempotency_key,
                    outcome,
                    record_id,
                )
            return result

    async def _accept(
        self, conn: Any, key_values: list[Any], new_values: list[Any], user_id: int
    ) -> Saved:
        n, m = len(key_values), len(new_values)
        columns = ", ".join(self.key)
        assignments = ", ".join(
            f"{column} = ${index}::{kind}"
            for index, (column, kind) in enumerate(self.values.items(), n + 1)
        )
        # clock_timestamp, not now(): a writer that waited for the lock would otherwise be
        # recorded as earlier than the edit it waited for.
        row = await conn.fetchrow(
            f"""
            with before as (
              select {self._json()} as old from {self.full_name} where {self._match()}
            ), changed as (
              update {self.full_name}
              set {assignments}, version = version + 1,
                  updated_by = ${n + m + 1}, updated_at = clock_timestamp()
              where {self._match()}
              returning {columns}, version, {self._json()} as new, updated_by, updated_at
            )
            insert into {self.full_name}_history
              ({columns}, version, old, new, user_id, changed_at)
            select {columns}, version, old, new, updated_by, updated_at from changed, before
            returning id, version, new as vals, user_id as updated_by, changed_at as updated_at
            """,
            *key_values,
            *new_values,
            user_id,
        )
        return Saved(row["id"], _state(row))

    async def _refuse(
        self,
        conn: Any,
        key_values: list[Any],
        new_values: list[Any],
        user_id: int,
        expected_version: int,
        current: RowState,
    ) -> Stale:
        n, m = len(key_values), len(new_values)
        columns = ", ".join(self.key)
        conflict_id = await conn.fetchval(
            f"""
            insert into {self.full_name}_conflict
              ({columns}, tried, user_id, had_version,
               current_version, current, current_user_id, current_changed_at)
            select {columns}, {self._json_params(n + 1)}, ${n + m + 1}::bigint,
                   ${n + m + 2}::bigint,
                   version, {self._json()}, updated_by, updated_at
            from {self.full_name} where {self._match()}
            returning id
            """,
            *key_values,
            *new_values,
            user_id,
            expected_version,
        )
        return Stale(conflict_id, expected_version, current)

    async def _claim(
        self, conn: Any, user_id: int, key: str, request_hash: bytes
    ) -> Saved | Stale | None:
        """Reserve the key, or return what the first request with it produced.

        If that first request is still running, the insert waits for it to finish.
        """
        claimed = await conn.fetchval(
            "insert into rattleduck.idempotency (user_id, key, request_hash, table_name)"
            " values ($1, $2, $3, $4) on conflict do nothing returning true",
            user_id,
            key,
            request_hash,
            self.full_name,
        )
        if claimed:
            return None
        first = await conn.fetchrow(
            "select request_hash, outcome, record_id from rattleduck.idempotency"
            " where user_id = $1 and key = $2",
            user_id,
            key,
        )
        if first["request_hash"] != request_hash:
            raise IdempotencyKeyReused(key)
        if first["outcome"] == "saved":
            row = await conn.fetchrow(
                f"select version, new as vals, user_id as updated_by,"
                f" changed_at as updated_at from {self.full_name}_history where id = $1",
                first["record_id"],
            )
            return Saved(first["record_id"], _state(row), replayed=True)
        row = await conn.fetchrow(
            f"select had_version, current_version as version, current as vals,"
            f" current_user_id as updated_by, current_changed_at as updated_at"
            f" from {self.full_name}_conflict where id = $1",
            first["record_id"],
        )
        return Stale(first["record_id"], row["had_version"], _state(row), replayed=True)


def _state(row: Any) -> RowState:
    return RowState(row["version"], row["vals"], row["updated_by"], row["updated_at"])

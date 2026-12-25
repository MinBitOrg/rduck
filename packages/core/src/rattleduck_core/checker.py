"""Checks that no edit was lost, after any load, fault or upgrade test.

The rules are the ones in docs/design/05-quality-and-benchmarks.md. Release 0.1 covers these:

1. The number of accepted writes equals the number of version increases.
2. Replaying the history gives the current value of every row.
3. Every `412` response has one stored conflict, and every stored conflict has one response.
6. No request changes another store's targets. This rule belongs to the example app, so it is
   a query in the project's `checks` directory.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rattleduck_core.db import sql_files
from rattleduck_core.versioned import VersionedTable


@dataclass(frozen=True)
class Violation:
    rule: str
    detail: str


@dataclass(frozen=True)
class Responses:
    """What the clients were told: one id per distinct answer, repeats of a request left out."""

    saved: Sequence[int]
    refused: Sequence[int]


async def find_tables(conn: Any) -> list[VersionedTable]:
    """Every table that has a `_history` and a `_conflict` table beside it."""
    rows = await conn.fetch(
        """
        select n.nspname as schema, t.relname as name, h.oid as history,
               array_agg(a.attname order by a.attnum) as columns,
               array_agg(format_type(a.atttypid, a.atttypmod) order by a.attnum) as types,
               array_agg(a.attnum = any (p.conkey) order by a.attnum) as in_key
        from pg_class t
        join pg_namespace n on n.oid = t.relnamespace
        join pg_class h on h.relnamespace = n.oid and h.relname = t.relname || '_history'
        join pg_class c on c.relnamespace = n.oid and c.relname = t.relname || '_conflict'
        join pg_constraint p on p.conrelid = t.oid and p.contype = 'p'
        join pg_attribute a on a.attrelid = t.oid and a.attnum > 0 and not a.attisdropped
        where t.relkind = 'r' and h.relkind = 'r' and c.relkind = 'r'
        group by 1, 2, 3 order by 1, 2
        """
    )
    bookkeeping = {"version", "updated_by", "updated_at"}
    tables = []
    for row in rows:
        columns = list(zip(row["columns"], row["types"], row["in_key"], strict=True))
        tables.append(
            VersionedTable(
                schema=row["schema"],
                name=row["name"],
                key={name: kind for name, kind, in_key in columns if in_key},
                values={
                    name: kind
                    for name, kind, in_key in columns
                    if not in_key and name not in bookkeeping
                },
            )
        )
    return tables


async def check(
    conn: Any,
    tables: Iterable[VersionedTable],
    *,
    responses: Mapping[str, Responses] | None = None,
    project_checks: Path | None = None,
) -> list[Violation]:
    """Return every broken rule. An empty list means the data is right.

    All queries see one snapshot, so the check can also run while people are working.
    `responses` is what clients of each table were told, by full table name. Comparing only
    makes sense when the clients have stopped.
    """
    violations: list[Violation] = []
    async with conn.transaction(isolation="repeatable_read", readonly=True):
        for table in tables:
            violations += await _check_versions(conn, table)
            violations += await _check_replay(conn, table)
            violations += await _check_conflicts(conn, table)
            if responses is not None and table.full_name in responses:
                violations += await _check_responses(conn, table, responses[table.full_name])
        for path in sql_files(project_checks) if project_checks else []:
            rows = await conn.fetch(path.read_text())
            if rows:
                detail = f"{len(rows)} rows, the first is {dict(rows[0])}"
                violations.append(Violation(path.stem, detail))
    return violations


async def _check_versions(conn: Any, table: VersionedTable) -> list[Violation]:
    increases, accepted = await conn.fetchrow(
        f"select (select coalesce(sum(version - 1), 0) from {table.full_name}),"
        f" (select count(*) from {table.full_name}_history where version > 1)"
    )
    if increases == accepted:
        return []
    detail = f"{table.full_name} has {accepted} accepted writes and {increases} version increases"
    return [Violation("1: accepted writes equal version increases", detail)]


async def _check_replay(conn: Any, table: VersionedTable) -> list[Violation]:
    rule = "2: replaying the history gives the current value"
    key = ", ".join(table.key)
    broken = await conn.fetch(
        f"""
        select {key}, version from (
          select {key}, version, old, new,
                 row_number() over w as position,
                 lag(new) over w as previous
          from {table.full_name}_history
          window w as (partition by {key} order by version, id)
        ) h
        where version <> position or old is distinct from previous
        limit 5
        """
    )
    found = [Violation(rule, f"{table.full_name}_history has a gap at {dict(b)}") for b in broken]
    wrong = await conn.fetch(
        f"""
        select {key}, t.version as row_version, h.version as history_version
        from {table.full_name} t
        full join (
          select distinct on ({key}) {key}, version, new
          from {table.full_name}_history order by {key}, version desc, id desc
        ) h using ({key})
        where t.version is distinct from h.version or {table._json()} is distinct from h.new
        limit 5
        """
    )
    return found + [Violation(rule, f"{table.full_name} differs at {dict(w)}") for w in wrong]


async def _check_conflicts(conn: Any, table: VersionedTable) -> list[Violation]:
    """Each conflict must name a winner that really was the current value then."""
    match = " and ".join(f"h.{column} = c.{column}" for column in table.key)
    rows = await conn.fetch(
        f"""
        select c.id from {table.full_name}_conflict c
        left join {table.full_name}_history h on {match} and h.version = c.current_version
        where c.had_version = c.current_version or h.new is distinct from c.current
        limit 5
        """
    )
    rule = "3: each conflict has one response"
    return [
        Violation(rule, f"conflict {row['id']} in {table.full_name} shows a value that never won")
        for row in rows
    ]


async def _check_responses(
    conn: Any, table: VersionedTable, responses: Responses
) -> list[Violation]:
    found = []
    accepted = await conn.fetch(f"select id from {table.full_name}_history where version > 1")
    stored = await conn.fetch(f"select id from {table.full_name}_conflict")
    for rule, told, rows in (
        ("1: accepted writes equal version increases", responses.saved, accepted),
        ("3: each conflict has one response", responses.refused, stored),
    ):
        ids = [row["id"] for row in rows]
        if sorted(told) != sorted(ids):
            missing, extra = len(set(told) - set(ids)), len(set(ids) - set(told))
            detail = (
                f"clients got {len(told)} answers and {table.full_name} stored {len(ids)}:"
                f" {missing} answers were never stored, {extra} stored rows were never answered"
            )
            found.append(Violation(rule, detail))
    return found

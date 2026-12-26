"""Monthly sales targets: read them beside actual sales, and change them safely."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, BaseModel, Field

from app.stores import may_edit_store
from rattleduck_api.accounts import display_names
from rattleduck_api.auth import Connection, CurrentUser, current_user
from rattleduck_api.writes import WRITE_RESPONSES, ExpectedVersion, IdempotencyKey, etag
from rattleduck_core.versioned import (
    IdempotencyKeyReused,
    RowNotFound,
    RowState,
    Stale,
    VersionedTable,
)

TARGETS = VersionedTable(
    schema="app",
    name="target",
    key={"store_id": "int", "category_id": "int", "month": "date"},
    values={"amount": "numeric(14, 2)"},
)

router = APIRouter(prefix="/targets", tags=["targets"], dependencies=[Depends(current_user)])


def _first_of_month(value: date) -> date:
    if value.day != 1:
        raise ValueError("use the first day of the month")
    return value


# PostgreSQL's int. Anything larger cannot be the id of a store or category.
Id = Annotated[int, Path(ge=1, le=2**31 - 1)]
Month = Annotated[
    date, AfterValidator(_first_of_month), Path(description="The first day of the month")
]


class Person(BaseModel):
    id: int
    name: str


class Target(BaseModel):
    amount: Decimal
    version: int
    changed_by: Person | None = Field(description="Empty for the starting value")
    changed_at: datetime


class SavedTarget(Target):
    history_id: int


class TargetChange(BaseModel):
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class Conflict(BaseModel):
    """Someone else saved first. Nothing was changed."""

    detail: str = "Someone else changed this target after you read it"
    conflict_id: int
    current: Target


class Cell(BaseModel):
    category_id: int
    month: date
    amount: Decimal
    version: int
    actual: Decimal | None = Field(description="Sales in this month, empty if not loaded yet")


class HistoryItem(BaseModel):
    version: int
    old_amount: Decimal | None
    new_amount: Decimal
    changed_by: Person | None
    changed_at: datetime


async def _people(conn: Any, ids: set[int | None]) -> dict[int | None, Person]:
    names = await display_names(conn, {i for i in ids if i is not None})
    return {user_id: Person(id=user_id, name=name) for user_id, name in names.items()}


async def _target(conn: Any, row: RowState) -> Target:
    people = await _people(conn, {row.changed_by})
    return Target(
        amount=row.values["amount"],
        version=row.version,
        changed_by=people.get(row.changed_by),
        changed_at=row.changed_at,
    )


@router.get("")
async def list_targets(
    conn: Connection,
    store_id: Annotated[int, Query(ge=1, le=2**31 - 1)],
    year: Annotated[int, Query(ge=2000, le=2100)],
) -> list[Cell]:
    """One store's targets for a year, with actual sales beside them."""
    rows = await conn.fetch(
        # No sales in a month that has been loaded means zero, and not "unknown".
        "select t.category_id, t.month, t.amount, t.version,"
        " case when t.month <= (select max(month) from app.monthly_sales)"
        " then coalesce(s.revenue, 0) end as actual"
        " from app.target t"
        " left join app.monthly_sales s using (store_id, category_id, month)"
        " where t.store_id = $1 and t.month >= $2 and t.month < $3"
        " order by t.category_id, t.month",
        store_id,
        date(year, 1, 1),
        date(year + 1, 1, 1),
    )
    return [Cell.model_validate(dict(row)) for row in rows]


@router.get("/{store_id}/{category_id}/{month}", responses={404: {"description": "No target"}})
async def read_target(
    store_id: Id, category_id: Id, month: Month, conn: Connection, response: Response
) -> Target:
    """One target. Its version is also in the `ETag` header."""
    key = {"store_id": store_id, "category_id": category_id, "month": month}
    row = await TARGETS.get(conn, key)
    if row is None:
        raise HTTPException(404, "There is no such target")
    response.headers["ETag"] = etag(row.version)
    return await _target(conn, row)


@router.put(
    "/{store_id}/{category_id}/{month}",
    responses={**WRITE_RESPONSES, 412: {"model": Conflict, "description": "Someone saved first"}},
    response_model=SavedTarget,
)
async def save_target(
    store_id: Id,
    category_id: Id,
    month: Month,
    change: TargetChange,
    version: ExpectedVersion,
    idempotency_key: IdempotencyKey,
    user: CurrentUser,
    conn: Connection,
    response: Response,
) -> SavedTarget | JSONResponse:
    """Change a target, if nobody else changed it since you read it."""
    if not await may_edit_store(conn, user, store_id):
        raise HTTPException(403, "You can only change targets of a store you manage")
    try:
        result = await TARGETS.save(
            conn,
            key={"store_id": store_id, "category_id": category_id, "month": month},
            expected_version=version,
            values={"amount": change.amount},
            user_id=user.id,
            idempotency_key=idempotency_key,
        )
    except RowNotFound:
        raise HTTPException(404, "There is no such target") from None
    except IdempotencyKeyReused:
        raise HTTPException(422, "This idempotency key was used for another request") from None

    if result.replayed:
        response.headers["Idempotency-Replayed"] = "true"
    if isinstance(result, Stale):
        body = Conflict(conflict_id=result.conflict_id, current=await _target(conn, result.current))
        headers = {**response.headers, "ETag": etag(result.current.version)}
        headers.pop("content-length", None)
        return JSONResponse(body.model_dump(mode="json"), status_code=412, headers=headers)
    response.headers["ETag"] = etag(result.row.version)
    target = await _target(conn, result.row)
    return SavedTarget(**target.model_dump(), history_id=result.history_id)


@router.get("/{store_id}/{category_id}/{month}/history")
async def read_history(
    store_id: Id,
    category_id: Id,
    month: Month,
    conn: Connection,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> list[HistoryItem]:
    """Who changed this target, newest first. The last entry is the starting value."""
    key = {"store_id": store_id, "category_id": category_id, "month": month}
    entries = await TARGETS.history(conn, key, limit)
    people = await _people(conn, {entry.user_id for entry in entries})
    return [
        HistoryItem(
            version=entry.version,
            old_amount=entry.old["amount"] if entry.old else None,
            new_amount=entry.new["amount"],
            changed_by=people.get(entry.user_id),
            changed_at=entry.changed_at,
        )
        for entry in entries
    ]

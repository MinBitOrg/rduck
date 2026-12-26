"""Stores, categories, and who may edit which store."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from rattleduck_api.accounts import Role, User
from rattleduck_api.auth import Connection, CurrentUser, current_admin, current_user

router = APIRouter(tags=["stores"], dependencies=[Depends(current_user)])


class Store(BaseModel):
    id: int
    name: str
    can_edit: bool


class Category(BaseModel):
    id: int
    name: str


async def may_edit_store(conn: Any, user: User, store_id: int) -> bool:
    """Admins edit every store, editors only the ones they manage, readers none."""
    if user.role is Role.ADMIN:
        return True
    if user.role is not Role.EDITOR:
        return False
    found = await conn.fetchval(
        "select true from app.store_manager where user_id = $1 and store_id = $2",
        user.id,
        store_id,
    )
    return found is not None


@router.get("/stores")
async def list_stores(conn: Connection, user: CurrentUser) -> list[Store]:
    """All stores, the ones you may edit first."""
    rows = await conn.fetch(
        "select s.id, s.name, $2 = 'admin' or ($2 = 'editor' and m.user_id is not null) as can_edit"
        " from app.store s"
        " left join app.store_manager m on m.store_id = s.id and m.user_id = $1"
        " order by m.user_id is null, s.id",
        user.id,
        user.role.value,
    )
    return [Store.model_validate(dict(row)) for row in rows]


@router.get("/categories")
async def list_categories(conn: Connection) -> list[Category]:
    rows = await conn.fetch("select id, name from app.category order by id")
    return [Category.model_validate(dict(row)) for row in rows]


@router.put("/users/{user_id}/stores", tags=["users"], dependencies=[Depends(current_admin)])
async def assign_stores(user_id: int, store_ids: set[int], conn: Connection) -> set[int]:
    """Replace the list of stores that a manager may edit."""
    async with conn.transaction():
        # Locks the user, so that two admins cannot mix their lists.
        if not await conn.fetchval(
            "select true from rattleduck.app_user where id = $1 for update", user_id
        ):
            raise HTTPException(404, "No such user")
        known = await conn.fetchval(
            "select count(*) from app.store where id = any ($1::int[])", list(store_ids)
        )
        if known != len(store_ids):
            raise HTTPException(422, "One of these stores does not exist")
        await conn.execute("delete from app.store_manager where user_id = $1", user_id)
        await conn.executemany(
            "insert into app.store_manager (user_id, store_id) values ($1, $2)",
            [(user_id, store_id) for store_id in store_ids],
        )
    return store_ids

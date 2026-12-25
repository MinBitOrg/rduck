"""User administration. Every route here needs the admin role."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from rattleduck_api import accounts
from rattleduck_api.accounts import Role
from rattleduck_api.auth import Connection, UserInfo, current_admin

router = APIRouter(prefix="/users", tags=["users"], dependencies=[Depends(current_admin)])

_password = Field(min_length=accounts.MIN_PASSWORD_LENGTH, max_length=accounts.MAX_PASSWORD_LENGTH)


class NewUser(BaseModel):
    email: str = Field(max_length=254, pattern=r"^\s*[^@\s]+@[^@\s]+\s*$")
    display_name: str = Field(min_length=1, max_length=100)
    role: Role = Role.READER
    password: str = _password


class UserChange(BaseModel):
    role: Role | None = None
    disabled: bool | None = None


class NewPassword(BaseModel):
    password: str = _password


@router.get("")
async def list_users(conn: Connection) -> list[UserInfo]:
    return [UserInfo.of(user) for user in await accounts.list_users(conn)]


@router.post("", status_code=201)
async def create_user(body: NewUser, conn: Connection) -> UserInfo:
    try:
        user = await accounts.create_user(
            conn,
            email=body.email,
            display_name=body.display_name,
            role=body.role,
            password=body.password,
        )
    except accounts.EmailTaken:
        raise HTTPException(409, "Another account uses this email") from None
    return UserInfo.of(user)


@router.patch("/{user_id}")
async def change_user(user_id: int, body: UserChange, conn: Connection) -> UserInfo:
    """Change a role, or disable the account. Disabling ends the user's sessions."""
    try:
        return UserInfo.of(
            await accounts.update_user(conn, user_id, role=body.role, disabled=body.disabled)
        )
    except accounts.UserNotFound:
        raise HTTPException(404, "No such user") from None


@router.put("/{user_id}/password", status_code=204)
async def reset_password(user_id: int, body: NewPassword, conn: Connection) -> None:
    """Set a new password. The user's sessions end."""
    try:
        await accounts.set_password(conn, user_id, body.password)
    except accounts.UserNotFound:
        raise HTTPException(404, "No such user") from None


@router.delete("/{user_id}", status_code=204)
async def erase_user(user_id: int, conn: Connection) -> None:
    """Erase a person's details. Their edits stay in the history under a number."""
    try:
        await accounts.erase_user(conn, user_id)
    except accounts.UserNotFound:
        raise HTTPException(404, "No such user") from None

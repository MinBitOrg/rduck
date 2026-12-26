"""Login routes, and the dependencies that protect every other route."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from rattleduck_api import accounts
from rattleduck_api.accounts import Role, User

COOKIE = "rduck_session"


async def connection(request: Request) -> AsyncIterator[Any]:
    async with request.app.state.pool.acquire() as conn:
        yield conn


Connection = Annotated[Any, Depends(connection)]
SessionToken = Annotated[str | None, Cookie(alias=COOKIE, include_in_schema=False)]


async def current_user(conn: Connection, token: SessionToken = None) -> User:
    user = await accounts.user_for_token(conn, token) if token else None
    if user is None:
        raise HTTPException(401, "Log in first")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def current_admin(user: CurrentUser) -> User:
    if user.role is not Role.ADMIN:
        raise HTTPException(403, "Only an admin can do this")
    return user


CurrentAdmin = Annotated[User, Depends(current_admin)]


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=accounts.MAX_PASSWORD_LENGTH)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=accounts.MAX_PASSWORD_LENGTH)
    new_password: str = Field(
        min_length=accounts.MIN_PASSWORD_LENGTH, max_length=accounts.MAX_PASSWORD_LENGTH
    )


class UserInfo(BaseModel):
    id: int
    email: str | None
    display_name: str
    role: Role
    disabled: bool

    @classmethod
    def of(cls, user: User) -> UserInfo:
        return cls.model_validate(user, from_attributes=True)


router = APIRouter(prefix="/auth", tags=["login"])


@router.post(
    "/login",
    responses={401: {"description": "Wrong email or password"}, 429: {"description": "Wait"}},
)
async def login(body: LoginRequest, request: Request, response: Response) -> UserInfo:
    """Log in. The session is a cookie that scripts on the page cannot read."""
    profile = request.app.state.settings.profile
    try:
        user, token = await accounts.log_in(
            request.app.state.pool,
            email=body.email,
            password=body.password,
            address=request.client.host if request.client else "",
            lifetime=timedelta(hours=profile.session_hours),
        )
    except accounts.LoginRefused:
        raise HTTPException(401, "The email or password is wrong") from None
    except accounts.TooManyAttempts as error:
        raise HTTPException(
            429, str(error), headers={"Retry-After": str(error.retry_after)}
        ) from None
    response.set_cookie(
        COOKIE,
        token,
        max_age=profile.session_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=profile.secure_cookies,
    )
    return UserInfo.of(user)


@router.post("/logout", status_code=204)
async def logout(response: Response, conn: Connection, token: SessionToken = None) -> None:
    if token:
        await accounts.log_out(conn, token)
    response.delete_cookie(COOKIE)


@router.get("/me")
async def me(user: CurrentUser) -> UserInfo:
    return UserInfo.of(user)


@router.post("/password", status_code=204)
async def change_password(
    body: PasswordChange, user: CurrentUser, conn: Connection, token: SessionToken = None
) -> None:
    """Change your own password. Your other sessions end."""
    if not await accounts.check_password(conn, user.id, body.current_password):
        raise HTTPException(403, "The current password is wrong")
    await accounts.set_password(conn, user.id, body.new_password, keep_session=token)

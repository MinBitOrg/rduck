"""People, passwords, sessions and login rate limits, all kept in PostgreSQL."""

from __future__ import annotations

import asyncio
import hashlib
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

import argon2
import asyncpg

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 200

_hasher = argon2.PasswordHasher()
# Hashing takes 64 MB and a full core each time, so a burst of logins has to queue.
_hashing = asyncio.Semaphore(max(1, (os.cpu_count() or 2) // 2))

FAILURE_WINDOW = timedelta(minutes=15)
MAX_FAILURES_PER_EMAIL_AND_ADDRESS = 5
MAX_FAILURES_PER_EMAIL = 30
MAX_FAILURES_PER_ADDRESS = 100


class Role(StrEnum):
    ADMIN = "admin"
    EDITOR = "editor"
    READER = "reader"


@dataclass(frozen=True)
class User:
    id: int
    email: str | None
    display_name: str
    role: Role
    disabled: bool = False


class LoginRefused(Exception):
    """The email or password is wrong, or the account is disabled."""


class TooManyAttempts(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__(f"Too many failed logins. Try again in {retry_after} seconds.")
        self.retry_after = retry_after


class EmailTaken(Exception):
    """Another account already uses this email."""


class UserNotFound(Exception):
    """There is no such account."""


class WeakPassword(Exception):
    """The password does not meet the rules."""


_USER_COLUMNS = "id, email, display_name, role, disabled"


def _user(row: Any) -> User:
    return User(row["id"], row["email"], row["display_name"], Role(row["role"]), row["disabled"])


async def _hash(password: str) -> str:
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise WeakPassword(
            f"A password needs {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters."
        )
    async with _hashing:
        return await asyncio.to_thread(_hasher.hash, password)


async def _verify(password_hash: str, password: str) -> bool:
    def verify() -> bool:
        try:
            return _hasher.verify(password_hash, password)
        except (argon2.exceptions.VerificationError, argon2.exceptions.InvalidHashError):
            return False

    async with _hashing:
        return await asyncio.to_thread(verify)


# Checked when the email is unknown, so that the answer takes as long as for a real account.
_NOBODY = _hasher.hash(secrets.token_urlsafe())


async def create_user(
    conn: Any, *, email: str, display_name: str, role: Role, password: str
) -> User:
    password_hash = await _hash(password)
    try:
        row = await conn.fetchrow(
            "insert into rattleduck.app_user (email, display_name, role, password_hash)"
            f" values ($1, $2, $3, $4) returning {_USER_COLUMNS}",
            email.strip().lower(),
            display_name,
            role.value,
            password_hash,
        )
    except asyncpg.UniqueViolationError:
        raise EmailTaken(email) from None
    return _user(row)


async def list_users(conn: Any) -> list[User]:
    rows = await conn.fetch(
        f"select {_USER_COLUMNS} from rattleduck.app_user where erased_at is null order by id"
    )
    return [_user(row) for row in rows]


async def find_user(conn: Any, email: str) -> User:
    row = await conn.fetchrow(
        f"select {_USER_COLUMNS} from rattleduck.app_user where email = $1",
        email.strip().lower(),
    )
    if row is None:
        raise UserNotFound(email)
    return _user(row)


async def display_names(conn: Any, user_ids: set[int]) -> dict[int, str]:
    rows = await conn.fetch(
        "select id, display_name from rattleduck.app_user where id = any ($1::bigint[])",
        list(user_ids),
    )
    return {row["id"]: row["display_name"] for row in rows}


async def update_user(
    conn: Any, user_id: int, *, role: Role | None = None, disabled: bool | None = None
) -> User:
    async with conn.transaction():
        row = await conn.fetchrow(
            "update rattleduck.app_user set role = coalesce($2, role),"
            " disabled = coalesce($3, disabled)"
            f" where id = $1 and erased_at is null returning {_USER_COLUMNS}",
            user_id,
            role.value if role else None,
            disabled,
        )
        if row is None:
            raise UserNotFound(str(user_id))
        if disabled:
            await _end_sessions(conn, user_id)
    return _user(row)


async def set_password(
    conn: Any, user_id: int, password: str, *, keep_session: str | None = None
) -> None:
    """Change the password and end the user's other sessions."""
    password_hash = await _hash(password)
    async with conn.transaction():
        found = await conn.fetchval(
            "update rattleduck.app_user set password_hash = $2"
            " where id = $1 and erased_at is null returning true",
            user_id,
            password_hash,
        )
        if not found:
            raise UserNotFound(str(user_id))
        await _end_sessions(conn, user_id, keep=keep_session)


async def erase_user(conn: Any, user_id: int) -> None:
    """Remove a person's details. Their id stays, so the history is still complete."""
    async with conn.transaction():
        found = await conn.fetchval(
            "update rattleduck.app_user set email = null, display_name = 'Erased user',"
            " password_hash = null, disabled = true, erased_at = now()"
            " where id = $1 and erased_at is null returning true",
            user_id,
        )
        if not found:
            raise UserNotFound(str(user_id))
        await _end_sessions(conn, user_id)


async def _end_sessions(conn: Any, user_id: int, keep: str | None = None) -> None:
    await conn.execute(
        "delete from rattleduck.session where user_id = $1 and token_hash <> $2",
        user_id,
        _digest(keep) if keep else b"",
    )


def _digest(*parts: str) -> bytes:
    return hashlib.sha256("\0".join(parts).encode()).digest()


async def check_password(conn: Any, user_id: int, password: str) -> bool:
    stored = await conn.fetchval(
        "select password_hash from rattleduck.app_user where id = $1", user_id
    )
    return stored is not None and await _verify(stored, password)


async def log_in(
    pool: Any, *, email: str, password: str, address: str, lifetime: timedelta
) -> tuple[User, str]:
    """Return the user and a new session token.

    This takes the pool and not a connection, because hashing is slow and logins may queue for
    it. Holding a connection meanwhile would starve everyone who is already working.
    """
    email = email.strip().lower()
    subjects = {
        _digest("both", email, address): MAX_FAILURES_PER_EMAIL_AND_ADDRESS,
        _digest("email", email): MAX_FAILURES_PER_EMAIL,
        _digest("address", address): MAX_FAILURES_PER_ADDRESS,
    }
    async with pool.acquire() as conn:
        # Count this attempt as a failure before checking the password. Many guesses sent at
        # the same moment then see each other and cannot slip under the limit together.
        attempt = await _record_failure(conn, subjects)
        row = await conn.fetchrow(
            f"select {_USER_COLUMNS}, password_hash from rattleduck.app_user where email = $1",
            email,
        )
    stored = row["password_hash"] if row else None
    correct = await _verify(stored or _NOBODY, password)
    if not (row and stored and correct) or row["disabled"]:
        raise LoginRefused
    token = secrets.token_urlsafe(32)
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "delete from rattleduck.login_failure where subject = $1"
            " or (subject = any ($2::bytea[]) and failed_at = $3)",
            next(iter(subjects)),
            list(subjects),
            attempt,
        )
        await conn.execute(
            "delete from rattleduck.session where user_id = $1 and expires_at < now()", row["id"]
        )
        await conn.execute(
            "insert into rattleduck.session (token_hash, user_id, expires_at)"
            " values ($1, $2, now() + $3::interval)",
            _digest(token),
            row["id"],
            lifetime,
        )
    return _user(row), token


async def _record_failure(conn: Any, subjects: dict[bytes, int]) -> datetime:
    async with conn.transaction():
        # Sorted, so that two logins never wait for each other in a circle.
        for subject in sorted(subjects):
            await conn.execute(
                "select pg_advisory_xact_lock($1)",
                int.from_bytes(subject[:8], "big", signed=True),
            )
        for subject, limit in subjects.items():
            await conn.execute(
                "delete from rattleduck.login_failure where subject = $1"
                " and failed_at < clock_timestamp() - $2::interval",
                subject,
                FAILURE_WINDOW,
            )
            row = await conn.fetchrow(
                "select count(*) as failures, extract(epoch from"
                " min(failed_at) + $2::interval - clock_timestamp())::int as wait"
                " from rattleduck.login_failure where subject = $1",
                subject,
                FAILURE_WINDOW,
            )
            if row["failures"] >= limit:
                raise TooManyAttempts(max(1, row["wait"]))
        at: datetime = await conn.fetchval("select clock_timestamp()")
        await conn.executemany(
            "insert into rattleduck.login_failure (subject, failed_at) values ($1, $2)",
            [(subject, at) for subject in subjects],
        )
    return at


async def user_for_token(conn: Any, token: str) -> User | None:
    row = await conn.fetchrow(
        "select u.id, u.email, u.display_name, u.role, u.disabled"
        " from rattleduck.session s join rattleduck.app_user u on u.id = s.user_id"
        " where s.token_hash = $1 and s.expires_at > now() and not u.disabled",
        _digest(token),
    )
    return _user(row) if row else None


async def log_out(conn: Any, token: str) -> None:
    await conn.execute("delete from rattleduck.session where token_hash = $1", _digest(token))

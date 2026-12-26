import asyncio

import pytest

from conftest import PASSWORD, Clients, Shop
from rattleduck_api import accounts
from rattleduck_api.auth import COOKIE

NEW_PASSWORD = "another long password"


async def attempt(clients: Clients, email: str, password: str) -> int:
    response = await clients.anonymous().post(
        "/api/auth/login", json={"email": email, "password": password}
    )
    return response.status_code


@pytest.mark.req("IAM-1")
async def test_login_and_logout(clients: Clients) -> None:
    client = clients.anonymous()
    assert (await client.get("/api/auth/me")).status_code == 401
    response = await client.post(
        "/api/auth/login", json={"email": " North@Example.com ", "password": PASSWORD}
    )
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert (await client.get("/api/auth/me")).json()["display_name"] == "North"

    token = client.cookies[COOKIE]
    assert (await client.post("/api/auth/logout")).status_code == 204
    client.cookies.set(COOKIE, token)
    assert (await client.get("/api/auth/me")).status_code == 401


@pytest.mark.req("IAM-1")
async def test_passwords_and_tokens_are_stored_as_hashes(shop: Shop, clients: Clients) -> None:
    client = await clients.log_in("north")
    dump = str(await shop.conn.fetch("select * from rattleduck.app_user"))
    assert PASSWORD not in dump
    assert "$argon2id$" in dump
    sessions = str(await shop.conn.fetch("select * from rattleduck.session"))
    assert client.cookies[COOKIE] not in sessions


@pytest.mark.req("IAM-1")
async def test_wrong_and_unknown_logins_look_the_same(clients: Clients) -> None:
    client = clients.anonymous()
    answers = [
        await client.post("/api/auth/login", json={"email": email, "password": "wrong password!"})
        for email in ("north@example.com", "nobody@example.com")
    ]
    assert [a.status_code for a in answers] == [401, 401]
    assert answers[0].json() == answers[1].json()


@pytest.mark.req("IAM-1")
async def test_guessing_is_slowed_down(shop: Shop, clients: Clients) -> None:
    # Sent all at once, because a check that reads first and counts later would let them pass.
    results = await asyncio.gather(
        *(attempt(clients, "north@example.com", f"guess number {n}") for n in range(12))
    )
    assert sorted(results) == [401] * accounts.MAX_FAILURES_PER_EMAIL_AND_ADDRESS + [429] * 7
    response = await clients.anonymous().post(
        "/api/auth/login", json={"email": "north@example.com", "password": PASSWORD}
    )
    assert response.status_code == 429
    assert 0 < int(response.headers["retry-after"]) <= 15 * 60
    assert await attempt(clients, "south@example.com", PASSWORD) == 200

    await shop.conn.execute(
        "update rattleduck.login_failure set failed_at = failed_at - interval '16 minutes'"
    )
    assert await attempt(clients, "north@example.com", PASSWORD) == 200


async def test_logging_in_clears_earlier_mistakes(clients: Clients) -> None:
    for _ in range(3):
        for _ in range(accounts.MAX_FAILURES_PER_EMAIL_AND_ADDRESS - 1):
            assert await attempt(clients, "north@example.com", "wrong password!") == 401
        assert await attempt(clients, "north@example.com", PASSWORD) == 200


async def test_sessions_expire(shop: Shop, clients: Clients) -> None:
    client = await clients.log_in("north")
    await shop.conn.execute("update rattleduck.session set expires_at = now()")
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_changing_a_password_ends_other_sessions(clients: Clients) -> None:
    here, elsewhere = await clients.log_in("north"), await clients.log_in("north")
    body = {"current_password": "not my password", "new_password": NEW_PASSWORD}
    assert (await here.post("/api/auth/password", json=body)).status_code == 403
    body["current_password"] = PASSWORD
    assert (await here.post("/api/auth/password", json=body)).status_code == 204
    assert (await here.get("/api/auth/me")).status_code == 200
    assert (await elsewhere.get("/api/auth/me")).status_code == 401
    assert await attempt(clients, "north@example.com", NEW_PASSWORD) == 200


@pytest.mark.req("IAM-1")
async def test_an_admin_manages_users(shop: Shop, clients: Clients) -> None:
    admin = await clients.log_in("admin")
    new = {"email": "New@Example.com", "display_name": "New", "role": "editor"}
    assert (await admin.post("/api/users", json={**new, "password": "short"})).status_code == 422
    created = await admin.post("/api/users", json={**new, "password": NEW_PASSWORD})
    assert created.status_code == 201
    user = created.json()
    assert user["email"] == "new@example.com"
    assert (
        await admin.post("/api/users", json={**new, "password": NEW_PASSWORD})
    ).status_code == 409
    assert user in (await admin.get("/api/users")).json()

    assert await attempt(clients, "new@example.com", NEW_PASSWORD) == 200
    url = f"/api/users/{user['id']}"
    assert (await admin.put(f"{url}/password", json={"password": PASSWORD})).status_code == 204
    assert await attempt(clients, "new@example.com", NEW_PASSWORD) == 401
    client = await clients.log_in("new")
    changed = await admin.patch(url, json={"disabled": True})
    assert (changed.json()["disabled"], changed.json()["role"]) == (True, "editor")
    assert (await client.get("/api/auth/me")).status_code == 401
    assert await attempt(clients, "new@example.com", PASSWORD) == 401

    for method, path, body in (
        ("PATCH", "/api/users/999", {"disabled": True}),
        ("PUT", "/api/users/999/password", {"password": PASSWORD}),
        ("DELETE", "/api/users/999", None),
        ("PUT", "/api/users/999/stores", [1]),
    ):
        assert (await admin.request(method, path, json=body)).status_code == 404


@pytest.mark.req("PRV-1")
async def test_erasing_a_person_keeps_the_history(shop: Shop, clients: Clients) -> None:
    from app.targets import TARGETS
    from rattleduck_core import checker

    north, admin = await clients.log_in("north"), await clients.log_in("admin")
    url = "/api/targets/1/1/2026-01-01"
    await north.put(url, json={"amount": "5"}, headers={"If-Match": '"1"'})
    assert (await admin.delete(f"/api/users/{shop.users['north']}")).status_code == 204

    assert (await north.get("/api/auth/me")).status_code == 401
    entry = (await admin.get(f"{url}/history")).json()[0]
    assert entry["changed_by"] == {"id": shop.users["north"], "name": "Erased user"}
    for table in ("rattleduck.app_user", "app.target", "app.target_history"):
        dump = str(await shop.conn.fetch(f"select * from {table}")).lower()
        assert "north@" not in dump
        assert "'north'" not in dump
    assert await checker.check(shop.conn, [TARGETS]) == []

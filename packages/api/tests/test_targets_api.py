from typing import Any

import httpx
import pytest

from conftest import Clients, Shop

URL = "/api/targets/1/1/2026-01-01"


async def put(
    client: httpx.AsyncClient, amount: Any, version: int | None, url: str = URL, **headers: str
) -> httpx.Response:
    if version is not None:
        headers["If-Match"] = f'"{version}"'
    if "key" in headers:
        headers["Idempotency-Key"] = headers.pop("key")
    return await client.put(url, json={"amount": amount}, headers=headers)


@pytest.mark.req("API-2")
async def test_a_read_gives_the_etag_that_a_write_needs(clients: Clients) -> None:
    client = await clients.log_in("north")
    read = await client.get(URL)
    assert read.headers["etag"] == '"1"'
    assert read.json()["changed_by"] is None

    saved = await client.put(
        URL, json={"amount": "1234.50"}, headers={"If-Match": read.headers["etag"]}
    )
    assert saved.status_code == 200
    assert saved.headers["etag"] == '"2"'
    assert (saved.json()["amount"], saved.json()["changed_by"]["name"]) == ("1234.50", "North")
    again = await client.get(URL)
    assert again.headers["etag"] == '"2"'
    assert again.json()["amount"] == "1234.50"


@pytest.mark.req("API-3", "API-7")
async def test_a_stale_write_gets_412_and_the_current_value(shop: Shop, clients: Clients) -> None:
    first, second = await clients.log_in("north"), await clients.log_in("north2")
    await put(first, "1100", 1)
    refused = await put(second, "1200", 1)

    assert refused.status_code == 412
    assert refused.headers["etag"] == '"2"'
    current = refused.json()["current"]
    assert (current["amount"], current["version"]) == ("1100.00", 2)
    assert current["changed_by"]["name"] == "North"
    ids = await shop.conn.fetch("select id from app.target_conflict")
    assert [row["id"] for row in ids] == [refused.json()["conflict_id"]]
    # Having seen the other value, the user may still save their own on top of it.
    assert (await put(second, "1200", 2)).status_code == 200


@pytest.mark.req("API-4")
async def test_a_write_without_if_match_gets_428(clients: Clients) -> None:
    client = await clients.log_in("north")
    assert (await put(client, "5", None)).status_code == 428
    for bad in ("*", "1", 'W/"1"', '"1", "2"', '"0"', '"abc"'):
        response = await client.put(URL, json={"amount": "5"}, headers={"If-Match": bad})
        assert response.status_code == 400, bad
    assert (await client.get(URL)).json()["version"] == 1


@pytest.mark.req("API-5")
async def test_a_repeated_request_gets_the_same_answer(clients: Clients) -> None:
    client = await clients.log_in("north")
    first = await put(client, "1100", 1, key="abcdefgh")
    again = await put(client, "1100", 1, key="abcdefgh")
    assert first.status_code == again.status_code == 200
    assert first.json() == again.json()
    assert "idempotency-replayed" not in first.headers
    assert again.headers["idempotency-replayed"] == "true"

    refused = await put(client, "1200", 1, key="ijklmnop")
    repeated = await put(client, "1200", 1, key="ijklmnop")
    assert refused.status_code == repeated.status_code == 412
    assert refused.json() == repeated.json()
    assert repeated.headers["idempotency-replayed"] == "true"

    assert (await put(client, "9", 1, key="abcdefgh")).status_code == 422


@pytest.mark.req("IAM-6")
async def test_managers_change_only_their_own_store(shop: Shop, clients: Clients) -> None:
    other = "/api/targets/2/1/2026-01-01"
    north, admin = await clients.log_in("north"), await clients.log_in("admin")
    assert (await put(north, "5", 1, other)).status_code == 403
    # Refused before anything else is looked at, so it doesn't count as a conflict either.
    assert (await put(north, "5", 99, other)).status_code == 403
    assert (await put(await clients.log_in("reader"), "5", 1)).status_code == 403
    assert (await put(clients.anonymous(), "5", 1)).status_code == 401
    assert await shop.conn.fetchval("select count(*) from app.target_conflict") == 0
    assert await shop.conn.fetchval("select max(version) from app.target") == 1

    assert (await put(admin, "5", 1, other)).status_code == 200
    # Taking a store away works from the next request on.
    user = shop.users["north"]
    assert (await admin.put(f"/api/users/{user}/stores", json=[2, 99])).status_code == 422
    assert (await admin.put(f"/api/users/{user}/stores", json=[2])).status_code == 200
    assert (await put(north, "5", 1)).status_code == 403
    assert (await put(north, "6", 2, other)).status_code == 200


@pytest.mark.req("IAM-3")
async def test_every_route_needs_a_login_and_admin_routes_an_admin(clients: Clients) -> None:
    public = {"/api/auth/login", "/api/auth/logout", "/api/health/live", "/api/health/ready"}
    anonymous, manager = clients.anonymous(), await clients.log_in("north")
    schema = (await anonymous.get("/api/openapi.json")).json()
    checked = 0
    for path, methods in schema["paths"].items():
        url = path.replace("{month}", "2026-01-01")
        for name in ("store_id", "category_id", "user_id"):
            url = url.replace(f"{{{name}}}", "1")
        for method in methods:
            if path in public:
                continue
            checked += 1
            assert (await anonymous.request(method, url)).status_code == 401, (method, path)
            if path.startswith("/api/users"):
                assert (await manager.request(method, url)).status_code == 403, (method, path)
    assert checked >= 14


async def test_the_grid_shows_actuals_beside_targets(clients: Clients) -> None:
    client = await clients.log_in("reader")
    cells = (await client.get("/api/targets?store_id=1&year=2026")).json()
    assert len(cells) == 6
    assert cells[0] == {
        "category_id": 1,
        "month": "2026-01-01",
        "amount": "1000.00",
        "version": 1,
        "actual": "900.50",
    }
    assert cells[1]["actual"] is None
    # Category 2 sold nothing in January, which is known: the month has been loaded.
    assert cells[3]["month"] == "2026-01-01"
    assert float(cells[3]["actual"]) == 0
    assert (await client.get("/api/targets?store_id=1&year=2025")).json() == []


async def test_stores_say_whether_you_may_edit_them(clients: Clients) -> None:
    async def editable(name: str) -> list[tuple[int, bool]]:
        client = await clients.log_in(name)
        return [(s["id"], s["can_edit"]) for s in (await client.get("/api/stores")).json()]

    assert await editable("south") == [(2, True), (1, False)]
    assert await editable("admin") == [(1, True), (2, True)]
    assert await editable("reader") == [(1, False), (2, False)]
    client = await clients.log_in("reader")
    assert (await client.get("/api/categories")).json()[0] == {"id": 1, "name": "Books"}


@pytest.mark.req("API-6")
async def test_history_lists_who_changed_what(clients: Clients) -> None:
    north, reader = await clients.log_in("north"), await clients.log_in("reader")
    await put(north, "1100", 1)
    items = (await reader.get(f"{URL}/history")).json()
    assert [(i["version"], i["old_amount"], i["new_amount"]) for i in items] == [
        (2, "1000.00", "1100.00"),
        (1, None, "1000.00"),
    ]
    assert [i["changed_by"] and i["changed_by"]["name"] for i in items] == ["North", None]


async def test_invalid_values_are_refused(clients: Clients) -> None:
    client = await clients.log_in("north")
    for bad in ("-1", "1.234", "1e20", "NaN", "Infinity", "", None, "9999999999999"):
        assert (await put(client, bad, 1)).status_code == 422, bad
    for url, status in (
        ("/api/targets/1/1/2026-01-02", 422),
        ("/api/targets/1/99999999999/2026-01-01", 422),
        ("/api/targets/1/99/2026-01-01", 404),
    ):
        assert (await put(client, "5", 1, url)).status_code == status
        assert (await client.get(url)).status_code == status


async def test_other_websites_cannot_write_with_your_cookie(clients: Clients) -> None:
    client = await clients.log_in("north")
    for origin, status in (("https://evil.example", 403), ("null", 403), ("http://test", 200)):
        response = await put(client, "5", 1, Origin=origin)
        assert response.status_code == status, origin


async def test_health_docs_and_unknown_paths(clients: Clients) -> None:
    client = clients.anonymous()
    assert (await client.get("/api/health/live")).json() == {"status": "ok"}
    assert (await client.get("/api/health/ready")).json() == {"status": "ok"}
    assert (await client.get("/api/nothing")).status_code == 404
    docs = (await client.get("/api/docs")).text
    assert "https://" not in docs, "the docs page must not load anything from the internet"


async def test_a_lost_database_is_a_temporary_error(shop: Shop, clients: Clients) -> None:
    client = await clients.log_in("north")
    await shop.conn.execute(
        "select pg_terminate_backend(pid) from pg_stat_activity"
        " where datname = current_database() and pid <> pg_backend_pid()"
    )
    statuses = [(await client.get("/api/auth/me")).status_code for _ in range(12)]
    assert set(statuses) <= {200, 503}
    assert statuses[-1] == 200


async def test_the_web_app_is_served(shop: Shop, tmp_path: Any) -> None:
    from rattleduck_api.app import create_app

    (tmp_path / "secret.txt").write_text("no")
    web = tmp_path / "dist"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<p>home</p>")
    (web / "assets" / "a.js").write_text("1")
    app = create_app("Test", [], settings=shop.settings, web=web)
    client = Clients(app).anonymous()
    assert (await client.get("/")).text == "<p>home</p>"
    assert (await client.get("/some/page")).text == "<p>home</p>"
    assert "immutable" in (await client.get("/assets/a.js")).headers["cache-control"]
    assert (await client.get("/..%2Fsecret.txt")).text == "<p>home</p>"
    assert (await client.get("/api/nothing")).status_code == 404

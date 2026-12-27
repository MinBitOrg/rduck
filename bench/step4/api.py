"""The step 4 API, with a session check on every request."""

import asyncio
import datetime as dt
import hashlib
import json
import os
import queue
import ssl
import time
import uuid
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from typing import Annotated, Any

import asyncpg
import duckdb
from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Response
from pydantic import BaseModel

CACHE_SECONDS = float(os.environ["DASHBOARD_CACHE_SECONDS"])
GATEWAY_TOKEN = "tenant=retail&pool=bi&user=ana&password=Ana-pass-123"
GATEWAY_CONNECTIONS = 4  # per worker process. Many logins at once overloaded the gateway.

DASHBOARDS = {
    "store": "select month, sum(actual) as sold, sum(amount) as goal from main.actuals_monthly"
    " join main.targets using (store_id, category_id, month) where store_id = {store}"
    " group by 1 order by 1",
    "all": "select store_id, sum(actual) as sold, sum(amount) as goal"
    " from main.actuals_monthly join main.targets using (store_id, category_id, month)"
    " group by 1 order by sold / goal limit 20",
}

state: dict[str, Any] = {}
gateway: "queue.Queue[duckdb.DuckDBPyConnection]" = queue.Queue()
threads = ThreadPoolExecutor(GATEWAY_CONNECTIONS)
cache: dict[tuple[str, int], tuple[float, "asyncio.Future[bytes]"]] = {}


def connect_gateway() -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(config={"threads": 1})
    conn.execute("load quack")
    # Plain HTTP to the proxy next door, which adds TLS and our certificate.
    conn.execute(
        f"attach 'quack:proxy:9803' as g (type quack, token '{GATEWAY_TOKEN}', disable_ssl true)"
    )
    return conn


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    state["pool"] = await asyncpg.create_pool(
        host="postgres", user="postgres", database="app", min_size=4, max_size=12,
        ssl=ssl.create_default_context(cafile="/certs/ca.crt"),
    )  # fmt: skip
    yield


app = FastAPI(lifespan=lifespan)


class User(BaseModel):
    id: int
    role: str


async def logged_in(session: Annotated[str | None, Cookie()] = None) -> User:
    row = await state["pool"].fetchrow(
        "select u.id, u.role from session s join app_user u on u.id = s.user_id"
        " where s.token_hash = $1 and s.expires_at > now() and not u.disabled",
        hashlib.sha256((session or "").encode()).digest(),
    )
    if row is None:
        raise HTTPException(401)
    return User(id=row["id"], role=row["role"])


LoggedIn = Annotated[User, Depends(logged_in)]


class Amount(BaseModel):
    amount: float


@app.get("/targets/{store}/{category}/{month}")
async def read(
    store: int, category: int, month: dt.date, user: LoggedIn, response: Response
) -> Any:
    row = await state["pool"].fetchrow(
        "select amount, version from target"
        " where store_id = $1 and category_id = $2 and month = $3",
        store, category, month,
    )  # fmt: skip
    if row is None:
        raise HTTPException(404)
    response.headers["ETag"] = f'"{row["version"]}"'
    return {"amount": float(row["amount"]), "version": row["version"]}


@app.put("/targets/{store}/{category}/{month}")
async def save(
    store: int, category: int, month: dt.date, body: Amount, user: LoggedIn,
    if_match: Annotated[str, Header()], idempotency_key: Annotated[uuid.UUID, Header()],
) -> Response:  # fmt: skip
    if user.role != "editor":
        raise HTTPException(403)
    version = int(if_match.strip('"'))
    request = f"{store}/{category}/{month}/{version}/{body.amount}"
    status, answer = await state["pool"].fetchrow(
        "select * from save_cell($1, $2, $3, $4, $5, $6, $7, $8)",
        idempotency_key, hashlib.sha256(request.encode()).hexdigest(), user.id,
        store, category, month, version, body.amount,
    )  # fmt: skip
    etag = f'"{json.loads(answer).get("version")}"'
    return Response(answer, status, {"ETag": etag}, "application/json")


@app.get("/grid/{store}/{year}")
async def grid(store: int, year: int, user: LoggedIn) -> Response:
    cells = await state["pool"].fetchval(
        "select json_agg(json_build_array(t.category_id, t.month, t.amount, t.version, a.actual))"
        "::text from target t left join actuals_monthly a using (store_id, category_id, month)"
        " where t.store_id = $1 and t.month >= $2 and t.month < $3",
        store, dt.date(year, 1, 1), dt.date(year + 1, 1, 1),
    )  # fmt: skip
    return Response(cells, media_type="application/json")


def query_lake(kind: str, store: int) -> bytes:
    try:
        conn = gateway.get_nowait()
    except queue.Empty:
        conn = connect_gateway()  # at most one per thread
    try:
        sql = DASHBOARDS[kind].format(store=store)
        rows = conn.execute("from quack_query_by_name('g', ?)", [sql]).fetchall()
    except Exception:
        conn.close()
        raise
    gateway.put(conn)
    return json.dumps(rows, default=str).encode()


@app.get("/dashboard/{kind}/{store}")
async def dashboard(kind: str, store: int, user: LoggedIn) -> Response:
    key = (kind, store if kind == "store" else 0)
    asked, result = cache.get(key, (0.0, None))
    hit = result is not None and time.monotonic() - asked < CACHE_SECONDS
    if result is None or not hit:
        result = asyncio.get_running_loop().run_in_executor(threads, query_lake, kind, store)
        cache[key] = (time.monotonic(), result)
    try:
        body = await asyncio.shield(result)
    except Exception:
        if cache.get(key, (0, None))[1] is result:
            del cache[key]
        raise
    return Response(
        body, headers={"X-Cache": "hit" if hit else "miss"}, media_type="application/json"
    )

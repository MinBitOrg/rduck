"""Kills the API and PostgreSQL while people are saving, and checks that no edit was lost."""

from __future__ import annotations

import asyncio
import os
import random
import time
from datetime import date
from typing import Any

import httpx
import pytest
from running_project import Project

SECONDS = int(os.environ.get("RDUCK_FAULT_SECONDS", "40"))
WRITERS = 16


class Writer:
    """Saves without pause. When an answer gets lost, it repeats the request with the same key."""

    def __init__(self, number: int, client: httpx.AsyncClient) -> None:
        self.client = client
        self.name = f"writer-{number}"
        self.random = random.Random(number)
        self.versions: dict[str, int] = {}
        self.saved: list[int] = []
        self.refused: list[int] = []
        self.repeats = 0
        self.replayed = 0

    async def run(self, until: float) -> None:
        number = 0
        while time.monotonic() < until:
            number += 1
            # A quarter of the edits go to four cells that all writers share.
            category = 1 if self.random.random() < 0.25 else self.random.randint(2, 30)
            month = date(2026, self.random.randint(1, 4 if category == 1 else 12), 1)
            await self.save(f"/api/targets/1/{category}/{month}", f"{self.name}-edit-{number}")

    async def save(self, url: str, key: str) -> None:
        if url not in self.versions:
            self.versions[url] = (await self.request("GET", url)).json()["version"]
        response = await self.request(
            "PUT",
            url,
            json={"amount": str(self.random.randint(0, 10_000))},
            headers={"If-Match": f'"{self.versions[url]}"', "Idempotency-Key": key},
        )
        body = response.json()
        if response.status_code == 200:
            self.saved.append(body["history_id"])
            self.versions[url] = body["version"]
        else:
            assert response.status_code == 412, response.text
            self.refused.append(body["conflict_id"])
            self.versions[url] = body["current"]["version"]
        self.replayed += "idempotency-replayed" in response.headers

    async def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        for _ in range(600):
            try:
                response = await self.client.request(method, url, **kwargs)
                if response.status_code < 500:
                    return response
                # 500 would be a bug. These three say that the server is away for a moment.
                assert response.status_code in (502, 503, 504), response.text
            except httpx.TransportError:
                pass
            self.repeats += 1
            await asyncio.sleep(0.1)
        raise AssertionError("the project did not come back within a minute")


async def docker(*args: str) -> None:
    process = await asyncio.create_subprocess_exec(
        "docker", *args, stdout=asyncio.subprocess.DEVNULL
    )
    assert await process.wait() == 0


async def cause_trouble(project: Project, until: float) -> dict[str, int]:
    """Take turns killing an API node and PostgreSQL. SIGKILL gives neither time to clean up."""
    api, (postgres,) = project.containers("api"), project.containers("postgres")
    assert len(api) == 2, "this test needs two API nodes"
    kills = {"api": 0, "postgres": 0}
    victims = [("api", api[0]), ("postgres", postgres), ("api", api[1])]
    while time.monotonic() < until:
        service, container = victims[sum(kills.values()) % len(victims)]
        await asyncio.sleep(3)
        await docker("kill", "--signal", "KILL", container)
        kills[service] += 1
        await asyncio.sleep(1)
        await docker("start", container)
        await asyncio.sleep(2)
    return kills


@pytest.mark.req("API-11", "API-5", "API-7", "SCA-1")
async def test_no_edit_is_lost_when_servers_are_killed(project: Project) -> None:
    saved_before = [int(r[0]) for r in project.query(
        "select id from app.target_history where version > 1")]  # fmt: skip
    refused_before = [int(r[0]) for r in project.query("select id from app.target_conflict")]

    limits = httpx.Limits(max_connections=WRITERS)
    async with httpx.AsyncClient(base_url=project.url, timeout=5, limits=limits) as client:
        login = {"email": "bruno@example.com", "password": project.password}
        assert (await client.post("/api/auth/login", json=login)).status_code == 200
        writers = [Writer(n, client) for n in range(WRITERS)]
        until = time.monotonic() + SECONDS
        kills, *_ = await asyncio.gather(
            cause_trouble(project, until - 8), *(w.run(until) for w in writers)
        )

    saved = [i for w in writers for i in w.saved]
    refused = [i for w in writers for i in w.refused]
    repeats, replayed = sum(w.repeats for w in writers), sum(w.replayed for w in writers)
    print(
        f"\n{len(saved)} saved, {len(refused)} refused, {repeats} requests repeated,"
        f" {replayed} of them had already been applied. Kills: {kills}"
    )
    assert min(kills.values()) >= 1
    assert repeats, "nothing was interrupted, so this test showed nothing"
    assert refused, "the writers never met"
    project.check(saved_before + saved, refused_before + refused)

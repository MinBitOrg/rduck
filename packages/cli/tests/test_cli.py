import json
import stat
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from conftest import Shop
from rattleduck_api import accounts
from rattleduck_cli import main, project
from rattleduck_core.config import Settings

run = CliRunner().invoke


@pytest.mark.req("DX-1", "DX-3")
def test_new_creates_a_named_project_with_its_own_secrets(tmp_path: Path) -> None:
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    (wheels / "rattleduck-0.1.0-py3-none-any.whl").touch()
    shop, other = tmp_path / "My_Shop", tmp_path / "other"
    assert run(main.app, ["new", str(shop), "--wheels", str(wheels)]).exit_code == 0
    assert run(main.app, ["new", str(other)]).exit_code == 0

    assert tomllib.loads((shop / "rduck.toml").read_text())["project"]["name"] == "my-shop"
    assert "image: my-shop-app" in (shop / "compose.yaml").read_text()
    assert (shop / "vendor" / "rattleduck-0.1.0-py3-none-any.whl").exists()
    assert not (shop / "web" / "node_modules").exists()

    env = project.read_env(shop / ".env")
    assert stat.S_IMODE((shop / ".env").stat().st_mode) == 0o600
    assert ".env" in (shop / ".gitignore").read_text().splitlines()
    assert len(env["RDUCK_APP_DB_PASSWORD"]) == 40
    assert env["RDUCK_APP_DB_PASSWORD"] != env["RDUCK_LAKE_DB_PASSWORD"]
    assert env["RDUCK_S3_SECRET"] != project.read_env(other / ".env")["RDUCK_S3_SECRET"]
    for path in shop.rglob("*"):
        if path.is_file() and path.name != ".env":
            assert env["RDUCK_DEMO_PASSWORD"] not in path.read_text(errors="ignore")


def test_new_refuses_what_it_cannot_do(tmp_path: Path) -> None:
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "file").touch()
    for directory, wheels, message in (
        ("full", None, "not empty"),
        ("1st", None, "cannot be a project name"),
        ("shop", tmp_path, "no rattleduck wheels"),
    ):
        with pytest.raises(project.ProjectError, match=message):
            project.create(tmp_path / directory, wheels)


@pytest.fixture
def compose(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Records the Docker commands instead of running them, inside a new project."""
    calls: list[list[str]] = []

    def record(command: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        calls.append(command[1:])
        return subprocess.CompletedProcess(command, 0)

    project.create(tmp_path / "shop")
    monkeypatch.chdir(tmp_path / "shop")
    monkeypatch.setattr(main.shutil, "which", lambda _: "/usr/bin/docker")
    monkeypatch.setattr(main.subprocess, "run", record)
    return calls


def test_up_waits_and_prints_the_login(compose: list[list[str]]) -> None:
    password = project.read_env(Path(".env"))["RDUCK_DEMO_PASSWORD"]
    result = run(main.app, ["up"])
    assert "--wait" in compose[0]
    assert "http://localhost:8000" in result.output
    assert password in result.output


def test_up_in_a_fresh_clone_creates_the_secrets(compose: list[list[str]]) -> None:
    Path(".env").unlink()
    assert run(main.app, ["up"]).exit_code == 0
    assert project.read_env(Path(".env"))["RDUCK_S3_SECRET"]


def test_down_deletes_data_only_after_a_yes(compose: list[list[str]]) -> None:
    run(main.app, ["down"])
    assert "--volumes" not in compose[0]
    assert run(main.app, ["down", "--delete-data"], input="n\n").exit_code == 1
    assert len(compose) == 1
    run(main.app, ["down", "--delete-data"], input="y\n")
    assert "--volumes" in compose[1]


def test_other_commands_move_into_the_containers(
    compose: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main.sys, "argv", ["rduck", "check"])
    run(main.app, ["check"])
    assert compose[0][:2] == ["compose", "exec"]
    assert compose[0][-3:] == ["api", "rduck", "check"]
    monkeypatch.setattr(main.sys, "argv", ["rduck", "job", "build"])
    run(main.app, ["job", "build"])
    assert compose[1][:2] == ["compose", "run"]


def test_errors_are_one_clear_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main.sys, "argv", ["rduck", "up"])
    with pytest.raises(SystemExit) as stopped:
        main.main()
    assert stopped.value.code == 1
    assert "Run this inside a project" in capsys.readouterr().err


@pytest.mark.req("GEN-3")
def test_traffic_prints_edits() -> None:
    lines = run(main.app, ["traffic", "--count", "5", "--cells", "2"]).output.splitlines()
    assert len(lines) == 5
    assert set(json.loads(lines[0])) >= {"store_id", "category_id", "month", "amount", "stale"}


@pytest.fixture
def inside(shop: Shop, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """As if the command runs in the project's container, on the test database."""
    monkeypatch.setenv("RDUCK_IN_CONTAINER", "1")
    monkeypatch.setattr(main, "load_settings", lambda: shop.settings)
    return shop.settings


async def in_thread(*args: str, text: str | None = None) -> Any:
    """The commands start their own event loop, so they can't run inside the test's."""
    import asyncio

    return await asyncio.to_thread(run, main.app, list(args), text)


@pytest.mark.req("IAM-1", "PRV-1")
async def test_managing_people(inside: Settings, shop: Shop) -> None:
    added = await in_thread("users", "add", "eva@example.com", "Eva", "--role", "editor")
    first = added.output.split()[-1]
    reset = await in_thread("users", "reset-password", "eva@example.com")
    second = reset.output.split()[-1]
    user = await accounts.find_user(shop.conn, "eva@example.com")
    assert user.role is accounts.Role.EDITOR
    assert not await accounts.check_password(shop.conn, user.id, first)
    assert await accounts.check_password(shop.conn, user.id, second)
    assert "eva@example.com" in (await in_thread("users", "list")).output
    assert (await in_thread("users", "erase", "eva@example.com")).exit_code == 0
    assert "eva" not in (await in_thread("users", "list")).output


async def test_check_reports_broken_rules(inside: Settings, shop: Shop) -> None:
    good = await in_thread("check")
    assert good.exit_code == 0, good.output
    assert "app.target" in good.output
    told = json.dumps({"app.target": {"saved": [12345], "refused": []}})
    assert (await in_thread("check", "--responses", "-", text=told)).exit_code == 1

    await shop.conn.execute("update app.target set amount = 7 where store_id = 1")
    bad = await in_thread("check")
    assert bad.exit_code == 1
    assert "2: replaying the history" in bad.output

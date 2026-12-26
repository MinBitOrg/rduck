"""What must be true of every new project once it runs."""

from __future__ import annotations

import json

import httpx
import pytest
from running_project import Project


@pytest.mark.req("DX-1")
def test_you_can_log_in_and_save(project: Project) -> None:
    with httpx.Client(base_url=project.url) as client:
        assert '<div id="root">' in client.get("/").text
        login = {"email": "carla@example.com", "password": project.password}
        assert client.post("/api/auth/login", json=login).status_code == 200
        url = "/api/targets/2/1/2027-03-01"
        read = client.get(url)
        saved = client.put(
            url, json={"amount": "1234.56"}, headers={"If-Match": read.headers["etag"]}
        )
        assert saved.status_code == 200
        assert client.get(url).json()["amount"] == "1234.56"
        cells = client.get("/api/targets?store_id=1&year=2026").json()
        assert len(cells) == 360
        assert sum(float(cell["actual"]) for cell in cells) > 100_000
        assert client.get("/swagger/swagger-ui-bundle.js").status_code == 200


@pytest.mark.req("DX-2", "DBT-1")
def test_the_dbt_project_runs_without_rduck(project: Project) -> None:
    output = project.compose(
        "run", "--rm", "--no-deps", "--workdir", "/project/dbt", "setup", "dbt", "build"
    )
    assert "ERROR=0" in output


def test_a_build_refreshes_the_actuals(project: Project) -> None:
    total = "select count(*), sum(revenue) from app.monthly_sales"
    before = project.query(total)
    project.run("rduck", "job", "build")
    assert project.query(total) == before


def test_the_model_adds_up(project: Project) -> None:
    code = (
        "from rattleduck_core import config, lake\n"
        "with lake.connect(config.load_settings()) as c:\n"
        "    query = 'select sum(quantity * unit_price), count(*) from raw.sales'\n"
        "    print(c.execute(query).fetchall()[0])"
    )
    output = project.compose("run", "--rm", "--no-deps", "setup", "python", "-c", code)
    (copied,) = project.query("select sum(revenue) from app.monthly_sales")[0]
    assert f"Decimal('{copied}')" in output
    assert "1000000)" in output


@pytest.mark.req("SCA-1", "SCA-2")
def test_every_container_can_be_replaced(project: Project) -> None:
    state = (
        "select md5(string_agg(t::text, ',' order by store_id, category_id, month))"
        " from app.target t"
    )
    before = project.query(state)
    project.compose("down")  # deletes the containers and keeps the volumes
    project.run("rduck", "up")
    assert project.query(state) == before
    project.run("rduck", "check")


@pytest.mark.req("OWN-2")
def test_jobs_and_databases_cannot_reach_the_internet(project: Project) -> None:
    config = json.loads(project.compose("config", "--format", "json"))
    assert config["networks"]["data"]["internal"] is True
    for service in ("postgres", "seaweedfs", "setup"):
        assert list(config["services"][service]["networks"]) == ["data"]
    code = (
        "import socket\n"
        "try: socket.create_connection(('1.1.1.1', 443), timeout=3)\n"
        "except OSError as e: print('refused', e)\n"
        "else: print('connected')"
    )
    output = project.compose("run", "--rm", "--no-deps", "setup", "python", "-c", code)
    assert "refused" in output


def test_databases_are_separate(project: Project) -> None:
    command = 'PGPASSWORD="$RDUCK_APP_DB_PASSWORD" psql -h 127.0.0.1 -U app -d lake -c "select 1"'
    with pytest.raises(AssertionError, match="permission denied"):
        project.compose("exec", "-T", "postgres", "sh", "-c", command)


def test_people_are_managed_from_the_command_line(project: Project) -> None:
    email = "eva@example.com"
    if email in project.run("rduck", "users", "list"):
        project.run("rduck", "users", "erase", email)
    for command in (("add", email, "Eva"), ("reset-password", email)):
        password = project.run("rduck", "users", *command).split()[-1]
        login = {"email": email, "password": password}
        assert httpx.post(f"{project.url}/api/auth/login", json=login).status_code == 200
    project.run("rduck", "users", "erase", email)
    assert email not in project.run("rduck", "users", "list")

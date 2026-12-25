"""The `rduck` command.

`new`, `up` and `down` run on your machine. The other commands need the project's databases, so
when you call them on your machine they run themselves again inside the project's containers.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import shutil
import subprocess
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Any

import typer

from rattleduck_api import accounts
from rattleduck_cli import project
from rattleduck_core import checker, db, jobs, lake
from rattleduck_core.config import CONFIG_FILE, ConfigError, load_settings
from rattleduck_core.retail import Retail

app = typer.Typer(no_args_is_help=True, add_completion=False, pretty_exceptions_enable=False)
users = typer.Typer(no_args_is_help=True, help="Manage the people who can log in.")
job = typer.Typer(no_args_is_help=True, help="Run one job now.")
app.add_typer(users, name="users")
app.add_typer(job, name="job")

KNOWN_ERRORS = (
    project.ProjectError,
    ConfigError,
    jobs.JobError,
    db.MigrationError,
    accounts.EmailTaken,
    accounts.UserNotFound,
)


def main() -> None:
    try:
        app()
    except KNOWN_ERRORS as error:
        typer.secho(f"{type(error).__name__}: {error}", fg="red", err=True)
        sys.exit(1)


def _version(show: bool) -> None:
    if show:
        typer.echo(version("rattleduck"))
        raise typer.Exit


@app.callback(help="Data apps that write back, on a lakehouse you own.")
def _options(
    _: Annotated[bool, typer.Option("--version", callback=_version, is_eager=True)] = False,
) -> None: ...


# On your machine


@app.command()
def new(
    directory: Annotated[Path, typer.Argument(help="Where to create the project.")],
    wheels: Annotated[
        Path | None,
        typer.Option(help="Use the RattleDuck packages in this directory instead of PyPI."),
    ] = None,
) -> None:
    """Create a project."""
    project.create(directory.resolve(), wheels)
    typer.echo(f"Created {directory}. Start it with:\n\n  cd {directory}\n  rduck up\n")


@app.command()
def up() -> None:
    """Build and start the project, and wait until you can log in."""
    root = _project_root()
    env_file = root / ".env"
    if not env_file.exists():  # a fresh clone: git does not carry the secrets
        project.write_env(env_file)
    _compose("up", "--build", "--detach", "--wait", "--remove-orphans")
    env = project.read_env(env_file)
    typer.echo(
        f"\nReady at http://localhost:{env.get('RDUCK_PORT', '8000')}\n\n"
        f"  Password for all example users: {env.get('RDUCK_DEMO_PASSWORD', '(not set)')}\n"
        "  bruno@example.com   manages store 1\n"
        "  carla@example.com   manages stores 1 and 2, so you can both change the same target\n"
        "  dana@example.com    reads everything, changes nothing\n"
        "  anna@example.com    admin\n"
    )


@app.command()
def down(
    delete_data: Annotated[
        bool, typer.Option("--delete-data", help="Also delete the databases and the lake.")
    ] = False,
) -> None:
    """Stop the project. The data stays, unless you ask to delete it."""
    _project_root()
    if delete_data:
        typer.confirm("Delete all data of this project? This cannot be undone.", abort=True)
    _compose("down", "--remove-orphans", *(["--volumes"] if delete_data else []))


def _project_root() -> Path:
    root = Path.cwd()
    if not (root / CONFIG_FILE).exists():
        raise project.ProjectError(f"There is no {CONFIG_FILE} here. Run this inside a project.")
    return root


def _compose(*args: str) -> None:
    docker = shutil.which("docker")
    if docker is None:
        raise project.ProjectError(
            "Docker is not installed. See https://docs.docker.com/get-docker"
        )
    done = subprocess.run([docker, "compose", *args], check=False)  # noqa: S603
    if done.returncode != 0:
        raise typer.Exit(done.returncode)


# Inside the project's containers


def _in_container(service: str) -> bool:
    """True if this process should do the work. Otherwise it was handed to a container."""
    if os.environ.get("RDUCK_IN_CONTAINER"):
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        return True
    _project_root()
    command = ["rduck", *sys.argv[1:]]
    if service == "setup":
        _compose("run", "--rm", "--no-deps", service, *command)
    else:
        terminal = [] if sys.stdin.isatty() else ["--no-TTY"]
        _compose("exec", *terminal, service, *command)
    return False


@asynccontextmanager
async def _database() -> AsyncIterator[Any]:
    conn = await db.connect(load_settings())
    try:
        yield conn
    finally:
        await conn.close()


def _run(service: str, work: Callable[[], Awaitable[None]]) -> None:
    if _in_container(service):
        asyncio.run(work())  # type: ignore[arg-type]


@job.command("setup")
def job_setup() -> None:
    """Migrate the database, and fill it and the lake if this is the first start."""
    _run("setup", lambda: jobs.setup(load_settings()))


@job.command("build")
def job_build() -> None:
    """Run dbt and copy its results to the app."""
    _run("setup", lambda: jobs.build(load_settings()))


@app.command()
def check(
    responses: Annotated[
        Path | None,
        typer.Option(help="JSON file with the ids that clients got, to compare with the data."),
    ] = None,
) -> None:
    """Check that no edit was lost. Exits with 1 if a rule is broken."""

    async def work() -> None:
        settings = load_settings()
        told = json.loads(responses.read_text()) if responses else {}
        async with _database() as conn:
            tables = await checker.find_tables(conn)
            found = await checker.check(
                conn,
                tables,
                responses={name: checker.Responses(**ids) for name, ids in told.items()},
                project_checks=settings.root / settings.file.setup.checks,
            )
        for violation in found:
            typer.secho(f"Broken rule {violation.rule}\n  {violation.detail}", fg="red")
        if found:
            raise typer.Exit(1)
        typer.echo(f"All rules hold for {', '.join(table.full_name for table in tables)}")

    _run("api", work)


@app.command()
def traffic(
    count: Annotated[int, typer.Option(min=1)] = 1000,
    writers: Annotated[int, typer.Option(min=1)] = 8,
    cells: Annotated[int | None, typer.Option(help="Use only this many cells.")] = None,
    stale_percent: Annotated[int, typer.Option(min=0, max=100)] = 0,
    seed: int = 1,
) -> None:
    """Print generated edits as JSON lines, for load tests."""
    edits = Retail(seed, "dev").edits(
        count, writers=writers, cells=cells, stale_percent=stale_percent
    )
    for edit in edits:
        typer.echo(json.dumps(edit.__dict__, default=str))


@app.command(hidden=True)
def install_extensions() -> None:
    """Install the DuckDB extensions. The project's Dockerfile runs this."""
    lake.install_extensions()


# People


@users.command("list")
def users_list() -> None:
    """Show everyone who has an account."""

    async def work() -> None:
        async with _database() as conn:
            for user in await accounts.list_users(conn):
                state = "  disabled" if user.disabled else ""
                typer.echo(f"{user.id:>5}  {user.role:<7} {user.email}  {user.display_name}{state}")

    _run("api", work)


@users.command("add")
def users_add(
    email: str, name: str, role: Annotated[accounts.Role, typer.Option()] = accounts.Role.READER
) -> None:
    """Add a person and print a password for them. They can change it after logging in."""

    async def work() -> None:
        password = secrets.token_urlsafe(12)
        async with _database() as conn:
            await accounts.create_user(
                conn, email=email, display_name=name, role=role, password=password
            )
        typer.echo(f"Password for {email}: {password}")

    _run("api", work)


@users.command("reset-password")
def users_reset_password(email: str) -> None:
    """Print a new password for a person. Their sessions end."""

    async def work() -> None:
        password = secrets.token_urlsafe(12)
        async with _database() as conn:
            user = await accounts.find_user(conn, email)
            await accounts.set_password(conn, user.id, password)
        typer.echo(f"New password for {email}: {password}")

    _run("api", work)


@users.command("erase")
def users_erase(email: str) -> None:
    """Remove a person's email and name. Their edits stay in the history under a number."""

    async def work() -> None:
        async with _database() as conn:
            await accounts.erase_user(conn, (await accounts.find_user(conn, email)).id)
        typer.echo("Erased.")

    _run("api", work)

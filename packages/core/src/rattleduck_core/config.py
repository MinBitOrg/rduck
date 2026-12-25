"""The project's one config file, `rduck.toml`, plus secrets from the environment.

The file holds a section per profile. It never holds a secret: unknown keys are refused, so a
password written there stops the start instead of ending up in git.
"""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CONFIG_FILE = "rduck.toml"


class ConfigError(Exception):
    """The configuration cannot be used. The message says what to change."""


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Project(_Section):
    name: str = Field(pattern=r"^[a-z][a-z0-9-]{0,39}$")


class Data(_Section):
    """The generated example data."""

    size: Literal["tiny", "dev", "r10", "r100"] = "dev"
    seed: int = Field(default=1, ge=0)


class Setup(_Section):
    migrations: str = "migrations"
    dbt: str = "dbt"
    checks: str = "checks"
    seed: str | None = None
    """`module:function` that fills the app tables the first time the project starts."""


class CopyTable(_Section):
    """A lake table that is copied to PostgreSQL after each dbt build."""

    source: str = Field(pattern=r"^[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*$")
    target: str = Field(pattern=r"^[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*$")
    columns: tuple[str, ...] = Field(min_length=1)


class Postgres(_Section):
    host: str
    port: int = 5432
    app_database: str = "app"
    app_user: str = "app"
    lake_database: str = "lake"
    lake_user: str = "lake"


class Storage(_Section):
    endpoint: str
    bucket: str = "lake"
    region: str = "us-east-1"
    use_ssl: bool = False


class Profile(_Section):
    secure_cookies: bool = True
    demo_users: bool = False
    session_hours: int = Field(default=12, ge=1, le=24 * 30)
    postgres: Postgres
    storage: Storage


class ConfigFile(_Section):
    project: Project
    data: Data = Data()
    setup: Setup = Setup()
    copy_tables: tuple[CopyTable, ...] = ()
    profile: dict[str, Profile]


@dataclass(frozen=True)
class Secrets:
    """Values that only ever come from the environment. `repr` never shows them.

    Each one is looked up when it is needed, so a container gets only the secrets it uses.
    """

    env: Mapping[str, str] = field(repr=False)

    def _get(self, name: str) -> str:
        value = self.env.get(name)
        if not value:
            raise ConfigError(f"Set the environment variable {name}")
        return value

    @property
    def app_db_password(self) -> str:
        return self._get("RDUCK_APP_DB_PASSWORD")

    @property
    def lake_db_password(self) -> str:
        return self._get("RDUCK_LAKE_DB_PASSWORD")

    @property
    def s3_key_id(self) -> str:
        return self._get("RDUCK_S3_KEY_ID")

    @property
    def s3_secret(self) -> str:
        return self._get("RDUCK_S3_SECRET")


@dataclass(frozen=True)
class Settings:
    root: Path
    file: ConfigFile
    profile_name: str
    profile: Profile
    secrets: Secrets

    @property
    def app_dsn(self) -> dict[str, str | int]:
        """Connection arguments for the app database, for `asyncpg.connect`."""
        pg = self.profile.postgres
        return {
            "host": pg.host,
            "port": pg.port,
            "user": pg.app_user,
            "database": pg.app_database,
            "password": self.secrets.app_db_password,
        }


def read_config(root: Path) -> ConfigFile:
    path = root / CONFIG_FILE
    try:
        text = path.read_text()
    except FileNotFoundError:
        raise ConfigError(f"No {CONFIG_FILE} in {root}. Run this inside a project.") from None
    try:
        return ConfigFile.model_validate(tomllib.loads(text))
    except ValueError as error:  # TOML and validation errors are both ValueErrors
        raise ConfigError(f"{path} is not valid: {error}") from error


def load_settings(root: Path | None = None, env: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env
    root = Path(env.get("RDUCK_ROOT", ".")).resolve() if root is None else root
    file = read_config(root)
    name = env.get("RDUCK_PROFILE", "development")
    if name not in file.profile:
        known = ", ".join(sorted(file.profile))
        raise ConfigError(f"There is no profile '{name}' in {CONFIG_FILE}. It has: {known}")
    return Settings(root, file, name, file.profile[name], Secrets(env))

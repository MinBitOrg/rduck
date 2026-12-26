"""Creates a project from the template."""

from __future__ import annotations

import re
import secrets
import shutil
from pathlib import Path

PLACEHOLDER = "my-project"
_NAMED_FILES = ("rduck.toml", "compose.yaml", "pyproject.toml", "README.md")
_NOT_COPIED = shutil.ignore_patterns(
    ".env",
    ".*_cache",
    ".user.yml",
    ".venv",
    "__pycache__",
    "dist",
    "logs",
    "node_modules",
    "target",
)


class ProjectError(Exception):
    """The project cannot be created or used. The message says why."""


def template_directory() -> Path:
    here = Path(__file__).parent
    packaged = here / "template"
    # In a checkout of the repository the template is at the top level.
    return packaged if packaged.is_dir() else here.parents[3] / "template"


def create(directory: Path, wheels: Path | None = None) -> str:
    """Copy the template to `directory` and return the project's name."""
    name = directory.name.lower().replace("_", "-").replace(" ", "-")
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", name):
        raise ProjectError(
            f"'{directory.name}' cannot be a project name. Use letters, digits and dashes, "
            "and start with a letter."
        )
    if directory.exists() and any(directory.iterdir()):
        raise ProjectError(f"{directory} already exists and is not empty")
    shutil.copytree(template_directory(), directory, ignore=_NOT_COPIED, dirs_exist_ok=True)
    for named in _NAMED_FILES:
        path = directory / named
        path.write_text(path.read_text().replace(PLACEHOLDER, name))
    if wheels is not None:
        files = sorted(wheels.glob("rattleduck*.whl"))
        if not files:
            raise ProjectError(f"There are no rattleduck wheels in {wheels}")
        for file in files:
            shutil.copy(file, directory / "vendor")
    write_env(directory / ".env")
    return name


def write_env(path: Path) -> None:
    """Create `.env` with new random secrets, readable only by its owner."""
    names = (
        "POSTGRES_PASSWORD",
        "RDUCK_APP_DB_PASSWORD",
        "RDUCK_LAKE_DB_PASSWORD",
        "RDUCK_S3_KEY_ID",
        "RDUCK_S3_SECRET",
    )
    lines = [
        "# Secrets of this copy of the project. Git ignores this file. Keep it: the databases",
        "# are created with these passwords, and changing them here does not change them there.",
        *(f"{name}={secrets.token_hex(20)}" for name in names),
        "",
        "# The password of the four example users.",
        f"RDUCK_DEMO_PASSWORD={secrets.token_urlsafe(12)}",
        "",
        "# The address of the app on this machine is http://localhost:RDUCK_PORT",
        "RDUCK_PORT=8000",
    ]
    path.touch(mode=0o600)
    path.write_text("\n".join(lines) + "\n")


def read_env(path: Path) -> dict[str, str]:
    pairs = (line.partition("=") for line in path.read_text().splitlines())
    return {name: value for name, sep, value in pairs if sep and not name.startswith("#")}

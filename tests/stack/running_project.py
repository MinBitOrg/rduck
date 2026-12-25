"""Tests against a running project.

Start one first, then point RDUCK_PROJECT at it. See `tools/new_project.sh`.
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from rattleduck_cli.project import read_env


@dataclass(frozen=True)
class Project:
    root: Path
    env: dict[str, str]

    @property
    def url(self) -> str:
        return f"http://localhost:{self.env['RDUCK_PORT']}"

    @property
    def password(self) -> str:
        return self.env["RDUCK_DEMO_PASSWORD"]

    def run(self, *args: str, text: str | None = None) -> str:
        """Run a command in the project's directory and return what it printed."""
        done = subprocess.run(args, cwd=self.root, input=text, capture_output=True, text=True)
        assert done.returncode == 0, f"{args} failed:\n{done.stdout}\n{done.stderr}"
        return done.stdout

    def compose(self, *args: str) -> str:
        return self.run("docker", "compose", *args)

    def containers(self, service: str) -> list[str]:
        return self.compose("ps", "--quiet", service).split()

    def query(self, sql: str) -> list[list[str]]:
        output = self.compose(
            "exec", "-T", "postgres", "psql", "-U", "postgres", "-d", "app", "-Atc", sql
        )
        return [line.split("|") for line in output.splitlines()]

    def check(self, saved: Sequence[int], refused: Sequence[int]) -> None:
        told: dict[str, Any] = {"app.target": {"saved": list(saved), "refused": list(refused)}}
        self.run("rduck", "check", "--responses", "-", text=json.dumps(told))


@pytest.fixture(scope="session")
def project() -> Project:
    root = Path(os.environ["RDUCK_PROJECT"]).resolve()
    return Project(root, read_env(root / ".env"))

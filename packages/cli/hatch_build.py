"""Puts the project template in the wheel, without files that only exist in a checkout."""

from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

SKIP = {
    ".env", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".user.yml", ".venv",
    "__pycache__", "dist", "logs", "node_modules", "target",
}  # fmt: skip


class TemplateHook(BuildHookInterface[Any]):
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if version == "editable":
            return
        template = Path(self.root).parents[1] / "template"
        for file in sorted(template.rglob("*")):
            path = file.relative_to(template)
            if file.is_file() and not SKIP.intersection(path.parts):
                build_data["force_include"][str(file)] = f"rattleduck_cli/template/{path}"

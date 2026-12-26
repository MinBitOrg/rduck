"""Files that are made from other files must not fall behind."""

import json
from pathlib import Path

import pytest

from conftest import ROOT, TEMPLATE
from rattleduck_api.openapi import render


@pytest.mark.req("API-1")
def test_the_web_client_has_the_current_api() -> None:
    # CI also regenerates the TypeScript types from this file and compares them.
    committed = json.loads((TEMPLATE / "web" / "openapi.json").read_text())
    assert json.loads(render("app.main:app")) == committed, "see template/README.md"


def test_versions_agree() -> None:
    import tomllib

    def read(path: Path) -> dict[str, object]:
        return tomllib.loads(path.read_text())["project"]  # type: ignore[no-any-return]

    from rattleduck_core import __version__

    for name in ("core", "api", "cli"):
        assert read(ROOT / "packages" / name / "pyproject.toml")["version"] == __version__
    assert f"rattleduck=={__version__}" in (TEMPLATE / "requirements.txt").read_text()
    assert f'"rattleduck=={__version__}"' in (TEMPLATE / "pyproject.toml").read_text()


@pytest.mark.req("QUA-3")
def test_every_image_has_an_exact_version() -> None:
    import re

    text = (TEMPLATE / "compose.yaml").read_text() + (TEMPLATE / "Dockerfile").read_text()
    images = re.findall(r"(?:image: |_IMAGE=)(\S+:\S+)", text)
    assert len(images) == 4
    for image in images:
        assert re.search(r":\d+\.\d+", image), image

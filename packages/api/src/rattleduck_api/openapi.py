"""Prints an app's OpenAPI schema: `python -m rattleduck_api.openapi app.main:app`.

The web app's typed client is generated from it. No database is needed.
"""

from __future__ import annotations

import importlib
import json
import sys


def render(reference: str) -> str:
    module, _, name = reference.partition(":")
    app = getattr(importlib.import_module(module), name)
    return json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    sys.path.insert(0, ".")
    sys.stdout.write(render(sys.argv[1]))

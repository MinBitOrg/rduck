"""Calls the API as a browser would: through the proxy, over TLS, with a session."""

import json
import ssl
import urllib.request
from typing import Any

from common import SESSION

TLS = ssl.create_default_context(cafile="/certs/ca.crt")


def call(method: str, path: str, body: Any = None, **headers: str) -> Any:
    request = urllib.request.Request(
        f"https://proxy:8443{path}",
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Cookie": f"session={SESSION}", "Content-Type": "application/json", **headers},
    )
    with urllib.request.urlopen(request, timeout=30, context=TLS) as response:
        return json.load(response)

"""The web server: `uvicorn app.main:app`."""

from pathlib import Path

from app import stores, targets
from rattleduck_api.app import create_app

WEB = Path(__file__).parent.parent / "web" / "dist"

app = create_app(
    "Store targets",
    [stores.router, targets.router],
    web=WEB if WEB.is_dir() else None,
)

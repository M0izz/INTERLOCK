"""ASGI entry point: `uvicorn server:app` (run from backend/)."""

from api.main import create_app

app = create_app()

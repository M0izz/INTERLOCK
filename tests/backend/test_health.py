import engine

import api
from api import engine_status


def test_health_reports_api_and_engine(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["api"] == {"status": "ok", "version": api.__version__}
    assert body["engine"] == {"available": True, "version": engine.__version__, "error": None}


def test_health_reports_engine_unavailable(client, monkeypatch):
    def fail_import(name):
        raise ImportError(f"No module named '{name}'")

    monkeypatch.setattr(engine_status.importlib, "import_module", fail_import)
    body = client.get("/api/health").json()
    assert body["status"] == "degraded"
    assert body["api"]["status"] == "ok"
    assert body["engine"]["available"] is False
    assert body["engine"]["version"] is None
    assert "No module named 'engine'" in body["engine"]["error"]


def test_server_entry_point_exposes_app():
    from fastapi.testclient import TestClient

    from server import app

    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200

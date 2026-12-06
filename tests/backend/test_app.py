from fastapi.testclient import TestClient
from pydantic import BaseModel

import api
from api.config import Settings
from api.main import create_app

FRONTEND_ORIGIN = "http://localhost:3000"  # matches tests/backend/conftest.py


def test_routes_registered(app, client):
    paths = set(app.openapi()["paths"])
    assert {"/api/health", "/api/v1"} <= paths
    assert all(path.startswith("/api/") for path in paths)
    assert client.get("/api/openapi.json").status_code == 200
    assert client.get("/api/docs").status_code == 200


def test_v1_info(client):
    response = client.get("/api/v1")
    assert response.status_code == 200
    assert response.json() == {"name": "INTERLOCK API", "api_version": "v1", "version": api.__version__}


def test_unknown_route_returns_json_error(client):
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Not Found", "details": None}}


def test_wrong_method_returns_json_error(client):
    response = client.post("/api/health")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_validation_error_envelope(settings):
    app = create_app(settings)

    class Payload(BaseModel):
        count: int

    @app.post("/api/v1/_validation-probe")
    async def probe(payload: Payload) -> Payload:
        return payload

    with TestClient(app) as client:
        response = client.post("/api/v1/_validation-probe", json={"count": "not-a-number"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["loc"] == ["body", "count"]
    assert error["details"][0]["type"] == "int_parsing"


def test_unhandled_error_envelope(settings):
    app = create_app(settings)

    @app.get("/api/v1/_error-probe")
    async def probe():
        raise RuntimeError("boom")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/_error-probe")
    assert response.status_code == 500
    assert response.json() == {"error": {"code": "internal_error", "message": "Internal server error", "details": None}}


def test_cors_allows_configured_origin(client):
    response = client.options(
        "/api/health",
        headers={"Origin": FRONTEND_ORIGIN, "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN


def test_cors_rejects_unknown_origin(client):
    response = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_settings_from_env():
    settings = Settings.from_env(
        {"CORS_ORIGINS": "http://a.test, http://b.test,", "ENVIRONMENT": "production", "LOG_LEVEL": "debug"}
    )
    assert settings.cors_origins == ("http://a.test", "http://b.test")
    assert settings.environment == "production"
    assert settings.log_level == "DEBUG"


def test_settings_defaults():
    settings = Settings.from_env({})
    assert settings.cors_origins == (FRONTEND_ORIGIN,)
    assert settings.app_name == "INTERLOCK API"

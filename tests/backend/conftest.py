import pytest
from fastapi.testclient import TestClient

from api.config import Settings
from api.main import create_app

FRONTEND_ORIGIN = "http://localhost:3000"


@pytest.fixture
def settings() -> Settings:
    return Settings(cors_origins=(FRONTEND_ORIGIN,))


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client

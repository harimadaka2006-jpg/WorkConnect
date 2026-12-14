
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.database.connection import engine
from app.core.config import settings


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_root(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["status"] == "running"


def test_application_health(client):
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_database_health(client):
    response = client.get("/api/v1/health/database")

    assert response.status_code == 200
    assert response.json()["database"] == "MySQL"
    assert response.json()["connection"] == "successful"


def test_database_connection():
    with engine.connect() as connection:
        result = connection.execute(
            text("SELECT 1")
        ).scalar_one()

        assert result == 1


def test_database_name():
    with engine.connect() as connection:
        result = connection.execute(
            text("SELECT DATABASE()")
        ).scalar_one()

        assert result == "employment_marketplace"


def test_database_configuration():
    assert settings.DB_PORT == 3306
    assert settings.DB_NAME == "employment_marketplace"
    assert settings.database_url.drivername == "mysql+pymysql"


def test_invalid_endpoint(client):
    response = client.get("/invalid-endpoint")

    assert response.status_code == 404


def test_openapi_documentation(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert response.json()["info"]["title"] == settings.APP_NAME

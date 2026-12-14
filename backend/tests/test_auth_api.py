
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

from sqlalchemy.orm import Session

from app.main import app

from app.database.connection import (
    engine,
    get_db,
)

from app.core.security import (
    generate_refresh_token,
)


TEST_PASSWORD = "MarketplaceTest123!"

BASE_URL = "/api/v1/auth"


# ========================================
# Database and API client fixtures
# ========================================

@pytest.fixture
def client():

    connection = engine.connect()

    transaction = connection.begin()

    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    def override_get_db():

        try:

            yield session

        except Exception:

            session.rollback()

            raise

    previous_overrides = (
        app.dependency_overrides.copy()
    )

    app.dependency_overrides[
        get_db
    ] = override_get_db

    try:

        with TestClient(app) as test_client:

            yield test_client

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            previous_overrides
        )

        session.close()

        if transaction.is_active:

            transaction.rollback()

        connection.close()


# ========================================
# Helper functions
# ========================================

def registration_data(**overrides):

    data = {
        "full_name": "API Test User",
        "email": f"{uuid4().hex}@example.com",
        "password": TEST_PASSWORD,
    }

    data.update(overrides)

    return data


def register_user(client, **overrides):

    response = client.post(
        f"{BASE_URL}/register",
        json=registration_data(**overrides),
    )

    assert response.status_code == 201

    return response.json()


def authorization_headers(token):

    return {
        "Authorization": f"Bearer {token}",
    }


# ========================================
# Registration API tests
# ========================================


# Test 1

def test_api_register(client):

    response = client.post(
        f"{BASE_URL}/register",
        json=registration_data(),
    )

    assert response.status_code == 201

    data = response.json()

    assert data["user"]["id"] > 0

    assert data["access_token"]

    assert data["refresh_token"]

    assert data["token_type"] == "bearer"

    assert data["user"]["is_admin"] is False


# Test 2

def test_api_registration_hides_password(
    client,
):

    data = register_user(client)

    assert "password" not in data["user"]

    assert "password_hash" not in data["user"]


# Test 3

def test_api_duplicate_registration(client):

    data = registration_data()

    first = client.post(
        f"{BASE_URL}/register",
        json=data,
    )

    assert first.status_code == 201

    second = client.post(
        f"{BASE_URL}/register",
        json=data,
    )

    assert second.status_code == 409


# Test 4

def test_api_invalid_registration(client):

    response = client.post(
        f"{BASE_URL}/register",
        json=registration_data(
            email="invalid-email"
        ),
    )

    assert response.status_code == 422

    assert TEST_PASSWORD not in response.text


# Test 5

def test_api_admin_self_assignment_rejected(
    client,
):

    response = client.post(
        f"{BASE_URL}/register",
        json=registration_data(
            is_admin=True
        ),
    )

    assert response.status_code == 422


# ========================================
# Login API tests
# ========================================


# Test 6

def test_api_login(client):

    registered = register_user(client)

    response = client.post(
        f"{BASE_URL}/login",
        json={
            "email": registered["user"]["email"],
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["user"]["id"] == (
        registered["user"]["id"]
    )

    assert data["access_token"] != (
        registered["access_token"]
    )


# Test 7

def test_api_wrong_password(client):

    registered = register_user(client)

    response = client.post(
        f"{BASE_URL}/login",
        json={
            "email": registered["user"]["email"],
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 401


# Test 8

def test_api_unknown_account(client):

    response = client.post(
        f"{BASE_URL}/login",
        json={
            "email": f"{uuid4().hex}@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 401

    assert response.json()["detail"] == (
        "Invalid email or password"
    )


# ========================================
# Protected endpoint tests
# ========================================


# Test 9

def test_api_current_user(client):

    registered = register_user(client)

    response = client.get(
        f"{BASE_URL}/me",
        headers=authorization_headers(
            registered["access_token"]
        ),
    )

    assert response.status_code == 200

    assert response.json()["id"] == (
        registered["user"]["id"]
    )


# Test 10

def test_api_missing_access_token(client):

    response = client.get(
        f"{BASE_URL}/me"
    )

    assert response.status_code == 401

    assert response.headers[
        "WWW-Authenticate"
    ] == "Bearer"


# Test 11

def test_api_invalid_access_token(client):

    response = client.get(
        f"{BASE_URL}/me",
        headers=authorization_headers(
            "invalid-access-token"
        ),
    )

    assert response.status_code == 401


# Test 12

def test_api_refresh_token_cannot_authenticate(
    client,
):

    registered = register_user(client)

    response = client.get(
        f"{BASE_URL}/me",
        headers=authorization_headers(
            registered["refresh_token"]
        ),
    )

    assert response.status_code == 401


# ========================================
# Refresh token API tests
# ========================================


# Test 13

def test_api_refresh_rotation(client):

    registered = register_user(client)

    response = client.post(
        f"{BASE_URL}/refresh",
        json={
            "refresh_token":
                registered["refresh_token"],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["refresh_token"] != (
        registered["refresh_token"]
    )

    assert data["access_token"] != (
        registered["access_token"]
    )


# Test 14

def test_api_invalid_refresh_token(client):

    response = client.post(
        f"{BASE_URL}/refresh",
        json={
            "refresh_token":
                generate_refresh_token(),
        },
    )

    assert response.status_code == 401


# Test 15

def test_api_refresh_reuse_detection(client):

    registered = register_user(client)

    old_token = registered["refresh_token"]

    rotated = client.post(
        f"{BASE_URL}/refresh",
        json={
            "refresh_token": old_token,
        },
    )

    assert rotated.status_code == 200

    new_token = rotated.json()["refresh_token"]

    reused = client.post(
        f"{BASE_URL}/refresh",
        json={
            "refresh_token": old_token,
        },
    )

    assert reused.status_code == 401

    latest = client.post(
        f"{BASE_URL}/refresh",
        json={
            "refresh_token": new_token,
        },
    )

    assert latest.status_code == 401


# ========================================
# Logout API tests
# ========================================


# Test 16

def test_api_logout(client):

    registered = register_user(client)

    response = client.post(
        f"{BASE_URL}/logout",
        json={
            "refresh_token":
                registered["refresh_token"],
        },
    )

    assert response.status_code == 200

    assert response.json()["message"] == (
        "Logout successful"
    )


# Test 17

def test_api_logged_out_token_rejected(
    client,
):

    registered = register_user(client)

    token = registered["refresh_token"]

    logout = client.post(
        f"{BASE_URL}/logout",
        json={
            "refresh_token": token,
        },
    )

    assert logout.status_code == 200

    refresh = client.post(
        f"{BASE_URL}/refresh",
        json={
            "refresh_token": token,
        },
    )

    assert refresh.status_code == 401


# Test 18

def test_api_logout_all(client):

    registered = register_user(client)

    second_login = client.post(
        f"{BASE_URL}/login",
        json={
            "email": registered["user"]["email"],
            "password": TEST_PASSWORD,
        },
    )

    assert second_login.status_code == 200

    second_token = (
        second_login.json()["refresh_token"]
    )

    logout = client.post(
        f"{BASE_URL}/logout-all",
        headers=authorization_headers(
            registered["access_token"]
        ),
    )

    assert logout.status_code == 200

    for token in (
        registered["refresh_token"],
        second_token,
    ):

        response = client.post(
            f"{BASE_URL}/refresh",
            json={
                "refresh_token": token,
            },
        )

        assert response.status_code == 401


# Test 19

def test_api_logout_all_requires_authentication(
    client,
):

    response = client.post(
        f"{BASE_URL}/logout-all"
    )

    assert response.status_code == 401


# ========================================
# Security response tests
# ========================================


# Test 20

def test_api_token_response_not_cached(
    client,
):

    response = client.post(
        f"{BASE_URL}/register",
        json=registration_data(),
    )

    assert response.status_code == 201

    assert response.headers[
        "Cache-Control"
    ] == "no-store"


# Test 21

def test_api_validation_does_not_expose_password(
    client,
):

    invalid_password = "abc"

    response = client.post(
        f"{BASE_URL}/register",
        json=registration_data(
            password=invalid_password
        ),
    )

    assert response.status_code == 422

    assert invalid_password not in response.text


# Test 22

def test_api_validation_does_not_expose_refresh_token(
    client,
):

    invalid_token = "secret-invalid-refresh-token"

    response = client.post(
        f"{BASE_URL}/refresh",
        json={
            "refresh_token": invalid_token,
        },
    )

    assert response.status_code == 422

    assert invalid_token not in response.text

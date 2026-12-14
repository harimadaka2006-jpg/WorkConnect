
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
    get_token_user_id,
    hash_refresh_token,
)

from app.repositories import (
    UserRepository,
    TokenRepository,
)


BASE_URL = "/api/v1/auth"

TEST_PASSWORD = "MarketplaceTest123!"


# ========================================
# Test fixtures
# ========================================

@pytest.fixture
def db():

    connection = engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:

        yield session

    finally:

        session.close()

        if transaction.is_active:
            transaction.rollback()

        connection.close()


@pytest.fixture
def client(db):

    def override_get_db():

        try:

            yield db

        except Exception:

            db.rollback()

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


# ========================================
# Helper functions
# ========================================

def register(client):

    response = client.post(
        f"{BASE_URL}/register",
        json={
            "full_name": "Marketplace E2E User",
            "email": f"{uuid4().hex}@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 201

    return response.json()


def login(client, email):

    response = client.post(
        f"{BASE_URL}/login",
        json={
            "email": email,
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200

    return response.json()


def auth_headers(token):

    return {
        "Authorization": f"Bearer {token}"
    }


def refresh(client, token):

    return client.post(
        f"{BASE_URL}/refresh",
        json={
            "refresh_token": token,
        },
    )


# ========================================
# Test 1
# Complete authentication lifecycle
# ========================================

def test_complete_authentication_lifecycle(
    client,
    db,
):

    # Register a new account.

    registered = register(client)

    user_id = registered["user"]["id"]

    email = registered["user"]["email"]

    user_repository = UserRepository(db)

    user = user_repository.get_by_id(
        user_id
    )

    assert user is not None

    assert user.profile is not None

    assert user.password_hash.startswith(
        "$argon2id$"
    )

    # Access a protected endpoint.

    me = client.get(
        f"{BASE_URL}/me",
        headers=auth_headers(
            registered["access_token"]
        ),
    )

    assert me.status_code == 200

    assert me.json()["id"] == user_id

    assert "password_hash" not in me.json()

    # Login through another session.

    logged_in = login(client, email)

    assert logged_in["user"]["id"] == user_id

    # Rotate the refresh token.

    rotated = refresh(
        client,
        logged_in["refresh_token"],
    )

    assert rotated.status_code == 200

    new_tokens = rotated.json()

    assert new_tokens["refresh_token"] != (
        logged_in["refresh_token"]
    )

    assert get_token_user_id(
        new_tokens["access_token"]
    ) == user_id

    # Access protected route again.

    me = client.get(
        f"{BASE_URL}/me",
        headers=auth_headers(
            new_tokens["access_token"]
        ),
    )

    assert me.status_code == 200

    # Logout from the rotated session.

    logout = client.post(
        f"{BASE_URL}/logout",
        json={
            "refresh_token":
                new_tokens["refresh_token"],
        },
    )

    assert logout.status_code == 200

    # Revoked token cannot be refreshed.

    rejected = refresh(
        client,
        new_tokens["refresh_token"],
    )

    assert rejected.status_code == 401

    # Original registration session
    # remains active.

    active_tokens = TokenRepository(
        db
    ).get_active_by_user(user_id)

    assert len(active_tokens) == 1

    assert active_tokens[0].token_hash == (
        hash_refresh_token(
            registered["refresh_token"]
        )
    )


# ========================================
# Test 2
# Multi-device session isolation
# ========================================

def test_multi_device_session_isolation(
    client,
    db,
):

    registered = register(client)

    email = registered["user"]["email"]

    user_id = registered["user"]["id"]

    device_a = login(client, email)

    device_b = login(client, email)

    repository = TokenRepository(db)

    assert len(
        repository.get_active_by_user(user_id)
    ) == 3

    # Logout from device A only.

    response = client.post(
        f"{BASE_URL}/logout",
        json={
            "refresh_token":
                device_a["refresh_token"],
        },
    )

    assert response.status_code == 200

    assert refresh(
        client,
        device_a["refresh_token"],
    ).status_code == 401

    # Device B must remain authenticated.

    rotated_b = refresh(
        client,
        device_b["refresh_token"],
    )

    assert rotated_b.status_code == 200

    assert len(
        repository.get_active_by_user(user_id)
    ) == 2

    # Logout from every session.

    logout_all = client.post(
        f"{BASE_URL}/logout-all",
        headers=auth_headers(
            rotated_b.json()["access_token"]
        ),
    )

    assert logout_all.status_code == 200

    assert repository.get_active_by_user(
        user_id
    ) == []

    assert refresh(
        client,
        registered["refresh_token"],
    ).status_code == 401

    assert refresh(
        client,
        rotated_b.json()["refresh_token"],
    ).status_code == 401


# ========================================
# Test 3
# Compromised refresh token family
# ========================================

def test_compromised_session_recovery(
    client,
    db,
):

    registered = register(client)

    old_token = registered["refresh_token"]

    rotated = refresh(client, old_token)

    assert rotated.status_code == 200

    new_token = rotated.json()["refresh_token"]

    # Simulate reuse of a revoked token.

    replay = refresh(client, old_token)

    assert replay.status_code == 401

    # Replacement token must also be revoked.

    assert refresh(
        client,
        new_token,
    ).status_code == 401

    user_id = registered["user"]["id"]

    repository = TokenRepository(db)

    assert repository.get_active_by_user(
        user_id
    ) == []

    # User can recover through a new login.

    recovered = login(
        client,
        registered["user"]["email"],
    )

    assert recovered["user"]["id"] == user_id

    assert recovered["refresh_token"] != (
        old_token
    )

    assert len(
        repository.get_active_by_user(user_id)
    ) == 1


# ========================================
# Test 4
# Account deactivation
# ========================================

def test_deactivated_account_lifecycle(
    client,
    db,
):

    registered = register(client)

    user_id = registered["user"]["id"]

    user = UserRepository(db).get_by_id(
        user_id
    )

    user.is_active = False

    db.commit()

    # Existing JWT cannot bypass account status.

    protected = client.get(
        f"{BASE_URL}/me",
        headers=auth_headers(
            registered["access_token"]
        ),
    )

    assert protected.status_code == 403

    # Refresh must be rejected.

    rejected_refresh = refresh(
        client,
        registered["refresh_token"],
    )

    assert rejected_refresh.status_code == 403

    # All refresh sessions must be revoked.

    assert TokenRepository(
        db
    ).get_active_by_user(user_id) == []

    # Login must also be rejected.

    rejected_login = client.post(
        f"{BASE_URL}/login",
        json={
            "email": registered["user"]["email"],
            "password": TEST_PASSWORD,
        },
    )

    assert rejected_login.status_code == 403


# ========================================
# Test 5
# OpenAPI authentication documentation
# ========================================

def test_authentication_openapi_contract(
    client,
):

    response = client.get("/openapi.json")

    assert response.status_code == 200

    schema = response.json()

    paths = schema["paths"]

    public_endpoints = [
        "register",
        "login",
        "refresh",
        "logout",
    ]

    for endpoint in public_endpoints:

        path = f"{BASE_URL}/{endpoint}"

        assert path in paths

        assert "post" in paths[path]

        assert not paths[path]["post"].get(
            "security"
        )

    protected_endpoints = [
        ("logout-all", "post"),
        ("me", "get"),
    ]

    for endpoint, method in protected_endpoints:

        path = f"{BASE_URL}/{endpoint}"

        assert path in paths

        assert paths[path][method].get(
            "security"
        )

    security_schemes = schema[
        "components"
    ]["securitySchemes"]

    assert any(
        scheme.get("type") == "http"
        and scheme.get("scheme") == "bearer"
        for scheme in security_schemes.values()
    )

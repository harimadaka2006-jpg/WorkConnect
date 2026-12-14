
from datetime import timedelta
from uuid import uuid4

import jwt
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from sqlalchemy.orm import Session

from app.core.config import settings

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    utc_now,
)

from app.database.connection import (
    engine,
    get_db,
)

from app.api.dependencies import (
    CurrentUser,
    AdminUser,
)

from app.repositories import UserRepository

from app.schemas import UserResponse


TEST_PASSWORD = "MarketplaceTest123!"


# ========================================
# Test-only API
# ========================================
authorization_app= FastAPI()


@authorization_app.get(
    "/protected",
    response_model=UserResponse,
)
def protected_endpoint(
    current_user: CurrentUser,
):

    return current_user


@authorization_app.get("/admin")
def admin_endpoint(
    admin_user: AdminUser,
):

    return {
        "message": "Administrator access granted",
        "user_id": admin_user.id,
    }


# ========================================
# Database fixture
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


# ========================================
# Test client fixture
# ========================================

@pytest.fixture
def client(db):

    def override_get_db():

        try:

            yield db

        except Exception:

            db.rollback()

            raise

    authorization_app.dependency_overrides[
        get_db
    ] = override_get_db

    try:

        with TestClient(authorization_app) as test_client:

            yield test_client

    finally:

        authorization_app.dependency_overrides.clear()


# ========================================
# Helper functions
# ========================================

def create_user(
    db,
    *,
    is_admin=False,
    is_active=True,
):

    repository = UserRepository(db)

    user = repository.create(
        full_name="Authorization Test User",
        email=f"{uuid4().hex}@example.com",
        password_hash=hash_password(
            TEST_PASSWORD
        ),
    )

    user.is_admin = is_admin

    user.is_active = is_active

    db.commit()

    return user


def authorization_headers(token):

    return {
        "Authorization": f"Bearer {token}"
    }


# ========================================
# Authentication tests
# ========================================


# Test 1

def test_active_user_allowed(
    client,
    db,
):

    user = create_user(db)

    user_id = user.id

    token = create_access_token(user_id)

    response = client.get(
        "/protected",
        headers=authorization_headers(token),
    )

    assert response.status_code == 200

    assert response.json()["id"] == user_id


# Test 2

def test_guest_access_rejected(client):

    response = client.get("/protected")

    assert response.status_code == 401

    assert response.headers[
        "WWW-Authenticate"
    ] == "Bearer"


# Test 3

def test_invalid_token_rejected(client):

    response = client.get(
        "/protected",
        headers=authorization_headers(
            "invalid-token"
        ),
    )

    assert response.status_code == 401


# Test 4

def test_inactive_user_rejected(
    client,
    db,
):

    user = create_user(
        db,
        is_active=False,
    )

    token = create_access_token(user.id)

    response = client.get(
        "/protected",
        headers=authorization_headers(token),
    )

    assert response.status_code == 403


# Test 5

def test_missing_user_rejected(
    client,
    db,
):

    user = create_user(db)

    user_id = user.id

    token = create_access_token(user_id)

    db.delete(user)

    db.commit()

    response = client.get(
        "/protected",
        headers=authorization_headers(token),
    )

    assert response.status_code == 401


# Test 6

def test_expired_token_rejected(
    client,
    db,
):

    user = create_user(db)

    payload = decode_access_token(
        create_access_token(user.id)
    )

    now = utc_now()

    payload["iat"] = now - timedelta(hours=2)
    payload["nbf"] = now - timedelta(hours=2)
    payload["exp"] = now - timedelta(hours=1)

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    response = client.get(
        "/protected",
        headers=authorization_headers(token),
    )

    assert response.status_code == 401


# Test 7

def test_forged_token_rejected(
    client,
    db,
):

    user = create_user(db)

    payload = decode_access_token(
        create_access_token(user.id)
    )

    token = jwt.encode(
        payload,
        "invalid-signing-key-" * 5,
        algorithm=settings.JWT_ALGORITHM,
    )

    response = client.get(
        "/protected",
        headers=authorization_headers(token),
    )

    assert response.status_code == 401


# Test 8

def test_wrong_authorization_scheme_rejected(
    client,
    db,
):

    user = create_user(db)

    token = create_access_token(user.id)

    response = client.get(
        "/protected",
        headers={
            "Authorization": f"Basic {token}"
        },
    )

    assert response.status_code == 401


# ========================================
# Administrator authorization tests
# ========================================


# Test 9

def test_admin_access_allowed(
    client,
    db,
):

    admin = create_user(
        db,
        is_admin=True,
    )

    admin_id = admin.id

    token = create_access_token(admin_id)

    response = client.get(
        "/admin",
        headers=authorization_headers(token),
    )

    assert response.status_code == 200

    assert response.json()["user_id"] == admin_id


# Test 10

def test_regular_user_admin_access_rejected(
    client,
    db,
):

    user = create_user(db)

    token = create_access_token(user.id)

    response = client.get(
        "/admin",
        headers=authorization_headers(token),
    )

    assert response.status_code == 403


# Test 11

def test_guest_admin_access_rejected(client):

    response = client.get("/admin")

    assert response.status_code == 401


# Test 12

def test_inactive_admin_rejected(
    client,
    db,
):

    admin = create_user(
        db,
        is_admin=True,
        is_active=False,
    )

    token = create_access_token(admin.id)

    response = client.get(
        "/admin",
        headers=authorization_headers(token),
    )

    assert response.status_code == 403


# Test 13

def test_admin_permission_removal(
    client,
    db,
):

    admin = create_user(
        db,
        is_admin=True,
    )

    token = create_access_token(admin.id)

    admin.is_admin = False

    db.commit()

    response = client.get(
        "/admin",
        headers=authorization_headers(token),
    )

    assert response.status_code == 403


# Test 14

def test_account_deactivation_after_token_issue(
    client,
    db,
):

    user = create_user(db)

    token = create_access_token(user.id)

    user.is_active = False

    db.commit()

    response = client.get(
        "/protected",
        headers=authorization_headers(token),
    )

    assert response.status_code == 403


# Test 15

def test_admin_claim_does_not_grant_permission(
    client,
    db,
):

    user = create_user(db)

    payload = decode_access_token(
        create_access_token(user.id)
    )

    payload["is_admin"] = True

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    response = client.get(
        "/admin",
        headers=authorization_headers(token),
    )

    assert response.status_code == 403

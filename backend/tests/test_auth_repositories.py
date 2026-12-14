
from datetime import timedelta
from uuid import uuid4

import pytest

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.connection import engine

from app.models.user import User

from app.core.security import (
    hash_password,
    verify_password,
    generate_refresh_token,
    hash_refresh_token,
    generate_token_family_id,
    get_refresh_token_expiry,
    utc_now,
)

from app.repositories import (
    UserRepository,
    TokenRepository,
)


TEST_PASSWORD = "MarketplaceTest123!"


# ----------------------------------------
# Database fixture
# ----------------------------------------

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


# ----------------------------------------
# Repository fixtures
# ----------------------------------------

@pytest.fixture
def user_repo(db):

    return UserRepository(db)


@pytest.fixture
def token_repo(db):

    return TokenRepository(db)


# ----------------------------------------
# Helper functions
# ----------------------------------------

def create_test_user(
    user_repo,
    **overrides,
):

    data = {
        "full_name": "Test Marketplace User",
        "email": f"{uuid4().hex}@example.com",
        "password_hash": hash_password(
            TEST_PASSWORD
        ),
    }

    data.update(overrides)

    return user_repo.create(**data)


def create_test_token(
    token_repo,
    user_id,
    **overrides,
):

    raw_token = generate_refresh_token()

    data = {
        "user_id": user_id,
        "token_hash": hash_refresh_token(
            raw_token
        ),
        "family_id": generate_token_family_id(),
        "expires_at": get_refresh_token_expiry(),
    }

    data.update(overrides)

    return token_repo.create(**data)


# ========================================
# User Repository Tests
# ========================================


# Test 1

def test_repository_create_user(user_repo):

    user = create_test_user(user_repo)

    assert user.id is not None

    assert user.full_name == (
        "Test Marketplace User"
    )

    assert verify_password(
        TEST_PASSWORD,
        user.password_hash,
    )


# Test 2

def test_repository_get_user_by_id(user_repo):

    user = create_test_user(user_repo)

    result = user_repo.get_by_id(user.id)

    assert result is not None

    assert result.id == user.id


# Test 3

def test_repository_missing_user(user_repo):

    assert user_repo.get_by_id(-1) is None


# Test 4

def test_repository_get_user_by_email(user_repo):

    user = create_test_user(user_repo)

    result = user_repo.get_by_email(
        user.email.upper()
    )

    assert result is not None

    assert result.id == user.id


# Test 5

def test_repository_email_exists(user_repo):

    user = create_test_user(user_repo)

    assert user_repo.email_exists(user.email)

    assert not user_repo.email_exists(
        f"{uuid4().hex}@example.com"
    )


# Test 6

def test_repository_get_user_by_phone(user_repo):

    phone = "+919000000001"

    user = create_test_user(
        user_repo,
        phone=phone,
    )

    result = user_repo.get_by_phone(phone)

    assert result is not None

    assert result.id == user.id


# Test 7

def test_repository_phone_exists(user_repo):

    phone = "+919000000002"

    create_test_user(
        user_repo,
        phone=phone,
    )

    assert user_repo.phone_exists(phone)

    assert not user_repo.phone_exists(
        "+919000000003"
    )


# Test 8

def test_repository_create_profile(user_repo):

    user = create_test_user(user_repo)

    profile = user_repo.create_profile(
        user.id
    )

    assert profile.id is not None

    assert profile.user_id == user.id

    assert profile.country == "India"

    assert profile.preferred_language == "en"


# Test 9

def test_repository_new_user_permissions(user_repo):

    user = create_test_user(user_repo)

    assert user.is_active is True

    assert user.is_admin is False

    assert user.is_email_verified is False


# Test 10

def test_repository_update_password(user_repo):

    user = create_test_user(user_repo)

    new_password = "NewMarketplacePassword123!"

    new_hash = hash_password(new_password)

    user_repo.update_password_hash(
        user,
        new_hash,
    )

    assert verify_password(
        new_password,
        user.password_hash,
    )

    assert not verify_password(
        TEST_PASSWORD,
        user.password_hash,
    )


# ========================================
# Refresh Token Repository Tests
# ========================================


# Test 11

def test_repository_create_refresh_token(
    user_repo,
    token_repo,
):

    user = create_test_user(user_repo)

    token = create_test_token(
        token_repo,
        user.id,
    )

    assert token.id is not None

    assert token.user_id == user.id

    assert len(token.token_hash) == 64

    assert token.revoked_at is None


# Test 12

def test_repository_get_token_by_hash(
    user_repo,
    token_repo,
):

    user = create_test_user(user_repo)

    token = create_test_token(
        token_repo,
        user.id,
    )

    result = token_repo.get_by_hash(
        token.token_hash,
        for_update=True,
    )

    assert result is not None

    assert result.id == token.id


# Test 13

def test_repository_missing_token(token_repo):

    assert token_repo.get_by_hash(
        "0" * 64
    ) is None


# Test 14

def test_repository_active_tokens(
    user_repo,
    token_repo,
):

    user = create_test_user(user_repo)

    token = create_test_token(
        token_repo,
        user.id,
    )

    active_tokens = token_repo.get_active_by_user(
        user.id
    )

    assert len(active_tokens) == 1

    assert active_tokens[0].id == token.id


# Test 15

def test_repository_expired_tokens_excluded(
    user_repo,
    token_repo,
):

    user = create_test_user(user_repo)

    expired_at = (
        utc_now() - timedelta(days=1)
    ).replace(tzinfo=None)

    create_test_token(
        token_repo,
        user.id,
        expires_at=expired_at,
    )

    assert token_repo.get_active_by_user(
        user.id
    ) == []


# Test 16

def test_repository_mark_token_used(
    user_repo,
    token_repo,
):

    user = create_test_user(user_repo)

    token = create_test_token(
        token_repo,
        user.id,
    )

    token_repo.mark_used(token)

    assert token.last_used_at is not None


# Test 17

def test_repository_revoke_token(
    user_repo,
    token_repo,
):

    user = create_test_user(user_repo)

    token = create_test_token(
        token_repo,
        user.id,
    )

    token_repo.revoke(token)

    assert token.revoked_at is not None

    assert token_repo.get_active_by_user(
        user.id
    ) == []

    # Revoked token must remain available
    # for future reuse detection.

    assert token_repo.get_by_hash(
        token.token_hash
    ) is not None


# Test 18

def test_repository_revoke_token_family(
    user_repo,
    token_repo,
):

    user = create_test_user(user_repo)

    family_id = generate_token_family_id()

    first = create_test_token(
        token_repo,
        user.id,
        family_id=family_id,
    )

    second = create_test_token(
        token_repo,
        user.id,
        family_id=family_id,
    )

    unrelated = create_test_token(
        token_repo,
        user.id,
    )

    count = token_repo.revoke_family(
        user_id=user.id,
        family_id=family_id,
    )

    assert count == 2

    assert first.revoked_at is not None

    assert second.revoked_at is not None

    assert unrelated.revoked_at is None


# Test 19

def test_repository_revoke_all_user_tokens(
    user_repo,
    token_repo,
):

    first_user = create_test_user(user_repo)

    second_user = create_test_user(user_repo)

    first_token = create_test_token(
        token_repo,
        first_user.id,
    )

    second_token = create_test_token(
        token_repo,
        first_user.id,
    )

    unrelated_token = create_test_token(
        token_repo,
        second_user.id,
    )

    count = token_repo.revoke_all_for_user(
        first_user.id
    )

    assert count == 2

    assert first_token.revoked_at is not None

    assert second_token.revoked_at is not None

    assert unrelated_token.revoked_at is None


# Test 20

def test_repository_transaction_rollback(
    db,
    user_repo,
    token_repo,
):

    user = create_test_user(user_repo)

    email = user.email

    user_repo.create_profile(user.id)

    create_test_token(
        token_repo,
        user.id,
    )

    db.rollback()

    result = db.scalar(
        select(User).where(
            User.email == email
        )
    )

    assert result is None

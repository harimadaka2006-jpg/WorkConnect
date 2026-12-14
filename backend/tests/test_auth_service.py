
from datetime import timedelta
from uuid import uuid4

import pytest

from sqlalchemy.orm import Session

from app.database.connection import engine

from app.core.security import (
    verify_password,
    get_token_user_id,
    generate_refresh_token,
    hash_refresh_token,
    utc_now,
)

from app.repositories import (
    UserRepository,
    TokenRepository,
)

from app.schemas import (
    RegisterRequest,
    LoginRequest,
    RefreshTokenRequest,
    LogoutRequest,
)

from app.services import (
    AuthService,
    DuplicateAccountError,
    InvalidCredentialsError,
    InactiveAccountError,
    InvalidRefreshTokenError,
    RefreshTokenReuseError,
    UserNotFoundError,
)


TEST_PASSWORD = "MarketplaceTest123!"


# ========================================
# Fixtures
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
def service(db):

    return AuthService(db)


@pytest.fixture
def user_repo(db):

    return UserRepository(db)


@pytest.fixture
def token_repo(db):

    return TokenRepository(db)


# ========================================
# Helper functions
# ========================================

def registration_request(**overrides):

    data = {
        "full_name": "Test Marketplace User",
        "email": f"{uuid4().hex}@example.com",
        "password": TEST_PASSWORD,
    }

    data.update(overrides)

    return RegisterRequest(**data)


def register_user(service, **overrides):

    return service.register(
        registration_request(**overrides)
    )


# ========================================
# Registration tests
# ========================================


# Test 1

def test_service_registration(service):

    response = register_user(service)

    assert response.user.id > 0
    assert response.user.is_active is True
    assert response.user.is_admin is False
    assert response.token_type == "bearer"

    assert get_token_user_id(
        response.access_token
    ) == response.user.id


# Test 2

def test_service_registration_hashes_password(
    service,
    user_repo,
):

    response = register_user(service)

    user = user_repo.get_by_id(
        response.user.id
    )

    assert user.password_hash != TEST_PASSWORD

    assert user.password_hash.startswith(
        "$argon2id$"
    )

    assert verify_password(
        TEST_PASSWORD,
        user.password_hash,
    )


# Test 3

def test_service_registration_creates_profile(
    service,
    user_repo,
):

    response = register_user(service)

    user = user_repo.get_by_id(
        response.user.id
    )

    assert user.profile is not None
    assert user.profile.country == "India"


# Test 4

def test_service_stores_refresh_token_hash(
    service,
    token_repo,
):

    response = register_user(service)

    token = token_repo.get_by_hash(
        hash_refresh_token(
            response.refresh_token
        )
    )

    assert token is not None

    assert token.user_id == response.user.id

    assert token.token_hash != (
        response.refresh_token
    )

    assert token.revoked_at is None


# Test 5

def test_service_duplicate_email_rejected(
    service,
):

    response = register_user(service)

    with pytest.raises(DuplicateAccountError):

        register_user(
            service,
            email=response.user.email,
        )


# Test 6

def test_service_duplicate_phone_rejected(
    service,
):

    phone = "+919000000010"

    register_user(
        service,
        phone=phone,
    )

    with pytest.raises(DuplicateAccountError):

        register_user(
            service,
            phone=phone,
        )


# Test 7

def test_service_registration_atomicity(
    service,
    user_repo,
    monkeypatch,
):

    request = registration_request()

    def fail_profile_creation(user_id):

        raise RuntimeError(
            "Simulated profile creation failure"
        )

    monkeypatch.setattr(
        service.users,
        "create_profile",
        fail_profile_creation,
    )

    with pytest.raises(RuntimeError):

        service.register(request)

    assert user_repo.get_by_email(
        request.email
    ) is None


# ========================================
# Login tests
# ========================================


# Test 8

def test_service_login(service):

    registration = register_user(service)

    response = service.login(
        LoginRequest(
            email=registration.user.email,
            password=TEST_PASSWORD,
        )
    )

    assert response.user.id == (
        registration.user.id
    )

    assert response.access_token != (
        registration.access_token
    )

    assert response.refresh_token != (
        registration.refresh_token
    )


# Test 9

def test_service_wrong_password_rejected(
    service,
):

    registration = register_user(service)

    with pytest.raises(InvalidCredentialsError):

        service.login(
            LoginRequest(
                email=registration.user.email,
                password="WrongPassword123!",
            )
        )


# Test 10

def test_service_unknown_user_rejected(
    service,
):

    with pytest.raises(InvalidCredentialsError):

        service.login(
            LoginRequest(
                email=f"{uuid4().hex}@example.com",
                password=TEST_PASSWORD,
            )
        )


# Test 11

def test_service_inactive_login_rejected(
    db,
    service,
    user_repo,
):

    registration = register_user(service)

    user = user_repo.get_by_id(
        registration.user.id
    )

    user.is_active = False

    db.commit()

    with pytest.raises(InactiveAccountError):

        service.login(
            LoginRequest(
                email=registration.user.email,
                password=TEST_PASSWORD,
            )
        )


# ========================================
# Refresh token tests
# ========================================


# Test 12

def test_service_refresh_rotation(
    service,
    token_repo,
):

    registration = register_user(service)

    old_hash = hash_refresh_token(
        registration.refresh_token
    )

    response = service.refresh(
        RefreshTokenRequest(
            refresh_token=registration.refresh_token
        )
    )

    assert response.refresh_token != (
        registration.refresh_token
    )

    assert get_token_user_id(
        response.access_token
    ) == registration.user.id

    old_token = token_repo.get_by_hash(
        old_hash
    )

    new_token = token_repo.get_by_hash(
        hash_refresh_token(
            response.refresh_token
        )
    )

    assert old_token.revoked_at is not None
    assert old_token.last_used_at is not None
    assert new_token.revoked_at is None

    assert old_token.family_id == (
        new_token.family_id
    )

    assert old_token.expires_at == (
        new_token.expires_at
    )


# Test 13

def test_service_invalid_refresh_rejected(
    service,
):

    with pytest.raises(
        InvalidRefreshTokenError
    ):

        service.refresh(
            RefreshTokenRequest(
                refresh_token=generate_refresh_token()
            )
        )


# Test 14

def test_service_expired_refresh_rejected(
    db,
    service,
    token_repo,
):

    registration = register_user(service)

    token = token_repo.get_by_hash(
        hash_refresh_token(
            registration.refresh_token
        )
    )

    token.expires_at = (
        utc_now() - timedelta(days=1)
    ).replace(tzinfo=None)

    db.commit()

    with pytest.raises(
        InvalidRefreshTokenError
    ):

        service.refresh(
            RefreshTokenRequest(
                refresh_token=registration.refresh_token
            )
        )


# Test 15

def test_service_refresh_reuse_detection(
    service,
    token_repo,
):

    registration = register_user(service)

    rotated = service.refresh(
        RefreshTokenRequest(
            refresh_token=registration.refresh_token
        )
    )

    with pytest.raises(RefreshTokenReuseError):

        service.refresh(
            RefreshTokenRequest(
                refresh_token=registration.refresh_token
            )
        )

    latest_token = token_repo.get_by_hash(
        hash_refresh_token(
            rotated.refresh_token
        )
    )

    assert latest_token.revoked_at is not None

    assert token_repo.get_active_by_user(
        registration.user.id
    ) == []


# Test 16

def test_service_reuse_isolates_session_family(
    service,
    token_repo,
):

    registration = register_user(service)

    separate_session = service.login(
        LoginRequest(
            email=registration.user.email,
            password=TEST_PASSWORD,
        )
    )

    service.refresh(
        RefreshTokenRequest(
            refresh_token=registration.refresh_token
        )
    )

    with pytest.raises(RefreshTokenReuseError):

        service.refresh(
            RefreshTokenRequest(
                refresh_token=registration.refresh_token
            )
        )

    unrelated_token = token_repo.get_by_hash(
        hash_refresh_token(
            separate_session.refresh_token
        )
    )

    assert unrelated_token.revoked_at is None


# Test 17

def test_service_inactive_refresh_rejected(
    db,
    service,
    user_repo,
    token_repo,
):

    registration = register_user(service)

    user = user_repo.get_by_id(
        registration.user.id
    )

    user.is_active = False

    db.commit()

    with pytest.raises(InactiveAccountError):

        service.refresh(
            RefreshTokenRequest(
                refresh_token=registration.refresh_token
            )
        )

    assert token_repo.get_active_by_user(
        registration.user.id
    ) == []


# ========================================
# Logout tests
# ========================================


# Test 18

def test_service_logout(
    service,
    token_repo,
):

    registration = register_user(service)

    response = service.logout(
        LogoutRequest(
            refresh_token=registration.refresh_token
        )
    )

    assert response.message == "Logout successful"

    token = token_repo.get_by_hash(
        hash_refresh_token(
            registration.refresh_token
        )
    )

    assert token.revoked_at is not None


# Test 19

def test_service_logout_is_idempotent(
    service,
):

    registration = register_user(service)

    request = LogoutRequest(
        refresh_token=registration.refresh_token
    )

    first = service.logout(request)

    second = service.logout(request)

    assert first.message == second.message


# Test 20

def test_service_logout_all(
    service,
    token_repo,
):

    registration = register_user(service)

    service.login(
        LoginRequest(
            email=registration.user.email,
            password=TEST_PASSWORD,
        )
    )

    assert len(
        token_repo.get_active_by_user(
            registration.user.id
        )
    ) == 2

    response = service.logout_all(
        registration.user.id
    )

    assert response.message == (
        "Logged out from all sessions"
    )

    assert token_repo.get_active_by_user(
        registration.user.id
    ) == []


# Test 21

def test_service_logout_other_users_unaffected(
    service,
    token_repo,
):

    first = register_user(service)

    second = register_user(service)

    service.logout_all(first.user.id)

    assert token_repo.get_active_by_user(
        first.user.id
    ) == []

    assert len(
        token_repo.get_active_by_user(
            second.user.id
        )
    ) == 1


# ========================================
# Current user tests
# ========================================


# Test 22

def test_service_get_current_user(service):

    registration = register_user(service)

    response = service.get_current_user(
        registration.user.id
    )

    assert response.id == registration.user.id

    assert "password_hash" not in (
        response.model_dump()
    )


# Test 23

def test_service_missing_current_user(service):

    with pytest.raises(UserNotFoundError):

        service.get_current_user(-1)


# Test 24

def test_service_inactive_current_user(
    db,
    service,
    user_repo,
):

    registration = register_user(service)

    user = user_repo.get_by_id(
        registration.user.id
    )

    user.is_active = False

    db.commit()

    with pytest.raises(InactiveAccountError):

        service.get_current_user(
            registration.user.id
        )

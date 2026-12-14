
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.database.connection import engine

from app.models.user import User

from app.core.security import (
    hash_refresh_token,
    get_token_user_id,
)

from app.repositories import TokenRepository

from app.schemas import (
    RegisterRequest,
    LoginRequest,
    RefreshTokenRequest,
    LogoutRequest,
)

from app.services import (
    AuthService,
    InvalidRefreshTokenError,
    RefreshTokenReuseError,
)


TEST_PASSWORD = "MarketplaceTest123!"


# ========================================
# Temporary committed user fixture
# ========================================

@pytest.fixture
def create_committed_user():

    created_emails = []

    def create():

        email = (
            f"concurrency-{uuid4().hex}"
            "@example.com"
        )

        created_emails.append(email)

        with Session(engine) as db:

            service = AuthService(db)

            return service.register(
                RegisterRequest(
                    full_name="Concurrency Test User",
                    email=email,
                    password=TEST_PASSWORD,
                )
            )

    try:

        yield create

    finally:

        # Delete only accounts generated
        # by this particular test.

        if created_emails:

            with Session(engine) as db:

                db.execute(
                    delete(User).where(
                        User.email.in_(
                            created_emails
                        )
                    )
                )

                db.commit()


# ========================================
# Concurrent execution helper
# ========================================

def run_concurrently(*operations):

    barrier = Barrier(len(operations))

    def execute(operation):

        barrier.wait(timeout=10)

        return operation()

    with ThreadPoolExecutor(
        max_workers=len(operations)
    ) as executor:

        futures = [
            executor.submit(
                execute,
                operation,
            )
            for operation in operations
        ]

        return [
            future.result(timeout=60)
            for future in futures
        ]


# ========================================
# Authentication operation helpers
# ========================================

def refresh_session(raw_token):

    # Each thread receives its own session
    # and independent database transaction.

    with Session(engine) as db:

        service = AuthService(db)

        try:

            response = service.refresh(
                RefreshTokenRequest(
                    refresh_token=raw_token
                )
            )

            return "success", response

        except RefreshTokenReuseError:

            return "reuse", None

        except InvalidRefreshTokenError:

            return "invalid", None


def login_session(email):

    with Session(engine) as db:

        service = AuthService(db)

        return service.login(
            LoginRequest(
                email=email,
                password=TEST_PASSWORD,
            )
        )


def logout_session(raw_token):

    with Session(engine) as db:

        service = AuthService(db)

        return service.logout(
            LogoutRequest(
                refresh_token=raw_token
            )
        )


def logout_all_sessions(user_id):

    with Session(engine) as db:

        service = AuthService(db)

        return service.logout_all(
            user_id
        )


def get_active_token_hashes(user_id):

    with Session(engine) as db:

        repository = TokenRepository(db)

        tokens = repository.get_active_by_user(
            user_id
        )

        return [
            token.token_hash
            for token in tokens
        ]


def get_token_details(raw_token):

    with Session(engine) as db:

        repository = TokenRepository(db)

        token = repository.get_by_hash(
            hash_refresh_token(raw_token)
        )

        assert token is not None

        return {
            "id": token.id,
            "user_id": token.user_id,
            "family_id": token.family_id,
            "expires_at": token.expires_at,
            "revoked_at": token.revoked_at,
            "last_used_at": token.last_used_at,
        }


# ========================================
# Test 1
# Concurrent refresh of the same token
# ========================================

def test_concurrent_same_refresh_token(
    create_committed_user,
):

    registration = create_committed_user()

    old_token = registration.refresh_token

    results = run_concurrently(
        lambda: refresh_session(old_token),
        lambda: refresh_session(old_token),
    )

    statuses = [
        result[0]
        for result in results
    ]

    # Exactly one request may rotate
    # the original refresh token.

    assert statuses.count("success") == 1

    assert statuses.count("reuse") == 1

    successful_response = next(
        response
        for status, response in results
        if status == "success"
    )

    new_token = (
        successful_response.refresh_token
    )

    assert new_token != old_token

    old_details = get_token_details(
        old_token
    )

    new_details = get_token_details(
        new_token
    )

    assert old_details["family_id"] == (
        new_details["family_id"]
    )

    assert old_details["revoked_at"] is not None

    # Reuse detection must revoke
    # the replacement token as well.

    assert new_details["revoked_at"] is not None

    assert get_active_token_hashes(
        registration.user.id
    ) == []


# ========================================
# Test 2
# Concurrent refresh from separate devices
# ========================================

def test_concurrent_independent_sessions(
    create_committed_user,
):

    registration = create_committed_user()

    second_session = login_session(
        registration.user.email
    )

    results = run_concurrently(
        lambda: refresh_session(
            registration.refresh_token
        ),
        lambda: refresh_session(
            second_session.refresh_token
        ),
    )

    assert all(
        status == "success"
        for status, _ in results
    )

    first_response = results[0][1]

    second_response = results[1][1]

    assert first_response.refresh_token != (
        second_response.refresh_token
    )

    first_details = get_token_details(
        first_response.refresh_token
    )

    second_details = get_token_details(
        second_response.refresh_token
    )

    assert first_details["family_id"] != (
        second_details["family_id"]
    )

    assert first_details["revoked_at"] is None

    assert second_details["revoked_at"] is None

    assert len(
        get_active_token_hashes(
            registration.user.id
        )
    ) == 2


# ========================================
# Test 3
# Concurrent logout and refresh
# ========================================

def test_concurrent_logout_and_refresh(
    create_committed_user,
):

    registration = create_committed_user()

    raw_token = registration.refresh_token

    refresh_result, logout_result = (
        run_concurrently(
            lambda: refresh_session(
                raw_token
            ),
            lambda: logout_session(
                raw_token
            ),
        )
    )

    assert logout_result.message == (
        "Logout successful"
    )

    status, response = refresh_result

    # Refresh may succeed before logout,
    # or be rejected after logout.

    assert status in {
        "success",
        "reuse",
        "invalid",
    }

    if status == "success":

        details = get_token_details(
            response.refresh_token
        )

        assert details["revoked_at"] is not None

    assert get_active_token_hashes(
        registration.user.id
    ) == []


# ========================================
# Test 4
# Concurrent logout-all and refresh
# ========================================

def test_concurrent_logout_all_and_refresh(
    create_committed_user,
):

    registration = create_committed_user()

    second_session = login_session(
        registration.user.email
    )

    user_id = registration.user.id

    refresh_result, logout_result = (
        run_concurrently(
            lambda: refresh_session(
                registration.refresh_token
            ),
            lambda: logout_all_sessions(
                user_id
            ),
        )
    )

    assert logout_result.message == (
        "Logged out from all sessions"
    )

    status, response = refresh_result

    assert status in {
        "success",
        "reuse",
        "invalid",
    }

    if status == "success":

        details = get_token_details(
            response.refresh_token
        )

        assert details["revoked_at"] is not None

    second_details = get_token_details(
        second_session.refresh_token
    )

    assert second_details["revoked_at"] is not None

    assert get_active_token_hashes(
        user_id
    ) == []


# ========================================
# Test 5
# Concurrent refresh for different users
# ========================================

def test_concurrent_different_users(
    create_committed_user,
):

    first_user = create_committed_user()

    second_user = create_committed_user()

    results = run_concurrently(
        lambda: refresh_session(
            first_user.refresh_token
        ),
        lambda: refresh_session(
            second_user.refresh_token
        ),
    )

    assert all(
        status == "success"
        for status, _ in results
    )

    first_response = results[0][1]

    second_response = results[1][1]

    assert get_token_user_id(
        first_response.access_token
    ) == first_user.user.id

    assert get_token_user_id(
        second_response.access_token
    ) == second_user.user.id

    assert get_active_token_hashes(
        first_user.user.id
    ) == [
        hash_refresh_token(
            first_response.refresh_token
        )
    ]

    assert get_active_token_hashes(
        second_user.user.id
    ) == [
        hash_refresh_token(
            second_response.refresh_token
        )
    ]


# ========================================
# Test 6
# Revocation persists across connections
# ========================================

def test_reuse_revocation_persists(
    create_committed_user,
):

    registration = create_committed_user()

    status, rotated = refresh_session(
        registration.refresh_token
    )

    assert status == "success"

    reuse_status, _ = refresh_session(
        registration.refresh_token
    )

    assert reuse_status == "reuse"

    # Query through a separate session
    # after the reuse exception.

    details = get_token_details(
        rotated.refresh_token
    )

    assert details["revoked_at"] is not None

    latest_status, _ = refresh_session(
        rotated.refresh_token
    )

    assert latest_status in {
        "reuse",
        "invalid",
    }

    assert get_active_token_hashes(
        registration.user.id
    ) == []


# ========================================
# Test 7
# Concurrent login sessions
# ========================================

def test_concurrent_login_sessions(
    create_committed_user,
):

    registration = create_committed_user()

    email = registration.user.email

    first, second = run_concurrently(
        lambda: login_session(email),
        lambda: login_session(email),
    )

    assert first.user.id == (
        registration.user.id
    )

    assert second.user.id == (
        registration.user.id
    )

    assert first.refresh_token != (
        second.refresh_token
    )

    assert first.access_token != (
        second.access_token
    )

    first_details = get_token_details(
        first.refresh_token
    )

    second_details = get_token_details(
        second.refresh_token
    )

    assert first_details["family_id"] != (
        second_details["family_id"]
    )

    # Initial registration session
    # plus two independent login sessions.

    assert len(
        get_active_token_hashes(
            registration.user.id
        )
    ) == 3

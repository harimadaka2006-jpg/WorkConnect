
from decimal import Decimal
from uuid import uuid4

import pytest

from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.database.connection import engine

from app.core.security import hash_password

from app.repositories import (
    UserRepository,
    ProfileRepository,
)

from app.schemas import (
    ProfileUpdateRequest,
    UserUpdateRequest,
)


TEST_PASSWORD = "MarketplaceTest123!"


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
# Repository fixtures
# ========================================

@pytest.fixture
def user_repo(db):

    return UserRepository(db)


@pytest.fixture
def profile_repo(db):

    return ProfileRepository(db)


# ========================================
# Helper functions
# ========================================

def create_test_user(
    user_repo,
    **overrides,
):

    data = {
        "full_name": "Profile Test User",
        "email": f"{uuid4().hex}@example.com",
        "password_hash": hash_password(
            TEST_PASSWORD
        ),
    }

    data.update(overrides)

    return user_repo.create(**data)


@pytest.fixture
def user(user_repo):

    return create_test_user(user_repo)


@pytest.fixture
def profile(
    user,
    profile_repo,
):

    return profile_repo.create(user.id)


# ========================================
# Profile creation and retrieval
# ========================================


# Test 1

def test_profile_repository_create(
    user,
    profile_repo,
):

    profile = profile_repo.create(
        user.id
    )

    assert profile.id is not None

    assert profile.user_id == user.id

    assert profile.country == "India"

    assert profile.preferred_language == "en"

    assert profile.experience_years == (
        Decimal("0.00")
    )

    assert profile.is_available_for_work is True


# Test 2

def test_profile_repository_get_by_id(
    profile,
    profile_repo,
):

    result = profile_repo.get_by_id(
        profile.id
    )

    assert result is not None

    assert result.id == profile.id


# Test 3

def test_profile_repository_get_by_user_id(
    user,
    profile,
    profile_repo,
):

    result = profile_repo.get_by_user_id(
        user.id
    )

    assert result is not None

    assert result.id == profile.id


# Test 4

def test_profile_repository_exists(
    user,
    profile_repo,
):

    assert not profile_repo.exists_for_user(
        user.id
    )

    profile_repo.create(user.id)

    assert profile_repo.exists_for_user(
        user.id
    )


# Test 5

def test_missing_profile(profile_repo):

    assert profile_repo.get_by_id(-1) is None

    assert profile_repo.get_by_user_id(-1) is None

    assert not profile_repo.exists_for_user(-1)


# ========================================
# Profile update tests
# ========================================


# Test 6

def test_update_profile_information(
    profile,
    profile_repo,
):

    request = ProfileUpdateRequest(
        bio="Experienced agricultural worker",
        location="Amaravati",
        city="Amaravati",
        state="Andhra Pradesh",
        experience_years=Decimal("3.50"),
        preferred_language="te",
    )

    result = profile_repo.update(
        profile,
        request.model_dump(
            exclude_unset=True
        ),
    )

    assert result.bio == (
        "Experienced agricultural worker"
    )

    assert result.city == "Amaravati"

    assert result.experience_years == (
        Decimal("3.50")
    )

    assert result.preferred_language == "te"


# Test 7

def test_profile_partial_update(
    profile,
    profile_repo,
):

    profile_repo.update(
        profile,
        {
            "city": "Amaravati",
            "preferred_language": "te",
        },
    )

    request = ProfileUpdateRequest(
        is_available_for_work=False
    )

    result = profile_repo.update(
        profile,
        request.model_dump(
            exclude_unset=True
        ),
    )

    assert result.is_available_for_work is False

    assert result.city == "Amaravati"

    assert result.preferred_language == "te"


# Test 8

def test_profile_update_coordinates(
    profile,
    profile_repo,
):

    request = ProfileUpdateRequest(
        latitude=Decimal("16.506200"),
        longitude=Decimal("80.648000"),
    )

    result = profile_repo.update(
        profile,
        request.model_dump(
            exclude_unset=True
        ),
    )

    assert result.latitude == (
        Decimal("16.506200")
    )

    assert result.longitude == (
        Decimal("80.648000")
    )


# Test 9

def test_profile_clear_nullable_fields(
    profile,
    profile_repo,
):

    profile_repo.update(
        profile,
        {
            "bio": "Test biography",
            "latitude": Decimal("16.50"),
            "longitude": Decimal("80.64"),
        },
    )

    request = ProfileUpdateRequest(
        bio=None,
        latitude=None,
        longitude=None,
    )

    result = profile_repo.update(
        profile,
        request.model_dump(
            exclude_unset=True
        ),
    )

    assert result.bio is None

    assert result.latitude is None

    assert result.longitude is None


# Test 10

def test_profile_empty_update(
    profile,
    profile_repo,
):

    original_country = profile.country

    original_updated_at = profile.updated_at

    result = profile_repo.update(
        profile,
        {},
    )

    assert result.country == original_country

    assert result.updated_at == (
        original_updated_at
    )


# Test 11

def test_profile_protected_fields_rejected(
    profile,
    profile_repo,
):

    original_user_id = profile.user_id

    with pytest.raises(ValueError):

        profile_repo.update(
            profile,
            {
                "user_id": 500,
                "city": "Amaravati",
            },
        )

    assert profile.user_id == original_user_id

    assert profile.city is None


# ========================================
# Account update tests
# ========================================


# Test 12

def test_update_account_name(
    user,
    user_repo,
):

    request = UserUpdateRequest(
        full_name="  Ravi   Kumar  "
    )

    result = user_repo.update_account(
        user,
        request.model_dump(
            exclude_unset=True
        ),
    )

    assert result.full_name == "Ravi Kumar"


# Test 13

def test_update_account_phone(
    user,
    user_repo,
):

    request = UserUpdateRequest(
        phone="9000000021"
    )

    result = user_repo.update_account(
        user,
        request.model_dump(
            exclude_unset=True
        ),
    )

    assert result.phone == "+919000000021"

    result = user_repo.update_account(
        user,
        {"phone": None},
    )

    assert result.phone is None


# Test 14

def test_duplicate_phone_update_rejected(
    db,
    user_repo,
):

    phone = "+919000000022"

    first = create_test_user(
        user_repo,
        phone=phone,
    )

    second = create_test_user(user_repo)

    assert first.phone == phone

    with pytest.raises(IntegrityError) as error:

        user_repo.update_account(
            second,
            {"phone": phone},
        )

    assert error.value.orig.args[0] == 1062

    db.rollback()


# Test 15

def test_account_protected_fields_rejected(
    user,
    user_repo,
):

    for field, value in [
        ("is_admin", True),
        ("is_active", False),
        ("is_email_verified", True),
        ("email", "changed@example.com"),
        ("password_hash", "invalid-hash"),
    ]:

        with pytest.raises(ValueError):

            user_repo.update_account(
                user,
                {field: value},
            )

    assert user.is_admin is False

    assert user.is_active is True

    assert user.is_email_verified is False


# ========================================
# Transaction rollback
# ========================================


# Test 16

def test_profile_update_transaction_rollback(
    db,
    user,
    profile,
    profile_repo,
    user_repo,
):

    user_id = user.id

    # Release the current savepoint while
    # retaining the outer test transaction.

    db.commit()

    profile = profile_repo.get_by_user_id(
        user_id
    )

    user = user_repo.get_by_id(
        user_id
    )

    original_city = profile.city

    original_name = user.full_name

    profile_repo.update(
        profile,
        {
            "city": "Amaravati",
            "preferred_language": "te",
        },
    )

    user_repo.update_account(
        user,
        {
            "full_name": "Updated Test User",
        },
    )

    db.rollback()

    restored_profile = (
        profile_repo.get_by_user_id(user_id)
    )

    restored_user = user_repo.get_by_id(
        user_id
    )

    assert restored_profile.city == (
        original_city
    )

    assert restored_profile.preferred_language == "en"

    assert restored_user.full_name == (
        original_name
    )

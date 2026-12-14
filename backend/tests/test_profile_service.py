
from decimal import Decimal
from uuid import uuid4

import pytest

from sqlalchemy.orm import Session

from app.database.connection import engine

from app.models.user import User

from app.repositories import (
    UserRepository,
    ProfileRepository,
)

from app.schemas import (
    UserUpdateRequest,
    UserResponse,
    ProfileUpdateRequest,
    ProfileResponse,
)

from app.services import (
    ProfileService,
    ProfileUserNotFoundError,
    ProfileInactiveAccountError,
    ProfileNotFoundError,
    DuplicatePhoneError,
)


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
# Service and repository fixtures
# ========================================

@pytest.fixture
def service(db):

    return ProfileService(db)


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
    profile_repo,
    *,
    phone=None,
    create_profile=True,
):

    user = user_repo.create(
        full_name="Profile Service User",
        email=f"{uuid4().hex}@example.com",
        password_hash="test-only-hash",
        phone=phone,
    )

    if create_profile:

        profile_repo.create(user.id)

    return user


def available_test_phone(user_repo):

    for _ in range(20):

        digits = uuid4().int % 10**9

        phone = f"+919{digits:09d}"

        if not user_repo.phone_exists(phone):

            return phone

    raise RuntimeError(
        "Could not generate unused test phone"
    )


@pytest.fixture
def user(
    db,
    user_repo,
    profile_repo,
):

    user = create_test_user(
        user_repo,
        profile_repo,
    )

    db.commit()

    return user


# ========================================
# Account retrieval and update tests
# ========================================


# Test 1

def test_get_account(
    service,
    user,
):

    response = service.get_account(
        user.id
    )

    assert isinstance(
        response,
        UserResponse,
    )

    assert response.id == user.id

    assert response.email == user.email

    assert response.full_name == (
        "Profile Service User"
    )


# Test 2

def test_account_password_not_exposed(
    service,
    user,
):

    response = service.get_account(
        user.id
    )

    result = response.model_dump()

    assert "password_hash" not in result

    assert "password" not in result


# Test 3

def test_update_account_name(
    service,
    user,
):

    response = service.update_account(
        user.id,
        UserUpdateRequest(
            full_name="  Ravi   Kumar  "
        ),
    )

    assert response.full_name == "Ravi Kumar"


# Test 4

def test_update_account_phone(
    service,
    user,
    user_repo,
):

    phone = available_test_phone(
        user_repo
    )

    response = service.update_account(
        user.id,
        UserUpdateRequest(
            phone=phone[-10:]
        ),
    )

    assert response.phone == phone


# Test 5

def test_remove_account_phone(
    service,
    user,
    user_repo,
):

    user_id = user.id

    phone = available_test_phone(
        user_repo
    )

    service.update_account(
        user_id,
        UserUpdateRequest(
            phone=phone
        ),
    )

    response = service.update_account(
        user_id,
        UserUpdateRequest(
            phone=None
        ),
    )

    assert response.phone is None


# Test 6

def test_keep_existing_phone(
    service,
    user,
    user_repo,
):

    user_id = user.id

    phone = available_test_phone(
        user_repo
    )

    service.update_account(
        user_id,
        UserUpdateRequest(
            phone=phone
        ),
    )

    response = service.update_account(
        user_id,
        UserUpdateRequest(
            phone=phone,
            full_name="Updated User",
        ),
    )

    assert response.phone == phone

    assert response.full_name == (
        "Updated User"
    )


# Test 7

def test_duplicate_phone_rejected(
    db,
    service,
    user,
    user_repo,
    profile_repo,
):

    user_id = user.id

    phone = available_test_phone(
        user_repo
    )

    other = create_test_user(
        user_repo,
        profile_repo,
        phone=phone,
    )

    db.commit()

    assert other.id != user_id

    with pytest.raises(
        DuplicatePhoneError
    ):

        service.update_account(
            user_id,
            UserUpdateRequest(
                phone=phone
            ),
        )

    response = service.get_account(
        user_id
    )

    assert response.phone is None


# Test 8

def test_empty_account_update(
    service,
    user,
):

    original = service.get_account(
        user.id
    )

    updated = service.update_account(
        user.id,
        UserUpdateRequest(),
    )

    assert updated == original


# ========================================
# Profile retrieval and update tests
# ========================================


# Test 9

def test_get_profile(
    service,
    user,
):

    response = service.get_profile(
        user.id
    )

    assert isinstance(
        response,
        ProfileResponse,
    )

    assert response.user_id == user.id


# Test 10

def test_profile_default_values(
    service,
    user,
):

    response = service.get_profile(
        user.id
    )

    assert response.country == "India"

    assert response.preferred_language == "en"

    assert response.experience_years == (
        Decimal("0.00")
    )

    assert response.is_available_for_work is True


# Test 11

def test_update_profile_information(
    service,
    user,
):

    request = ProfileUpdateRequest(
        bio="Experienced agricultural worker",
        location="Amaravati",
        city="Amaravati",
        state="Andhra Pradesh",
        experience_years=Decimal("3.50"),
    )

    response = service.update_profile(
        user.id,
        request,
    )

    assert response.city == "Amaravati"

    assert response.state == "Andhra Pradesh"

    assert response.bio == request.bio

    assert response.experience_years == (
        Decimal("3.50")
    )


# Test 12

def test_profile_partial_update(
    service,
    user,
):

    user_id = user.id

    service.update_profile(
        user_id,
        ProfileUpdateRequest(
            city="Amaravati",
            preferred_language="te",
        ),
    )

    response = service.update_profile(
        user_id,
        ProfileUpdateRequest(
            bio="Agricultural worker"
        ),
    )

    assert response.bio == (
        "Agricultural worker"
    )

    assert response.city == "Amaravati"

    assert response.preferred_language == "te"


# Test 13

def test_update_profile_coordinates(
    service,
    user,
):

    response = service.update_profile(
        user.id,
        ProfileUpdateRequest(
            latitude=Decimal("16.506200"),
            longitude=Decimal("80.648000"),
        ),
    )

    assert response.latitude == (
        Decimal("16.506200")
    )

    assert response.longitude == (
        Decimal("80.648000")
    )


# Test 14

def test_clear_profile_fields(
    service,
    user,
):

    user_id = user.id

    service.update_profile(
        user_id,
        ProfileUpdateRequest(
            bio="Experienced worker",
            latitude=Decimal("16.50"),
            longitude=Decimal("80.64"),
        ),
    )

    response = service.update_profile(
        user_id,
        ProfileUpdateRequest(
            bio=None,
            latitude=None,
            longitude=None,
        ),
    )

    assert response.bio is None

    assert response.latitude is None

    assert response.longitude is None


# Test 15

def test_update_profile_preferences(
    service,
    user,
):

    response = service.update_profile(
        user.id,
        ProfileUpdateRequest(
            preferred_language="hi",
            is_available_for_work=False,
        ),
    )

    assert response.preferred_language == "hi"

    assert response.is_available_for_work is False


# Test 16

def test_empty_profile_update(
    service,
    user,
):

    original = service.get_profile(
        user.id
    )

    updated = service.update_profile(
        user.id,
        ProfileUpdateRequest(),
    )

    assert updated == original


# ========================================
# Account and profile security tests
# ========================================


# Test 17

def test_missing_user_rejected(
    service,
):

    with pytest.raises(
        ProfileUserNotFoundError
    ):

        service.get_account(-1)


# Test 18

def test_missing_profile_rejected(
    db,
    service,
    user_repo,
    profile_repo,
):

    user = create_test_user(
        user_repo,
        profile_repo,
        create_profile=False,
    )

    user_id = user.id

    db.commit()

    with pytest.raises(
        ProfileNotFoundError
    ):

        service.get_profile(user_id)

    assert not profile_repo.exists_for_user(
        user_id
    )


# Test 19

def test_inactive_account_read_rejected(
    db,
    service,
    user,
):

    user_id = user.id

    user.is_active = False

    db.commit()

    with pytest.raises(
        ProfileInactiveAccountError
    ):

        service.get_account(user_id)

    with pytest.raises(
        ProfileInactiveAccountError
    ):

        service.get_profile(user_id)


# Test 20

def test_inactive_account_update_rejected(
    db,
    service,
    user,
):

    user_id = user.id

    user.is_active = False

    db.commit()

    with pytest.raises(
        ProfileInactiveAccountError
    ):

        service.update_account(
            user_id,
            UserUpdateRequest(
                full_name="Unauthorized Update"
            ),
        )

    with pytest.raises(
        ProfileInactiveAccountError
    ):

        service.update_profile(
            user_id,
            ProfileUpdateRequest(
                city="Unauthorized City"
            ),
        )


# Test 21

def test_profile_user_isolation(
    db,
    service,
    user,
    user_repo,
    profile_repo,
):

    first_id = user.id

    second = create_test_user(
        user_repo,
        profile_repo,
    )

    second_id = second.id

    db.commit()

    service.update_profile(
        first_id,
        ProfileUpdateRequest(
            city="Amaravati",
            bio="First user biography",
        ),
    )

    first_profile = service.get_profile(
        first_id
    )

    second_profile = service.get_profile(
        second_id
    )

    assert first_profile.city == (
        "Amaravati"
    )

    assert second_profile.city is None

    assert second_profile.bio is None

    assert first_profile.user_id != (
        second_profile.user_id
    )


# ========================================
# Transaction consistency tests
# ========================================


# Test 22

def test_duplicate_phone_update_atomicity(
    db,
    service,
    user,
    user_repo,
    profile_repo,
):

    user_id = user.id

    original_name = user.full_name

    phone = available_test_phone(
        user_repo
    )

    create_test_user(
        user_repo,
        profile_repo,
        phone=phone,
    )

    db.commit()

    with pytest.raises(
        DuplicatePhoneError
    ):

        service.update_account(
            user_id,
            UserUpdateRequest(
                full_name="Should Not Change",
                phone=phone,
            ),
        )

    restored = service.get_account(
        user_id
    )

    assert restored.full_name == original_name

    assert restored.phone is None


# Test 23

def test_account_update_database_conflict(
    db,
    service,
    user,
    user_repo,
    profile_repo,
    monkeypatch,
):

    user_id = user.id

    original_name = user.full_name

    phone = available_test_phone(
        user_repo
    )

    create_test_user(
        user_repo,
        profile_repo,
        phone=phone,
    )

    db.commit()

    # Simulate a stale duplicate check.
    # The MySQL unique constraint must
    # still prevent duplicate phone numbers.

    monkeypatch.setattr(
        service.users,
        "get_by_phone",
        lambda value: None,
    )

    with pytest.raises(
        DuplicatePhoneError
    ):

        service.update_account(
            user_id,
            UserUpdateRequest(
                full_name="Should Not Change",
                phone=phone,
            ),
        )

    restored = service.get_account(
        user_id
    )

    assert restored.full_name == original_name

    assert restored.phone is None


# Test 24

def test_profile_update_rollback_on_failure(
    service,
    user,
    monkeypatch,
):

    user_id = user.id

    original = service.get_profile(
        user_id
    )

    original_update = (
        service.profiles.update
    )

    def failing_update(profile, updates):

        # Perform the actual database update
        # and flush it, then simulate failure
        # before the service can commit.

        original_update(
            profile,
            updates,
        )

        raise RuntimeError(
            "Simulated transaction failure"
        )

    monkeypatch.setattr(
        service.profiles,
        "update",
        failing_update,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated transaction failure",
    ):

        service.update_profile(
            user_id,
            ProfileUpdateRequest(
                city="Amaravati",
                bio="Should not persist",
            ),
        )

    restored = service.get_profile(
        user_id
    )

    assert restored.city == original.city

    assert restored.bio == original.bio

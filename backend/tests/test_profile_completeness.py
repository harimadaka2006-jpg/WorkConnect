
from decimal import Decimal
from uuid import uuid4

import pytest

from sqlalchemy.orm import Session

from app.database.connection import engine

from app.models.user import User
from app.models.profile import Profile

from app.repositories import (
    UserRepository,
    ProfileRepository,
    SkillRepository,
    UserSkillRepository,
)

from app.schemas import (
    UserUpdateRequest,
    ProfileUpdateRequest,
    ProfileCompletenessResponse,
)

from app.services import (
    ProfileService,
    ProfileUserNotFoundError,
    ProfileInactiveAccountError,
)

from app.services.profile_completeness import (
    PROFILE_WEIGHTS,
    calculate_profile_completeness,
)


# ========================================
# Unit test fixtures
# ========================================

@pytest.fixture
def sample_user():

    return User(
        id=1,
        full_name="Ravi Kumar",
        email="ravi@example.com",
        phone=None,
        password_hash="test-only-hash",
        is_active=True,
        is_admin=False,
        is_email_verified=False,
    )


@pytest.fixture
def sample_profile():

    return Profile(
        id=1,
        user_id=1,
        bio=None,
        location=None,
        city=None,
        state=None,
        country="India",
        latitude=None,
        longitude=None,
        preferred_language="en",
        experience_years=Decimal("0.00"),
        is_available_for_work=True,
        profile_image_url=None,
    )


def calculate(
    user,
    profile,
    skill_count=0,
):

    return calculate_profile_completeness(
        user=user,
        profile=profile,
        skill_count=skill_count,
    )


# ========================================
# Scoring tests
# ========================================


# Test 1

def test_profile_weights_total():

    assert sum(
        PROFILE_WEIGHTS.values()
    ) == 100

    assert len(PROFILE_WEIGHTS) == 10


# Test 2

def test_default_profile_completeness(
    sample_user,
    sample_profile,
):

    response = calculate(
        sample_user,
        sample_profile,
    )

    assert isinstance(
        response,
        ProfileCompletenessResponse,
    )

    assert response.completeness_percentage == 30

    assert response.is_complete is False

    assert set(response.missing_fields) == {
        "phone",
        "bio",
        "location",
        "skills",
        "profile_image_url",
    }


# Test 3

def test_phone_increases_completeness(
    sample_user,
    sample_profile,
):

    sample_user.phone = "+919876543210"

    response = calculate(
        sample_user,
        sample_profile,
    )

    assert response.completeness_percentage == 40

    assert "phone" in response.completed_fields


# Test 4

def test_bio_increases_completeness(
    sample_user,
    sample_profile,
):

    sample_profile.bio = (
        "Experienced agricultural worker"
    )

    response = calculate(
        sample_user,
        sample_profile,
    )

    assert response.completeness_percentage == 40

    assert "bio" in response.completed_fields


# Test 5

def test_skills_increase_completeness(
    sample_user,
    sample_profile,
):

    response = calculate(
        sample_user,
        sample_profile,
        skill_count=1,
    )

    assert response.completeness_percentage == 55

    assert "skills" in response.completed_fields


# Test 6

def test_multiple_skills_do_not_inflate_score(
    sample_user,
    sample_profile,
):

    first = calculate(
        sample_user,
        sample_profile,
        skill_count=1,
    )

    second = calculate(
        sample_user,
        sample_profile,
        skill_count=10,
    )

    assert first == second


# Test 7

def test_profile_image_increases_score(
    sample_user,
    sample_profile,
):

    sample_profile.profile_image_url = (
        "https://example.com/profile.jpg"
    )

    response = calculate(
        sample_user,
        sample_profile,
    )

    assert response.completeness_percentage == 35

    assert (
        "profile_image_url"
        in response.completed_fields
    )


# Test 8

def test_fully_completed_profile(
    sample_user,
    sample_profile,
):

    sample_user.phone = "+919876543210"

    sample_profile.bio = (
        "Experienced agricultural worker"
    )

    sample_profile.city = "Amaravati"

    sample_profile.state = "Andhra Pradesh"

    sample_profile.preferred_language = "te"

    sample_profile.experience_years = (
        Decimal("5.00")
    )

    sample_profile.profile_image_url = (
        "https://example.com/profile.jpg"
    )

    response = calculate(
        sample_user,
        sample_profile,
        skill_count=3,
    )

    assert response.completeness_percentage == 100

    assert response.is_complete is True

    assert response.missing_fields == []

    assert len(response.completed_fields) == 10


# ========================================
# Location validation tests
# ========================================


# Test 9

def test_location_text_completeness(
    sample_user,
    sample_profile,
):

    sample_profile.location = (
        "Amaravati, Andhra Pradesh"
    )

    response = calculate(
        sample_user,
        sample_profile,
    )

    assert response.completeness_percentage == 50

    assert "location" in response.completed_fields


# Test 10

def test_city_and_state_completeness(
    sample_user,
    sample_profile,
):

    sample_profile.city = "Amaravati"

    sample_profile.state = "Andhra Pradesh"

    response = calculate(
        sample_user,
        sample_profile,
    )

    assert response.completeness_percentage == 50

    assert "location" in response.completed_fields


# Test 11

def test_coordinate_completeness(
    sample_user,
    sample_profile,
):

    sample_profile.latitude = Decimal("0.00")

    sample_profile.longitude = Decimal("0.00")

    response = calculate(
        sample_user,
        sample_profile,
    )

    assert response.completeness_percentage == 50

    assert "location" in response.completed_fields


# Test 12

def test_incomplete_location(
    sample_user,
    sample_profile,
):

    sample_profile.city = "Amaravati"

    sample_profile.latitude = Decimal("16.50")

    response = calculate(
        sample_user,
        sample_profile,
    )

    assert response.completeness_percentage == 30

    assert "location" in response.missing_fields


# ========================================
# Edge cases and validation
# ========================================


# Test 13

def test_zero_experience_is_valid(
    sample_user,
    sample_profile,
):

    sample_profile.experience_years = (
        Decimal("0.00")
    )

    response = calculate(
        sample_user,
        sample_profile,
    )

    assert (
        "experience_years"
        in response.completed_fields
    )


# Test 14

def test_unavailable_worker_is_complete(
    sample_user,
    sample_profile,
):

    sample_profile.is_available_for_work = False

    response = calculate(
        sample_user,
        sample_profile,
    )

    assert response.completeness_percentage == 30

    assert (
        "is_available_for_work"
        in response.completed_fields
    )


# Test 15

def test_whitespace_fields_are_missing(
    sample_user,
    sample_profile,
):

    sample_user.phone = "   "

    sample_profile.bio = "   "

    sample_profile.location = "   "

    sample_profile.profile_image_url = "   "

    response = calculate(
        sample_user,
        sample_profile,
    )

    assert response.completeness_percentage == 30

    assert set(response.missing_fields) == {
        "phone",
        "bio",
        "location",
        "skills",
        "profile_image_url",
    }


# Test 16

def test_invalid_calculator_inputs(
    sample_user,
    sample_profile,
):

    with pytest.raises(
        ValueError,
        match="Skill count cannot be negative",
    ):

        calculate(
            sample_user,
            sample_profile,
            skill_count=-1,
        )

    sample_profile.user_id = 999

    with pytest.raises(
        ValueError,
        match="User and profile do not match",
    ):

        calculate(
            sample_user,
            sample_profile,
        )


# ========================================
# MySQL integration fixtures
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

    return ProfileService(db)


@pytest.fixture
def user_id(db):

    user_repo = UserRepository(db)

    profile_repo = ProfileRepository(db)

    user = user_repo.create(
        full_name="Completeness Test User",
        email=f"{uuid4().hex}@example.com",
        password_hash="test-only-hash",
    )

    profile_repo.create(user.id)

    result = user.id

    db.commit()

    return result


# ========================================
# Service integration tests
# ========================================


# Test 17

def test_service_default_completeness(
    service,
    user_id,
):

    response = service.get_profile_completeness(
        user_id
    )

    assert response.completeness_percentage == 30

    assert response.is_complete is False


# Test 18

def test_service_recalculates_after_update(
    service,
    user_id,
):

    service.update_profile(
        user_id,
        ProfileUpdateRequest(
            city="Amaravati",
            state="Andhra Pradesh",
            bio="Experienced farm worker",
        ),
    )

    response = service.get_profile_completeness(
        user_id
    )

    assert response.completeness_percentage == 60

    assert "location" in response.completed_fields

    assert "bio" in response.completed_fields

    # Removing information must reduce
    # the completeness score.

    service.update_profile(
        user_id,
        ProfileUpdateRequest(
            bio=None
        ),
    )

    updated = service.get_profile_completeness(
        user_id
    )

    assert updated.completeness_percentage == 50

    assert "bio" in updated.missing_fields


# Test 19

def test_service_recalculates_after_skill_changes(
    db,
    service,
    user_id,
):

    skill_repo = SkillRepository(db)

    user_skill_repo = UserSkillRepository(db)

    skill = skill_repo.create(
        name=f"Test-{uuid4().hex} Harvesting",
        category="Agriculture",
    )

    association = user_skill_repo.create(
        user_id=user_id,
        skill_id=skill.id,
        experience_years=Decimal("3.00"),
    )

    skill_id = skill.id

    db.commit()

    response = service.get_profile_completeness(
        user_id
    )

    assert response.completeness_percentage == 55

    association = user_skill_repo.get(
        user_id,
        skill_id,
    )

    user_skill_repo.delete(association)

    db.commit()

    updated = service.get_profile_completeness(
        user_id
    )

    assert updated.completeness_percentage == 30

    assert "skills" in updated.missing_fields


# Test 20

def test_completeness_account_security(
    db,
    service,
    user_id,
):

    with pytest.raises(
        ProfileUserNotFoundError
    ):

        service.get_profile_completeness(-1)

    user = UserRepository(db).get_by_id(
        user_id
    )

    user.is_active = False

    db.commit()

    with pytest.raises(
        ProfileInactiveAccountError
    ):

        service.get_profile_completeness(
            user_id
        )

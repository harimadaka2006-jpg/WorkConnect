
from decimal import Decimal
from uuid import uuid4

import pytest

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.connection import engine

from app.repositories import (
    UserRepository,
    SkillRepository,
    UserSkillRepository,
)

from app.schemas import (
    UserSkillCreateRequest,
    UserSkillUpdateRequest,
    UserSkillResponse,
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
# Repository fixtures
# ========================================

@pytest.fixture
def user_repo(db):

    return UserRepository(db)


@pytest.fixture
def skill_repo(db):

    return SkillRepository(db)


@pytest.fixture
def user_skill_repo(db):

    return UserSkillRepository(db)


@pytest.fixture
def prefix():

    return f"Test-{uuid4().hex[:16]}"


# ========================================
# Helper functions
# ========================================

def create_test_user(user_repo):

    return user_repo.create(
        full_name="User Skill Test Worker",
        email=f"{uuid4().hex}@example.com",
        password_hash="test-only-hash",
    )


@pytest.fixture
def user(user_repo):

    return create_test_user(user_repo)


@pytest.fixture
def skill(skill_repo, prefix):

    return skill_repo.create(
        name=f"{prefix} Paddy Harvesting",
        category="Agriculture",
    )


@pytest.fixture
def association(
    user,
    skill,
    user_skill_repo,
):

    return user_skill_repo.create(
        user_id=user.id,
        skill_id=skill.id,
        experience_years=Decimal("2.50"),
    )


# ========================================
# Creation and retrieval tests
# ========================================


# Test 1

def test_create_user_skill(
    user,
    skill,
    user_skill_repo,
):

    request = UserSkillCreateRequest(
        skill_id=skill.id,
        experience_years=Decimal("3.50"),
    )

    association = user_skill_repo.create(
        user_id=user.id,
        **request.model_dump(),
    )

    assert association.user_id == user.id

    assert association.skill_id == skill.id

    assert association.experience_years == (
        Decimal("3.50")
    )


# Test 2

def test_default_skill_experience(
    user,
    skill,
    user_skill_repo,
):

    association = user_skill_repo.create(
        user_id=user.id,
        skill_id=skill.id,
    )

    assert association.experience_years == (
        Decimal("0.00")
    )


# Test 3

def test_get_user_skill(
    association,
    user_skill_repo,
):

    result = user_skill_repo.get(
        association.user_id,
        association.skill_id,
    )

    assert result is not None

    assert result.user_id == (
        association.user_id
    )

    assert result.skill_id == (
        association.skill_id
    )


# Test 4

def test_get_user_skill_for_update(
    association,
    user_skill_repo,
):

    result = user_skill_repo.get(
        association.user_id,
        association.skill_id,
        for_update=True,
    )

    assert result is not None

    assert result.experience_years == (
        Decimal("2.50")
    )


# Test 5

def test_user_skill_exists(
    user,
    skill,
    user_skill_repo,
):

    assert not user_skill_repo.exists(
        user.id,
        skill.id,
    )

    user_skill_repo.create(
        user_id=user.id,
        skill_id=skill.id,
    )

    assert user_skill_repo.exists(
        user.id,
        skill.id,
    )


# ========================================
# Listing and user isolation tests
# ========================================


# Test 6

def test_list_user_skills(
    user,
    skill_repo,
    user_skill_repo,
    prefix,
):

    names = [
        "Crop Planting",
        "Paddy Harvesting",
        "Tractor Operation",
    ]

    for name in reversed(names):

        skill = skill_repo.create(
            name=f"{prefix} {name}",
            category="Agriculture",
        )

        user_skill_repo.create(
            user_id=user.id,
            skill_id=skill.id,
        )

    results = user_skill_repo.list_by_user(
        user.id
    )

    assert len(results) == 3

    assert [
        item.skill.name
        for item in results
    ] == [
        f"{prefix} {name}"
        for name in names
    ]


# Test 7

def test_count_user_skills(
    user,
    skill,
    user_skill_repo,
):

    assert user_skill_repo.count_by_user(
        user.id
    ) == 0

    user_skill_repo.create(
        user_id=user.id,
        skill_id=skill.id,
    )

    assert user_skill_repo.count_by_user(
        user.id
    ) == 1


# Test 8

def test_missing_user_skills(
    user_skill_repo,
):

    assert user_skill_repo.get(
        -1,
        -1,
    ) is None

    assert not user_skill_repo.exists(
        -1,
        -1,
    )

    assert user_skill_repo.list_by_user(
        -1
    ) == []

    assert user_skill_repo.count_by_user(
        -1
    ) == 0


# Test 9

def test_user_skill_isolation(
    user_repo,
    user,
    skill,
    user_skill_repo,
):

    second_user = create_test_user(
        user_repo
    )

    user_skill_repo.create(
        user_id=user.id,
        skill_id=skill.id,
        experience_years=Decimal("2.50"),
    )

    assert user_skill_repo.list_by_user(
        second_user.id
    ) == []

    user_skill_repo.create(
        user_id=second_user.id,
        skill_id=skill.id,
        experience_years=Decimal("5.00"),
    )

    first_skills = (
        user_skill_repo.list_by_user(
            user.id
        )
    )

    second_skills = (
        user_skill_repo.list_by_user(
            second_user.id
        )
    )

    assert len(first_skills) == 1

    assert len(second_skills) == 1

    assert first_skills[0].experience_years == (
        Decimal("2.50")
    )

    assert second_skills[0].experience_years == (
        Decimal("5.00")
    )


# ========================================
# Experience update and validation
# ========================================


# Test 10

def test_update_skill_experience(
    association,
    user_skill_repo,
):

    request = UserSkillUpdateRequest(
        experience_years=Decimal("6.50")
    )

    result = user_skill_repo.update_experience(
        association,
        request.experience_years,
    )

    assert result.experience_years == (
        Decimal("6.50")
    )


# Test 11

def test_reset_skill_experience(
    association,
    user_skill_repo,
):

    result = user_skill_repo.update_experience(
        association,
        Decimal("0.00"),
    )

    assert result.experience_years == (
        Decimal("0.00")
    )


# Test 12

def test_negative_experience_rejected(
    user,
    skill,
    user_skill_repo,
):

    with pytest.raises(ValueError):

        user_skill_repo.create(
            user_id=user.id,
            skill_id=skill.id,
            experience_years=Decimal("-1"),
        )

    assert not user_skill_repo.exists(
        user.id,
        skill.id,
    )


# Test 13

def test_excessive_experience_rejected(
    association,
    user_skill_repo,
):

    with pytest.raises(ValueError):

        user_skill_repo.update_experience(
            association,
            Decimal("81"),
        )

    assert association.experience_years == (
        Decimal("2.50")
    )


# Test 14

def test_invalid_experience_precision(
    association,
    user_skill_repo,
):

    invalid_values = [
        Decimal("2.555"),
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
    ]

    for value in invalid_values:

        with pytest.raises(ValueError):

            user_skill_repo.update_experience(
                association,
                value,
            )

    assert association.experience_years == (
        Decimal("2.50")
    )


# ========================================
# Database integrity tests
# ========================================


# Test 15

def test_duplicate_user_skill_rejected(
    db,
    user,
    skill,
    user_skill_repo,
):

    user_skill_repo.create(
        user_id=user.id,
        skill_id=skill.id,
    )

    # Preserve initial association within
    # the outer test transaction.

    db.commit()

    user_id = user.id
    skill_id = skill.id

    with pytest.raises(IntegrityError) as error:

        user_skill_repo.create(
            user_id=user_id,
            skill_id=skill_id,
        )

    assert error.value.orig.args[0] == 1062

    db.rollback()

    assert user_skill_repo.count_by_user(
        user_id
    ) == 1


# Test 16

def test_invalid_user_foreign_key(
    db,
    skill,
    user_skill_repo,
):

    with pytest.raises(IntegrityError) as error:

        user_skill_repo.create(
            user_id=-1,
            skill_id=skill.id,
        )

    assert error.value.orig.args[0] == 1452

    db.rollback()


# Test 17

def test_invalid_skill_foreign_key(
    db,
    user,
    user_skill_repo,
):

    with pytest.raises(IntegrityError) as error:

        user_skill_repo.create(
            user_id=user.id,
            skill_id=-1,
        )

    assert error.value.orig.args[0] == 1452

    db.rollback()


# ========================================
# Deletion and transaction tests
# ========================================


# Test 18

def test_delete_user_skill(
    association,
    user_repo,
    skill_repo,
    user_skill_repo,
):

    user_id = association.user_id

    skill_id = association.skill_id

    user_skill_repo.delete(association)

    assert not user_skill_repo.exists(
        user_id,
        skill_id,
    )

    assert user_skill_repo.count_by_user(
        user_id
    ) == 0

    # Only the association is deleted.
    # The user and catalogue skill remain.

    assert user_repo.get_by_id(
        user_id
    ) is not None

    assert skill_repo.get_by_id(
        skill_id
    ) is not None


# Test 19

def test_user_skill_transaction_rollback(
    db,
    association,
    user_skill_repo,
):

    user_id = association.user_id

    skill_id = association.skill_id

    db.commit()

    association = user_skill_repo.get(
        user_id,
        skill_id,
    )

    user_skill_repo.update_experience(
        association,
        Decimal("7.50"),
    )

    db.rollback()

    restored = user_skill_repo.get(
        user_id,
        skill_id,
    )

    assert restored is not None

    assert restored.experience_years == (
        Decimal("2.50")
    )


# Test 20

def test_user_skill_response_serialization(
    association,
    user_skill_repo,
):

    result = user_skill_repo.get(
        association.user_id,
        association.skill_id,
    )

    response = UserSkillResponse.model_validate(
        result
    )

    assert response.user_id == (
        association.user_id
    )

    assert response.skill_id == (
        association.skill_id
    )

    assert response.skill.id == (
        association.skill_id
    )

    assert response.skill.category == (
        "Agriculture"
    )

    assert response.experience_years == (
        Decimal("2.50")
    )

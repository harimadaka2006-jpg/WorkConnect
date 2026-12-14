
from decimal import Decimal
from uuid import uuid4

import pytest

from sqlalchemy.orm import Session

from app.database.connection import engine

from app.repositories import (
    UserRepository,
    SkillRepository,
    UserSkillRepository,
)

from app.schemas import (
    SkillCreateRequest,
    SkillUpdateRequest,
    SkillResponse,
    SkillListResponse,
    UserSkillCreateRequest,
    UserSkillUpdateRequest,
    UserSkillResponse,
)

from app.services import (
    SkillService,
    SkillNotFoundError,
    DuplicateSkillError,
    SkillInUseError,
    SkillPermissionError,
    SkillUserNotFoundError,
    SkillInactiveAccountError,
    DuplicateUserSkillError,
    UserSkillNotFoundError,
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
# Repository and service fixtures
# ========================================

@pytest.fixture
def service(db):

    return SkillService(db)


@pytest.fixture
def skill_repo(db):

    return SkillRepository(db)


@pytest.fixture
def user_repo(db):

    return UserRepository(db)


@pytest.fixture
def user_skill_repo(db):

    return UserSkillRepository(db)


@pytest.fixture
def prefix():

    return f"Test-{uuid4().hex[:16]}"


# ========================================
# Helper functions
# ========================================

def create_test_user(
    db,
    user_repo,
    *,
    is_admin=False,
    is_active=True,
):

    user = user_repo.create(
        full_name="Skill Service Test User",
        email=f"{uuid4().hex}@example.com",
        password_hash="test-only-hash",
    )

    user.is_admin = is_admin
    user.is_active = is_active

    db.commit()

    return user.id


@pytest.fixture
def admin_id(db, user_repo):

    return create_test_user(
        db,
        user_repo,
        is_admin=True,
    )


@pytest.fixture
def user_id(db, user_repo):

    return create_test_user(
        db,
        user_repo,
    )


@pytest.fixture
def skill_id(db, skill_repo, prefix):

    skill = skill_repo.create(
        name=f"{prefix} Paddy Harvesting",
        category="Agriculture",
    )

    result = skill.id

    db.commit()

    return result


@pytest.fixture
def assigned_skill(
    service,
    user_id,
    skill_id,
):

    return service.add_user_skill(
        user_id,
        UserSkillCreateRequest(
            skill_id=skill_id,
            experience_years=Decimal("2.50"),
        ),
    )


# ========================================
# Public catalogue operations
# ========================================


# Test 1

def test_get_skill(service, skill_id):

    response = service.get_skill(skill_id)

    assert isinstance(response, SkillResponse)

    assert response.id == skill_id

    assert response.category == "Agriculture"


# Test 2

def test_missing_catalogue_skill(service):

    with pytest.raises(SkillNotFoundError):

        service.get_skill(-1)


# Test 3

def test_list_skills(
    service,
    skill_id,
    prefix,
):

    response = service.list_skills(
        search=prefix,
    )

    assert isinstance(
        response,
        SkillListResponse,
    )

    assert response.total == 1

    assert len(response.items) == 1

    assert response.items[0].id == skill_id


# Test 4

def test_filter_and_paginate_skills(
    db,
    service,
    skill_repo,
    prefix,
):

    category = f"{prefix} Agriculture"

    for i in range(5):

        skill_repo.create(
            name=f"{prefix} Skill {i}",
            category=category,
        )

    db.commit()

    response = service.list_skills(
        category=category,
        page=2,
        page_size=2,
    )

    assert response.total == 5

    assert response.page == 2

    assert response.page_size == 2

    assert len(response.items) == 2

    assert all(
        item.category == category
        for item in response.items
    )


# Test 5

def test_list_skill_categories(
    db,
    service,
    skill_repo,
    prefix,
):

    category = f"{prefix} Agriculture"

    for i in range(2):

        skill_repo.create(
            name=f"{prefix} Category Skill {i}",
            category=category,
        )

    db.commit()

    categories = service.list_categories()

    assert categories.count(category) == 1


# ========================================
# Administrator catalogue operations
# ========================================


# Test 6

def test_admin_create_skill(
    service,
    admin_id,
    prefix,
):

    response = service.create_skill(
        admin_id,
        SkillCreateRequest(
            name=f"{prefix} Plumbing",
            category="Construction",
        ),
    )

    assert response.id > 0

    assert response.name == (
        f"{prefix} Plumbing"
    )

    assert response.category == "Construction"


# Test 7

def test_duplicate_skill_creation(
    service,
    admin_id,
    skill_id,
):

    existing = service.get_skill(skill_id)

    with pytest.raises(DuplicateSkillError):

        service.create_skill(
            admin_id,
            SkillCreateRequest(
                name=existing.name,
                category=existing.category,
            ),
        )


# Test 8

def test_duplicate_skill_case_insensitive(
    service,
    admin_id,
    skill_id,
):

    existing = service.get_skill(skill_id)

    with pytest.raises(DuplicateSkillError):

        service.create_skill(
            admin_id,
            SkillCreateRequest(
                name=existing.name.upper(),
                category="Agriculture",
            ),
        )


# Test 9

def test_admin_update_skill_name(
    service,
    admin_id,
    skill_id,
    prefix,
):

    response = service.update_skill(
        admin_id,
        skill_id,
        SkillUpdateRequest(
            name=f"{prefix} Rice Harvesting",
        ),
    )

    assert response.name == (
        f"{prefix} Rice Harvesting"
    )

    assert response.category == "Agriculture"


# Test 10

def test_admin_update_skill_category(
    service,
    admin_id,
    skill_id,
):

    original = service.get_skill(skill_id)

    response = service.update_skill(
        admin_id,
        skill_id,
        SkillUpdateRequest(
            category="Farming",
        ),
    )

    assert response.category == "Farming"

    assert response.name == original.name


# Test 11

def test_duplicate_skill_update_rejected(
    service,
    admin_id,
    skill_id,
    prefix,
):

    second = service.create_skill(
        admin_id,
        SkillCreateRequest(
            name=f"{prefix} Crop Planting",
            category="Agriculture",
        ),
    )

    with pytest.raises(DuplicateSkillError):

        service.update_skill(
            admin_id,
            skill_id,
            SkillUpdateRequest(
                name=second.name,
            ),
        )


# Test 12

def test_empty_skill_update(
    service,
    admin_id,
    skill_id,
):

    original = service.get_skill(skill_id)

    updated = service.update_skill(
        admin_id,
        skill_id,
        SkillUpdateRequest(),
    )

    assert updated == original


# Test 13

def test_admin_delete_unused_skill(
    service,
    admin_id,
    skill_id,
):

    service.delete_skill(
        admin_id,
        skill_id,
    )

    with pytest.raises(SkillNotFoundError):

        service.get_skill(skill_id)


# Test 14

def test_admin_cannot_delete_assigned_skill(
    service,
    admin_id,
    user_id,
    skill_id,
    assigned_skill,
):

    with pytest.raises(SkillInUseError):

        service.delete_skill(
            admin_id,
            skill_id,
        )

    assert service.get_skill(skill_id).id == skill_id

    associations = service.get_user_skills(
        user_id
    )

    assert len(associations) == 1

    assert associations[0].skill_id == skill_id


# Test 15

def test_delete_after_removing_association(
    service,
    admin_id,
    user_id,
    skill_id,
    assigned_skill,
):

    service.remove_user_skill(
        user_id,
        skill_id,
    )

    service.delete_skill(
        admin_id,
        skill_id,
    )

    with pytest.raises(SkillNotFoundError):

        service.get_skill(skill_id)

    assert service.get_user_skills(user_id) == []


# ========================================
# Personal skill management
# ========================================


# Test 16

def test_add_user_skill(
    service,
    user_id,
    skill_id,
):

    response = service.add_user_skill(
        user_id,
        UserSkillCreateRequest(
            skill_id=skill_id,
            experience_years=Decimal("3.50"),
        ),
    )

    assert isinstance(
        response,
        UserSkillResponse,
    )

    assert response.user_id == user_id

    assert response.skill_id == skill_id

    assert response.experience_years == (
        Decimal("3.50")
    )

    assert response.skill.id == skill_id


# Test 17

def test_add_skill_default_experience(
    service,
    user_id,
    skill_id,
):

    response = service.add_user_skill(
        user_id,
        UserSkillCreateRequest(
            skill_id=skill_id,
        ),
    )

    assert response.experience_years == (
        Decimal("0.00")
    )


# Test 18

def test_duplicate_user_skill_rejected(
    service,
    user_id,
    skill_id,
    assigned_skill,
):

    with pytest.raises(
        DuplicateUserSkillError
    ):

        service.add_user_skill(
            user_id,
            UserSkillCreateRequest(
                skill_id=skill_id,
            ),
        )

    assert len(
        service.get_user_skills(user_id)
    ) == 1


# Test 19

def test_add_nonexistent_skill(
    service,
    user_id,
):

    with pytest.raises(SkillNotFoundError):

        service.add_user_skill(
            user_id,
            UserSkillCreateRequest(
                skill_id=9223372036854775807,
            ),
        )


# Test 20

def test_get_user_skills(
    service,
    user_id,
    skill_id,
    assigned_skill,
):

    results = service.get_user_skills(
        user_id
    )

    assert len(results) == 1

    assert results[0].skill_id == skill_id

    assert results[0].skill.category == (
        "Agriculture"
    )


# Test 21

def test_user_without_skills(
    service,
    user_id,
):

    assert service.get_user_skills(user_id) == []


# Test 22

def test_update_user_skill_experience(
    service,
    user_id,
    skill_id,
    assigned_skill,
):

    response = service.update_user_skill(
        user_id,
        skill_id,
        UserSkillUpdateRequest(
            experience_years=Decimal("5.75"),
        ),
    )

    assert response.experience_years == (
        Decimal("5.75")
    )


# Test 23

def test_update_unassigned_skill_rejected(
    service,
    user_id,
    skill_id,
):

    with pytest.raises(UserSkillNotFoundError):

        service.update_user_skill(
            user_id,
            skill_id,
            UserSkillUpdateRequest(
                experience_years=Decimal("3.00"),
            ),
        )


# Test 24

def test_remove_user_skill(
    service,
    user_id,
    skill_id,
    assigned_skill,
):

    service.remove_user_skill(
        user_id,
        skill_id,
    )

    assert service.get_user_skills(user_id) == []

    # The original catalogue skill remains.

    assert service.get_skill(skill_id).id == skill_id


# Test 25

def test_remove_unassigned_skill_rejected(
    service,
    user_id,
    skill_id,
):

    with pytest.raises(UserSkillNotFoundError):

        service.remove_user_skill(
            user_id,
            skill_id,
        )


# ========================================
# Security and transaction tests
# ========================================


# Test 26

def test_regular_user_admin_operations_rejected(
    service,
    user_id,
    skill_id,
    prefix,
):

    with pytest.raises(SkillPermissionError):

        service.create_skill(
            user_id,
            SkillCreateRequest(
                name=f"{prefix} Unauthorized Skill",
                category="Agriculture",
            ),
        )

    with pytest.raises(SkillPermissionError):

        service.update_skill(
            user_id,
            skill_id,
            SkillUpdateRequest(
                category="Unauthorized",
            ),
        )

    with pytest.raises(SkillPermissionError):

        service.delete_skill(
            user_id,
            skill_id,
        )

    assert service.get_skill(
        skill_id
    ).category == "Agriculture"


# Test 27

def test_inactive_user_operations_rejected(
    db,
    service,
    user_repo,
    skill_id,
):

    inactive_id = create_test_user(
        db,
        user_repo,
        is_active=False,
    )

    with pytest.raises(
        SkillInactiveAccountError
    ):

        service.get_user_skills(inactive_id)

    with pytest.raises(
        SkillInactiveAccountError
    ):

        service.add_user_skill(
            inactive_id,
            UserSkillCreateRequest(
                skill_id=skill_id,
            ),
        )

    with pytest.raises(
        SkillInactiveAccountError
    ):

        service.update_user_skill(
            inactive_id,
            skill_id,
            UserSkillUpdateRequest(
                experience_years=Decimal("2.00"),
            ),
        )

    with pytest.raises(
        SkillInactiveAccountError
    ):

        service.remove_user_skill(
            inactive_id,
            skill_id,
        )


# Test 28

def test_missing_user_rejected(
    service,
    skill_id,
):

    with pytest.raises(
        SkillUserNotFoundError
    ):

        service.get_user_skills(-1)

    with pytest.raises(
        SkillUserNotFoundError
    ):

        service.add_user_skill(
            -1,
            UserSkillCreateRequest(
                skill_id=skill_id,
            ),
        )


# Test 29

def test_user_skill_ownership_isolation(
    db,
    service,
    user_repo,
    user_id,
    skill_id,
    assigned_skill,
):

    other_id = create_test_user(
        db,
        user_repo,
    )

    with pytest.raises(UserSkillNotFoundError):

        service.remove_user_skill(
            other_id,
            skill_id,
        )

    with pytest.raises(UserSkillNotFoundError):

        service.update_user_skill(
            other_id,
            skill_id,
            UserSkillUpdateRequest(
                experience_years=Decimal("10.00"),
            ),
        )

    service.add_user_skill(
        other_id,
        UserSkillCreateRequest(
            skill_id=skill_id,
            experience_years=Decimal("7.00"),
        ),
    )

    first_user_skills = (
        service.get_user_skills(user_id)
    )

    second_user_skills = (
        service.get_user_skills(other_id)
    )

    assert first_user_skills[0].experience_years == (
        Decimal("2.50")
    )

    assert second_user_skills[0].experience_years == (
        Decimal("7.00")
    )


# Test 30

def test_skill_assignment_rollback(
    service,
    user_id,
    skill_id,
    monkeypatch,
):

    original_create = (
        service.user_skills.create
    )

    def failing_create(**kwargs):

        original_create(**kwargs)

        raise RuntimeError(
            "Simulated assignment failure"
        )

    monkeypatch.setattr(
        service.user_skills,
        "create",
        failing_create,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated assignment failure",
    ):

        service.add_user_skill(
            user_id,
            UserSkillCreateRequest(
                skill_id=skill_id,
                experience_years=Decimal("3.00"),
            ),
        )

    assert service.get_user_skills(user_id) == []

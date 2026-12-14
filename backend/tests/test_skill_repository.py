
from decimal import Decimal
from uuid import uuid4

import pytest

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.connection import engine

from app.models.user_skill import UserSkill

from app.repositories import (
    SkillRepository,
    UserRepository,
)

from app.schemas import (
    SkillCreateRequest,
    SkillUpdateRequest,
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
# Repository fixture
# ========================================

@pytest.fixture
def skill_repo(db):

    return SkillRepository(db)


@pytest.fixture
def prefix():

    return f"Test-{uuid4().hex[:16]}"


# ========================================
# Helper functions
# ========================================

def create_skill(
    skill_repo,
    prefix,
    *,
    name="Paddy Harvesting",
    category="Agriculture",
):

    return skill_repo.create(
        name=f"{prefix} {name}",
        category=category,
    )


@pytest.fixture
def skill(skill_repo, prefix):

    return create_skill(
        skill_repo,
        prefix,
    )


# ========================================
# Creation and retrieval tests
# ========================================


# Test 1

def test_skill_repository_create(
    skill_repo,
    prefix,
):

    request = SkillCreateRequest(
        name=f"{prefix} Paddy Harvesting",
        category="Agriculture",
    )

    skill = skill_repo.create(
        **request.model_dump()
    )

    assert skill.id is not None

    assert skill.name == (
        f"{prefix} Paddy Harvesting"
    )

    assert skill.category == "Agriculture"

    assert skill.created_at is not None

    assert skill.updated_at is not None


# Test 2

def test_skill_normalization(
    skill_repo,
    prefix,
):

    skill = skill_repo.create(
        name=f"  {prefix}  Crop   Planting  ",
        category="  Agriculture  ",
    )

    assert skill.name == (
        f"{prefix} Crop Planting"
    )

    assert skill.category == "Agriculture"


# Test 3

def test_skill_get_by_id(
    skill_repo,
    skill,
):

    result = skill_repo.get_by_id(
        skill.id,
        for_update=True,
    )

    assert result is not None

    assert result.id == skill.id


# Test 4

def test_skill_get_by_name(
    skill_repo,
    skill,
):

    result = skill_repo.get_by_name(
        skill.name.upper()
    )

    assert result is not None

    assert result.id == skill.id


# Test 5

def test_skill_name_exists(
    skill_repo,
    skill,
):

    assert skill_repo.name_exists(
        skill.name
    )

    assert not skill_repo.name_exists(
        skill.name,
        exclude_skill_id=skill.id,
    )


# Test 6

def test_missing_skill(
    skill_repo,
    prefix,
):

    assert skill_repo.get_by_id(-1) is None

    assert skill_repo.get_by_name(
        f"{prefix} Missing"
    ) is None

    assert not skill_repo.name_exists(
        f"{prefix} Missing"
    )


# Test 7

def test_duplicate_skill_rejected(
    db,
    skill_repo,
    skill,
):

    with pytest.raises(IntegrityError) as error:

        skill_repo.create(
            name=skill.name,
            category="Agriculture",
        )

    assert error.value.orig.args[0] == 1062

    db.rollback()


# ========================================
# Search and pagination tests
# ========================================


# Test 8

def test_skill_search(
    skill_repo,
    prefix,
):

    create_skill(
        skill_repo,
        prefix,
        name="Paddy Harvesting",
    )

    create_skill(
        skill_repo,
        prefix,
        name="Crop Planting",
    )

    items, total = skill_repo.list_skills(
        search=f"{prefix} paddy",
    )

    assert total == 1

    assert len(items) == 1

    assert items[0].name.endswith(
        "Paddy Harvesting"
    )


# Test 9

def test_skill_search_case_insensitive(
    skill_repo,
    prefix,
):

    create_skill(
        skill_repo,
        prefix,
        name="Electrical Wiring",
        category="Electrical",
    )

    items, total = skill_repo.list_skills(
        search=f"{prefix} ELECTRICAL".upper()
    )

    assert total == 1

    assert items[0].category == "Electrical"


# Test 10

def test_skill_search_by_category(
    skill_repo,
    prefix,
):

    category = f"{prefix} Agriculture"

    create_skill(
        skill_repo,
        prefix,
        category=category,
    )

    items, total = skill_repo.list_skills(
        search=category,
    )

    assert total == 1

    assert items[0].category == category


# Test 11

def test_skill_category_filter(
    skill_repo,
    prefix,
):

    category = f"{prefix} Agriculture"

    create_skill(
        skill_repo,
        prefix,
        name="Harvesting",
        category=category,
    )

    create_skill(
        skill_repo,
        prefix,
        name="Planting",
        category=category,
    )

    create_skill(
        skill_repo,
        prefix,
        name="Plumbing",
        category=f"{prefix} Construction",
    )

    items, total = skill_repo.list_skills(
        category=category.lower(),
    )

    assert total == 2

    assert len(items) == 2

    assert all(
        item.category == category
        for item in items
    )


# Test 12

def test_combined_search_and_category(
    skill_repo,
    prefix,
):

    category = f"{prefix} Agriculture"

    create_skill(
        skill_repo,
        prefix,
        name="Machine Operation",
        category=category,
    )

    create_skill(
        skill_repo,
        prefix,
        name="Machine Repair",
        category=f"{prefix} Manufacturing",
    )

    items, total = skill_repo.list_skills(
        search=f"{prefix} Machine",
        category=category,
    )

    assert total == 1

    assert items[0].name.endswith(
        "Machine Operation"
    )


# Test 13

def test_skill_pagination(
    skill_repo,
    prefix,
):

    for number in range(5):

        create_skill(
            skill_repo,
            prefix,
            name=f"Skill {number}",
        )

    first_page, first_total = (
        skill_repo.list_skills(
            search=prefix,
            page=1,
            page_size=2,
        )
    )

    second_page, second_total = (
        skill_repo.list_skills(
            search=prefix,
            page=2,
            page_size=2,
        )
    )

    third_page, third_total = (
        skill_repo.list_skills(
            search=prefix,
            page=3,
            page_size=2,
        )
    )

    assert first_total == 5

    assert second_total == 5

    assert third_total == 5

    assert len(first_page) == 2

    assert len(second_page) == 2

    assert len(third_page) == 1

    all_ids = [
        item.id
        for item in (
            first_page
            + second_page
            + third_page
        )
    ]

    assert len(set(all_ids)) == 5


# Test 14

def test_skill_empty_results(
    skill_repo,
    prefix,
):

    items, total = skill_repo.list_skills(
        search=f"{prefix} nonexistent"
    )

    assert items == []

    assert total == 0


# Test 15

def test_invalid_skill_pagination(
    skill_repo,
):

    for page, page_size in [
        (0, 20),
        (-1, 20),
        (1, 0),
        (1, 101),
    ]:

        with pytest.raises(ValueError):

            skill_repo.list_skills(
                page=page,
                page_size=page_size,
            )


# Test 16

def test_search_wildcards_are_literal(
    skill_repo,
    prefix,
):

    create_skill(
        skill_repo,
        prefix,
        name="100% Accuracy",
    )

    create_skill(
        skill_repo,
        prefix,
        name="1000 Accuracy",
    )

    items, total = skill_repo.list_skills(
        search=f"{prefix} 100%",
    )

    assert total == 1

    assert items[0].name.endswith(
        "100% Accuracy"
    )


# ========================================
# Skill update tests
# ========================================


# Test 17

def test_skill_update_name(
    skill_repo,
    skill,
    prefix,
):

    request = SkillUpdateRequest(
        name=f"{prefix} Rice Harvesting"
    )

    result = skill_repo.update(
        skill,
        request.model_dump(
            exclude_unset=True
        ),
    )

    assert result.name == (
        f"{prefix} Rice Harvesting"
    )

    assert result.category == "Agriculture"


# Test 18

def test_skill_update_category(
    skill_repo,
    skill,
):

    original_name = skill.name

    result = skill_repo.update(
        skill,
        {
            "category": "Farming",
        },
    )

    assert result.category == "Farming"

    assert result.name == original_name

    # Null categories must be rejected.

    with pytest.raises(ValueError):

        skill_repo.update(
            skill,
            {
                "category": None,
            },
        )

    assert skill.category == "Farming"



# Test 19

def test_skill_protected_fields_rejected(
    skill_repo,
    skill,
):

    original_id = skill.id

    with pytest.raises(ValueError):

        skill_repo.update(
            skill,
            {
                "id": 500,
                "name": "Invalid Update",
            },
        )

    assert skill.id == original_id

    assert skill.name != "Invalid Update"


# Test 20

def test_skill_empty_update(
    skill_repo,
    skill,
):

    original_name = skill.name

    original_updated_at = skill.updated_at

    result = skill_repo.update(
        skill,
        {},
    )

    assert result.name == original_name

    assert result.updated_at == (
        original_updated_at
    )


# ========================================
# User association tests
# ========================================


# Test 21

def test_skill_count_associated_users(
    db,
    skill_repo,
    skill,
):

    assert skill_repo.count_users(
        skill.id
    ) == 0

    user_repo = UserRepository(db)

    for _ in range(2):

        user = user_repo.create(
            full_name="Skill Association User",
            email=(
                f"{uuid4().hex}@example.com"
            ),
            password_hash="test-only-hash",
        )

        user_skill = UserSkill(
            user_id=user.id,
            skill_id=skill.id,
            experience_years=Decimal("2.50"),
        )

        db.add(user_skill)

    db.flush()

    assert skill_repo.count_users(
        skill.id
    ) == 2


# ========================================
# Deletion and transaction tests
# ========================================


# Test 22

def test_list_distinct_categories(
    skill_repo,
    prefix,
):

    agriculture = f"{prefix} Agriculture"

    construction = f"{prefix} Construction"

    create_skill(
        skill_repo,
        prefix,
        name="Harvesting",
        category=agriculture,
    )

    create_skill(
        skill_repo,
        prefix,
        name="Planting",
        category=agriculture,
    )

    create_skill(
        skill_repo,
        prefix,
        name="Bricklaying",
        category=construction,
    )

    categories = skill_repo.list_categories()

    assert categories.count(agriculture) == 1

    assert categories.count(construction) == 1

    assert None not in categories

    assert "" not in categories



# Test 23

def test_skill_deletion(
    skill_repo,
    skill,
):

    skill_id = skill.id

    skill_repo.delete(skill)

    assert skill_repo.get_by_id(
        skill_id
    ) is None


# Test 24

def test_skill_transaction_rollback(
    db,
    skill_repo,
    skill,
    prefix,
):

    skill_id = skill.id

    original_name = skill.name

    # Release the savepoint while keeping
    # the outer test transaction active.

    db.commit()

    skill = skill_repo.get_by_id(
        skill_id
    )

    skill_repo.update(
        skill,
        {
            "name": f"{prefix} Updated",
        },
    )

    db.rollback()

    restored = skill_repo.get_by_id(
        skill_id
    )

    assert restored is not None

    assert restored.name == original_name


# ========================================
# Additional database alignment tests
# ========================================


# Test 25

def test_null_skill_category_rejected(
    skill_repo,
    prefix,
):

    with pytest.raises(ValueError):

        skill_repo.create(
            name=f"{prefix} Harvesting",
            category=None,
        )


# Test 26

def test_blank_skill_category_rejected(
    skill_repo,
    prefix,
):

    with pytest.raises(ValueError):

        skill_repo.create(
            name=f"{prefix} Harvesting",
            category="   ",
        )


# Test 27

def test_skill_name_accepts_150_characters(
    skill_repo,
    prefix,
):

    name = prefix.ljust(150, "x")

    skill = skill_repo.create(
        name=name,
        category="Agriculture",
    )

    assert len(skill.name) == 150

    assert skill.name == name


# Test 28

def test_skill_name_exceeding_150_rejected(
    skill_repo,
):

    with pytest.raises(ValueError):

        skill_repo.create(
            name="x" * 151,
            category="Agriculture",
        )

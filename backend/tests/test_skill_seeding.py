
from uuid import uuid4

import pytest

from sqlalchemy.orm import Session

from app.database.connection import engine

from app.data.skill_catalogue import (
    SKILL_CATALOGUE,
    TOTAL_CATEGORIES,
    TOTAL_SKILLS,
    get_catalogue_entries,
)

from app.repositories import SkillRepository

from app.scripts.seed_skills import (
    SeedResult,
    validate_catalogue,
    seed_skills,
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


@pytest.fixture
def repository(db):

    return SkillRepository(db)


@pytest.fixture
def prefix():

    return f"Test-{uuid4().hex[:16]}"


@pytest.fixture
def sample_entries(prefix):

    return (
        (
            f"{prefix} Paddy Harvesting",
            "Agriculture",
        ),
        (
            f"{prefix} Bricklaying",
            "Construction",
        ),
        (
            f"{prefix} House Cleaning",
            "Household Services",
        ),
    )


# ========================================
# Catalogue integrity tests
# ========================================


# Test 1

def test_catalogue_category_count():

    assert TOTAL_CATEGORIES == 15

    assert len(SKILL_CATALOGUE) == 15


# Test 2

def test_catalogue_skill_count():

    assert TOTAL_SKILLS == 150

    assert len(get_catalogue_entries()) == 150


# Test 3

def test_every_category_contains_ten_skills():

    assert all(
        len(skills) == 10

        for skills
        in SKILL_CATALOGUE.values()
    )


# Test 4

def test_catalogue_skill_names_are_unique():

    entries = get_catalogue_entries()

    names = [
        name.casefold()
        for name, category in entries
    ]

    assert len(names) == len(set(names))


# Test 5

def test_catalogue_respects_database_limits():

    for name, category in get_catalogue_entries():

        assert 2 <= len(name) <= 150

        assert 1 <= len(category) <= 100

        assert name == name.strip()

        assert category == category.strip()


# Test 6

def test_catalogue_validation():

    validated = validate_catalogue(
        get_catalogue_entries()
    )

    assert len(validated) == 150


# ========================================
# Catalogue validation tests
# ========================================


# Test 7

def test_duplicate_catalogue_entry_rejected():

    entries = (
        ("Paddy Harvesting", "Agriculture"),
        ("Paddy Harvesting", "General Labour"),
    )

    with pytest.raises(
        ValueError,
        match="Duplicate catalogue skill",
    ):

        validate_catalogue(entries)


# Test 8

def test_case_insensitive_duplicate_rejected():

    entries = (
        ("Paddy Harvesting", "Agriculture"),
        ("PADDY HARVESTING", "Agriculture"),
    )

    with pytest.raises(ValueError):

        validate_catalogue(entries)


# Test 9

def test_blank_category_rejected():

    with pytest.raises(ValueError):

        validate_catalogue(
            (
                ("Paddy Harvesting", "   "),
            )
        )


# Test 10

def test_invalid_skill_name_rejected():

    with pytest.raises(ValueError):

        validate_catalogue(
            (
                (" ", "Agriculture"),
            )
        )


# Test 11

def test_catalogue_normalization():

    result = validate_catalogue(
        (
            (
                "  Paddy   Harvesting  ",
                "  Agriculture  ",
            ),
        )
    )

    assert result == [
        (
            "Paddy Harvesting",
            "Agriculture",
        )
    ]


# ========================================
# MySQL seeding tests
# ========================================


# Test 12

def test_seed_new_skills(
    db,
    repository,
    sample_entries,
):

    result = seed_skills(
        db,
        entries=sample_entries,
    )

    assert isinstance(result, SeedResult)

    assert result.total == 3

    assert result.inserted == 3

    assert result.skipped == 0

    for name, category in sample_entries:

        skill = repository.get_by_name(name)

        assert skill is not None

        assert skill.category == category


# Test 13

def test_seed_is_idempotent(
    db,
    sample_entries,
):

    first = seed_skills(
        db,
        entries=sample_entries,
    )

    second = seed_skills(
        db,
        entries=sample_entries,
    )

    assert first.inserted == 3

    assert first.skipped == 0

    assert second.inserted == 0

    assert second.skipped == 3


# Test 14

def test_seed_skips_existing_skill(
    db,
    repository,
    sample_entries,
):

    name, category = sample_entries[0]

    repository.create(
        name=name,
        category=category,
    )

    result = seed_skills(
        db,
        entries=sample_entries,
    )

    assert result.total == 3

    assert result.inserted == 2

    assert result.skipped == 1


# Test 15

def test_seed_preserves_existing_category(
    db,
    repository,
    sample_entries,
):

    name, category = sample_entries[0]

    existing = repository.create(
        name=name,
        category="Custom Category",
    )

    existing_id = existing.id

    result = seed_skills(
        db,
        entries=sample_entries,
    )

    stored = repository.get_by_name(name)

    assert result.skipped == 1

    assert stored.id == existing_id

    assert stored.category == "Custom Category"


# Test 16

def test_seed_skips_case_insensitive_existing(
    db,
    repository,
    sample_entries,
):

    name, category = sample_entries[0]

    repository.create(
        name=name.upper(),
        category=category,
    )

    result = seed_skills(
        db,
        entries=sample_entries,
    )

    assert result.inserted == 2

    assert result.skipped == 1


# Test 17

def test_seed_dry_run(
    db,
    repository,
    sample_entries,
):

    result = seed_skills(
        db,
        entries=sample_entries,
        dry_run=True,
    )

    assert result.total == 3

    assert result.inserted == 3

    assert result.skipped == 0

    for name, category in sample_entries:

        assert repository.get_by_name(
            name
        ) is None


# Test 18

def test_seed_validation_before_writes(
    db,
    repository,
    prefix,
):

    valid_name = f"{prefix} Gardening"

    entries = (
        (valid_name, "Gardening"),
        ("Invalid Category Skill", None),
    )

    with pytest.raises(ValueError):

        seed_skills(
            db,
            entries=entries,
        )

    assert repository.get_by_name(
        valid_name
    ) is None


# Test 19

def test_seed_transaction_rollback(
    db,
    repository,
    sample_entries,
    monkeypatch,
):

    original_create = SkillRepository.create

    calls = 0

    def failing_create(self, **kwargs):

        nonlocal calls

        calls += 1

        if calls == 2:

            raise RuntimeError(
                "Simulated seeding failure"
            )

        return original_create(
            self,
            **kwargs,
        )

    monkeypatch.setattr(
        SkillRepository,
        "create",
        failing_create,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated seeding failure",
    ):

        seed_skills(
            db,
            entries=sample_entries,
        )

    # The caller owns the transaction.

    db.rollback()

    for name, category in sample_entries:

        assert repository.get_by_name(
            name
        ) is None


# Test 20

def test_full_catalogue_seed(
    db,
    repository,
):

    entries = get_catalogue_entries()

    first = seed_skills(db)

    assert first.total == 150

    assert (
        first.inserted + first.skipped
    ) == 150

    for name, category in entries:

        skill = repository.get_by_name(name)

        assert skill is not None

    second = seed_skills(db)

    assert second.total == 150

    assert second.inserted == 0

    assert second.skipped == 150

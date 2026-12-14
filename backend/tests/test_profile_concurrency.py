
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from decimal import Decimal
from uuid import uuid4

import pytest

from sqlalchemy import delete

from app.database.connection import SessionLocal

from app.models.user import User
from app.models.skill import Skill

from app.repositories import (
    UserRepository,
    ProfileRepository,
    SkillRepository,
)

from app.schemas import (
    UserUpdateRequest,
    UserSkillCreateRequest,
    UserSkillUpdateRequest,
)

from app.services import (
    ProfileService,
    SkillService,
    DuplicatePhoneError,
    DuplicateUserSkillError,
    SkillInUseError,
    SkillNotFoundError,
)


# ========================================
# Real committed database fixture
# ========================================

@pytest.fixture
def records():

    emails = []
    skill_names = []

    def create_user(*, is_admin=False):

        email = f"{uuid4().hex}@example.com"

        emails.append(email)

        with SessionLocal() as db:

            user_repo = UserRepository(db)

            profile_repo = ProfileRepository(db)

            user = user_repo.create(
                full_name="Concurrency Test User",
                email=email,
                password_hash="test-only-hash",
            )

            user.is_admin = is_admin

            profile_repo.create(user.id)

            user_id = user.id

            db.commit()

            return user_id

    def create_skill():

        name = f"Concurrency-{uuid4().hex}"

        skill_names.append(name)

        with SessionLocal() as db:

            skill = SkillRepository(db).create(
                name=name,
                category="Concurrency Testing",
            )

            skill_id = skill.id

            db.commit()

            return skill_id

    try:

        yield create_user, create_skill

    finally:

        # Remove only records created by this test.
        # User associations and profiles are removed
        # through the existing foreign-key cascades.

        with SessionLocal() as db:

            if emails:

                db.execute(
                    delete(User).where(
                        User.email.in_(emails)
                    )
                )

            if skill_names:

                db.execute(
                    delete(Skill).where(
                        Skill.name.in_(skill_names)
                    )
                )

            db.commit()


# ========================================
# Concurrent execution helper
# ========================================

def run_concurrently(first, second):

    barrier = Barrier(2, timeout=10)

    def execute(operation):

        # Each thread gets its own session.

        with SessionLocal() as db:

            barrier.wait()

            try:

                return operation(db)

            except Exception:

                db.rollback()

                raise

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:

        future_a = executor.submit(
            execute,
            first,
        )

        future_b = executor.submit(
            execute,
            second,
        )

        return [
            future_a.result(timeout=90),
            future_b.result(timeout=90),
        ]


# ========================================
# Test 1
# Concurrent duplicate skill assignment
# ========================================

def test_concurrent_duplicate_skill_assignment(
    records,
):

    create_user, create_skill = records

    user_id = create_user()

    skill_id = create_skill()

    def assign(db):

        service = SkillService(db)

        try:

            service.add_user_skill(
                user_id,
                UserSkillCreateRequest(
                    skill_id=skill_id,
                    experience_years=Decimal("3.00"),
                ),
            )

            return "created"

        except DuplicateUserSkillError:

            return "duplicate"

    results = run_concurrently(
        assign,
        assign,
    )

    assert sorted(results) == [
        "created",
        "duplicate",
    ]

    with SessionLocal() as db:

        skills = SkillService(db).get_user_skills(
            user_id
        )

        assert len(skills) == 1

        assert skills[0].skill_id == skill_id


# ========================================
# Test 2
# Independent users assign the same skill
# ========================================

def test_concurrent_independent_skill_assignments(
    records,
):

    create_user, create_skill = records

    first_id = create_user()

    second_id = create_user()

    skill_id = create_skill()

    def assign_first(db):

        return SkillService(db).add_user_skill(
            first_id,
            UserSkillCreateRequest(
                skill_id=skill_id,
                experience_years=Decimal("2.00"),
            ),
        )

    def assign_second(db):

        return SkillService(db).add_user_skill(
            second_id,
            UserSkillCreateRequest(
                skill_id=skill_id,
                experience_years=Decimal("5.00"),
            ),
        )

    first, second = run_concurrently(
        assign_first,
        assign_second,
    )

    assert first.user_id == first_id

    assert second.user_id == second_id

    assert first.skill_id == second.skill_id

    with SessionLocal() as db:

        service = SkillService(db)

        first_skills = service.get_user_skills(
            first_id
        )

        second_skills = service.get_user_skills(
            second_id
        )

        assert len(first_skills) == 1

        assert len(second_skills) == 1

        assert first_skills[0].experience_years == (
            Decimal("2.00")
        )

        assert second_skills[0].experience_years == (
            Decimal("5.00")
        )


# ========================================
# Test 3
# Concurrent assignment and deletion
# ========================================

def test_concurrent_skill_assignment_and_deletion(
    records,
):

    create_user, create_skill = records

    user_id = create_user()

    admin_id = create_user(is_admin=True)

    skill_id = create_skill()

    def assign(db):

        try:

            SkillService(db).add_user_skill(
                user_id,
                UserSkillCreateRequest(
                    skill_id=skill_id,
                ),
            )

            return "assigned"

        except SkillNotFoundError:

            return "skill_missing"

    def remove(db):

        try:

            SkillService(db).delete_skill(
                admin_id,
                skill_id,
            )

            return "deleted"

        except SkillInUseError:

            return "in_use"

    assignment, deletion = run_concurrently(
        assign,
        remove,
    )

    # Exactly two valid outcomes exist.

    assert (assignment, deletion) in {
        ("assigned", "in_use"),
        ("skill_missing", "deleted"),
    }

    with SessionLocal() as db:

        service = SkillService(db)

        skills = service.get_user_skills(
            user_id
        )

        if assignment == "assigned":

            assert len(skills) == 1

            assert skills[0].skill_id == skill_id

            assert service.get_skill(
                skill_id
            ).id == skill_id

        else:

            assert skills == []

            with pytest.raises(
                SkillNotFoundError
            ):

                service.get_skill(skill_id)


# ========================================
# Test 4
# Concurrent duplicate phone updates
# ========================================

def test_concurrent_duplicate_phone_updates(
    records,
):

    create_user, _ = records

    first_id = create_user()

    second_id = create_user()

    with SessionLocal() as db:

        repository = UserRepository(db)

        for _ in range(20):

            digits = uuid4().int % 10**9

            phone = f"+919{digits:09d}"

            if not repository.phone_exists(phone):

                break

        else:

            raise RuntimeError(
                "Unable to generate test phone"
            )

    def update(db, user_id):

        try:

            ProfileService(db).update_account(
                user_id,
                UserUpdateRequest(
                    phone=phone,
                ),
            )

            return "updated"

        except DuplicatePhoneError:

            return "duplicate"

    results = run_concurrently(
        lambda db: update(db, first_id),
        lambda db: update(db, second_id),
    )

    assert sorted(results) == [
        "duplicate",
        "updated",
    ]

    with SessionLocal() as db:

        service = ProfileService(db)

        first = service.get_account(first_id)

        second = service.get_account(second_id)

        assert [
            first.phone,
            second.phone,
        ].count(phone) == 1

        assert [
            first.phone,
            second.phone,
        ].count(None) == 1


# ========================================
# Test 5
# Concurrent experience updates
# ========================================

def test_concurrent_skill_experience_updates(
    records,
):

    create_user, create_skill = records

    user_id = create_user()

    skill_id = create_skill()

    with SessionLocal() as db:

        SkillService(db).add_user_skill(
            user_id,
            UserSkillCreateRequest(
                skill_id=skill_id,
                experience_years=Decimal("1.00"),
            ),
        )

    def update(db, years):

        return SkillService(db).update_user_skill(
            user_id,
            skill_id,
            UserSkillUpdateRequest(
                experience_years=years,
            ),
        )

    first, second = run_concurrently(
        lambda db: update(db, Decimal("4.00")),
        lambda db: update(db, Decimal("7.50")),
    )

    assert first.experience_years == (
        Decimal("4.00")
    )

    assert second.experience_years == (
        Decimal("7.50")
    )

    with SessionLocal() as db:

        skills = SkillService(db).get_user_skills(
            user_id
        )

        assert len(skills) == 1

        assert skills[0].experience_years in {
            Decimal("4.00"),
            Decimal("7.50"),
        }

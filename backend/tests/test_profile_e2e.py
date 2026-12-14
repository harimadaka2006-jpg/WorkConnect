
from decimal import Decimal
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

from sqlalchemy import delete, select, func

from app.main import app

from app.database.connection import SessionLocal

from app.models.user import User
from app.models.skill import Skill

from app.repositories import SkillRepository

from app.data.skill_catalogue import (
    get_catalogue_entries,
)

from app.services import (
    ProfileService,
    SkillService,
)


BASE_URL = "/api/v1"

TEST_PASSWORD = "MarketplaceE2ETest123!"


# ========================================
# Real API and database fixture
# ========================================

@pytest.fixture
def environment():

    emails = []

    skill_names = []

    with TestClient(app) as client:

        def register():

            email = (
                f"{uuid4().hex}@example.com"
            )

            emails.append(email)

            response = client.post(
                f"{BASE_URL}/auth/register",
                json={
                    "full_name": "Marketplace E2E User",
                    "email": email,
                    "password": TEST_PASSWORD,
                },
            )

            assert response.status_code == 201

            return response.json()

        def create_skill():

            name = f"E2E-{uuid4().hex}"

            skill_names.append(name)

            with SessionLocal() as db:

                skill = SkillRepository(db).create(
                    name=name,
                    category="E2E Testing",
                )

                skill_id = skill.id

                db.commit()

                return skill_id

        try:

            yield client, register, create_skill

        finally:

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


def headers(account):

    return {
        "Authorization": (
            f"Bearer {account['access_token']}"
        ),
    }


# ========================================
# Test 1
# Complete account and profile lifecycle
# ========================================

def test_complete_profile_lifecycle(
    environment,
):

    client, register, create_skill = environment

    account = register()

    auth = headers(account)

    skill_id = create_skill()

    completeness_path = (
        f"{BASE_URL}/profiles/me/completeness"
    )

    def get_score():

        response = client.get(
            completeness_path,
            headers=auth,
        )

        assert response.status_code == 200

        return response.json()[
            "completeness_percentage"
        ]

    assert get_score() == 30

    profile = client.patch(
        f"{BASE_URL}/profiles/me",
        headers=auth,
        json={
            "bio": "Experienced farm worker",
            "city": "Amaravati",
            "state": "Andhra Pradesh",
            "preferred_language": "te",
            "experience_years": "5.00",
        },
    )

    assert profile.status_code == 200

    assert get_score() == 60

    assigned = client.post(
        f"{BASE_URL}/profiles/me/skills",
        headers=auth,
        json={
            "skill_id": skill_id,
            "experience_years": "4.00",
        },
    )

    assert assigned.status_code == 201

    assert get_score() == 85

    image = client.patch(
        f"{BASE_URL}/profiles/me",
        headers=auth,
        json={
            "profile_image_url": (
                "https://example.com/worker.jpg"
            ),
        },
    )

    assert image.status_code == 200

    assert get_score() == 90

    removed = client.delete(
        f"{BASE_URL}/profiles/me/skills/{skill_id}",
        headers=auth,
    )

    assert removed.status_code == 204

    assert get_score() == 65


# ========================================
# Test 2
# Admin privileges checked after login
# ========================================

def test_revoked_admin_permissions(
    environment,
):

    client, register, create_skill = environment

    account = register()

    user_id = account["user"]["id"]

    auth = headers(account)

    skill_id = create_skill()

    path = (
        f"{BASE_URL}/admin/skills/{skill_id}"
    )

    # Grant administrator privileges.

    with SessionLocal() as db:

        user = db.get(User, user_id)

        user.is_admin = True

        db.commit()

    allowed = client.patch(
        path,
        headers=auth,
        json={
            "category": "Authorized Category",
        },
    )

    assert allowed.status_code == 200

    # Revoke administrator privileges.

    with SessionLocal() as db:

        user = db.get(User, user_id)

        user.is_admin = False

        db.commit()

    # Reuse the same access token.

    denied = client.patch(
        path,
        headers=auth,
        json={
            "category": "Unauthorized Category",
        },
    )

    assert denied.status_code == 403

    stored = client.get(
        f"{BASE_URL}/skills/{skill_id}"
    )

    assert stored.status_code == 200

    assert stored.json()["category"] == (
        "Authorized Category"
    )


# ========================================
# Test 3
# Cross-user profile and skill isolation
# ========================================

def test_complete_cross_user_isolation(
    environment,
):

    client, register, create_skill = environment

    first = register()

    second = register()

    skill_id = create_skill()

    first_auth = headers(first)

    second_auth = headers(second)

    first_update = client.patch(
        f"{BASE_URL}/profiles/me",
        headers=first_auth,
        json={
            "city": "Amaravati",
            "bio": "First worker",
        },
    )

    assert first_update.status_code == 200

    first_skill = client.post(
        f"{BASE_URL}/profiles/me/skills",
        headers=first_auth,
        json={
            "skill_id": skill_id,
            "experience_years": "6.00",
        },
    )

    assert first_skill.status_code == 201

    second_update = client.patch(
        f"{BASE_URL}/profiles/me",
        headers=second_auth,
        json={
            "city": "Hyderabad",
        },
    )

    assert second_update.status_code == 200

    denied = client.patch(
        f"{BASE_URL}/profiles/me/skills/{skill_id}",
        headers=second_auth,
        json={
            "experience_years": "1.00",
        },
    )

    assert denied.status_code == 404

    first_profile = client.get(
        f"{BASE_URL}/profiles/me",
        headers=first_auth,
    )

    second_profile = client.get(
        f"{BASE_URL}/profiles/me",
        headers=second_auth,
    )

    assert first_profile.status_code == 200

    assert second_profile.status_code == 200

    assert first_profile.json()["city"] == (
        "Amaravati"
    )

    assert second_profile.json()["city"] == (
        "Hyderabad"
    )

    first_skills = client.get(
        f"{BASE_URL}/profiles/me/skills",
        headers=first_auth,
    )

    second_skills = client.get(
        f"{BASE_URL}/profiles/me/skills",
        headers=second_auth,
    )

    assert first_skills.status_code == 200

    assert second_skills.status_code == 200

    assert len(first_skills.json()) == 1

    assert Decimal(
        first_skills.json()[0]["experience_years"]
    ) == Decimal("6.00")

    assert second_skills.json() == []


# ========================================
# Test 4
# Real database persistence
# ========================================

def test_profile_database_persistence(
    environment,
):

    client, register, create_skill = environment

    account = register()

    user_id = account["user"]["id"]

    auth = headers(account)

    skill_id = create_skill()

    updated = client.patch(
        f"{BASE_URL}/profiles/me",
        headers=auth,
        json={
            "city": "Vijayawada",
            "state": "Andhra Pradesh",
            "experience_years": "8.00",
        },
    )

    assert updated.status_code == 200

    assigned = client.post(
        f"{BASE_URL}/profiles/me/skills",
        headers=auth,
        json={
            "skill_id": skill_id,
            "experience_years": "5.00",
        },
    )

    assert assigned.status_code == 201

    # Read committed records using a fresh session.

    with SessionLocal() as db:

        profile = ProfileService(db).get_profile(
            user_id
        )

        assert profile.city == "Vijayawada"

        assert profile.experience_years == (
            Decimal("8.00")
        )

    # Read associations through another session.

    with SessionLocal() as db:

        skills = SkillService(db).get_user_skills(
            user_id
        )

        assert len(skills) == 1

        assert skills[0].skill_id == skill_id

        assert skills[0].experience_years == (
            Decimal("5.00")
        )


# ========================================
# Test 5
# Permanent seeded catalogue integrity
# ========================================

def test_permanent_catalogue_integrity():

    expected = {
        name.casefold(): category

        for name, category
        in get_catalogue_entries()
    }

    with SessionLocal() as db:

        rows = db.execute(
            select(
                Skill.name,
                Skill.category,
            )
        ).all()

        stored = {
            name.casefold(): category

            for name, category in rows
        }

        assert len(expected) == 150

        for name, category in expected.items():

            assert name in stored

            assert stored[name] == category

        total = db.scalar(
            select(func.count())
            .select_from(Skill)
        )

        # Additional administrator-created skills
        # are allowed.

        assert total >= 150

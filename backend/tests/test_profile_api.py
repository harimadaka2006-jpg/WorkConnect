
from decimal import Decimal
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app

from app.database.connection import (
    engine,
    get_db,
)

from app.models.user import User

from app.repositories import (
    UserRepository,
    SkillRepository,
)


BASE_URL = "/api/v1"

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
# Test client fixture
# ========================================

@pytest.fixture
def client(db):

    def override_get_db():

        try:

            yield db

        except Exception:

            db.rollback()

            raise

    previous_overrides = (
        app.dependency_overrides.copy()
    )

    app.dependency_overrides[
        get_db
    ] = override_get_db

    try:

        with TestClient(app) as test_client:

            yield test_client

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            previous_overrides
        )


# ========================================
# Helper functions
# ========================================

def register(client, phone=None):

    data = {
        "full_name": "Marketplace API User",
        "email": f"{uuid4().hex}@example.com",
        "password": TEST_PASSWORD,
    }

    if phone is not None:
        data["phone"] = phone

    response = client.post(
        f"{BASE_URL}/auth/register",
        json=data,
    )

    assert response.status_code == 201

    return response.json()


def auth_headers(account):

    return {
        "Authorization": (
            f"Bearer {account['access_token']}"
        )
    }


def available_test_phone(db):

    repository = UserRepository(db)

    for _ in range(20):

        digits = uuid4().int % 10**9

        phone = f"+919{digits:09d}"

        if not repository.phone_exists(phone):

            return phone

    raise RuntimeError(
        "Could not generate unused test phone"
    )


def assign_skill(
    client,
    account,
    skill_id,
    experience="2.50",
):

    return client.post(
        f"{BASE_URL}/profiles/me/skills",
        headers=auth_headers(account),
        json={
            "skill_id": skill_id,
            "experience_years": experience,
        },
    )


# ========================================
# Account fixtures
# ========================================

@pytest.fixture
def account(client):

    return register(client)


@pytest.fixture
def admin(client, db):

    registered = register(client)

    user_id = registered["user"]["id"]

    user = db.get(User, user_id)

    user.is_admin = True

    db.commit()

    return registered


# ========================================
# Skill fixture
# ========================================

@pytest.fixture
def catalogue_skill(db):

    repository = SkillRepository(db)

    prefix = f"Test-{uuid4().hex[:16]}"

    skill = repository.create(
        name=f"{prefix} Paddy Harvesting",
        category=f"{prefix} Agriculture",
    )

    result = {
        "id": skill.id,
        "name": skill.name,
        "category": skill.category,
    }

    db.commit()

    return result


# ========================================
# Account API tests
# ========================================


def test_get_my_account(client, account):

    response = client.get(
        f"{BASE_URL}/users/me",
        headers=auth_headers(account),
    )

    assert response.status_code == 200

    assert response.json()["id"] == (
        account["user"]["id"]
    )

    assert "password_hash" not in response.json()

    assert response.headers[
        "Cache-Control"
    ] == "no-store"


def test_update_my_account(client, db, account):

    phone = available_test_phone(db)

    response = client.patch(
        f"{BASE_URL}/users/me",
        headers=auth_headers(account),
        json={
            "full_name": "  Ravi   Kumar  ",
            "phone": phone[-10:],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["full_name"] == "Ravi Kumar"

    assert data["phone"] == phone


def test_short_phone_saved_earlier_still_works(
    client,
    db,
    account,
):

    # Saved before 10 digits were required.
    short_phone = available_test_phone(db)[:-1]

    user = UserRepository(db).get_by_id(
        account["user"]["id"]
    )

    user.phone = short_phone

    db.commit()

    login = client.post(
        f"{BASE_URL}/auth/login",
        json={
            "email": account["user"]["email"],
            "password": TEST_PASSWORD,
        },
    )

    assert login.status_code == 200

    assert login.json()["user"]["phone"] == short_phone

    renamed = client.patch(
        f"{BASE_URL}/users/me",
        headers=auth_headers(account),
        json={"full_name": "Ravi Kumar"},
    )

    assert renamed.status_code == 200

    assert renamed.json()["phone"] == short_phone

    rejected = client.patch(
        f"{BASE_URL}/users/me",
        headers=auth_headers(account),
        json={"phone": short_phone},
    )

    assert rejected.status_code == 422


def test_duplicate_phone_api_rejected(
    client,
    db,
    account,
):

    phone = available_test_phone(db)

    register(client, phone=phone)

    response = client.patch(
        f"{BASE_URL}/users/me",
        headers=auth_headers(account),
        json={
            "full_name": "Should Not Change",
            "phone": phone,
        },
    )

    assert response.status_code == 409

    restored = client.get(
        f"{BASE_URL}/users/me",
        headers=auth_headers(account),
    )

    assert restored.status_code == 200

    assert restored.json()["full_name"] == (
        account["user"]["full_name"]
    )

    assert restored.json()["phone"] is None


# ========================================
# Profile API tests
# ========================================


def test_get_my_profile(client, account):

    response = client.get(
        f"{BASE_URL}/profiles/me",
        headers=auth_headers(account),
    )

    assert response.status_code == 200

    data = response.json()

    assert data["user_id"] == (
        account["user"]["id"]
    )

    assert data["country"] == "India"

    assert data["preferred_language"] == "en"

    assert Decimal(
        data["experience_years"]
    ) == Decimal("0.00")


def test_update_my_profile(client, account):

    response = client.patch(
        f"{BASE_URL}/profiles/me",
        headers=auth_headers(account),
        json={
            "bio": "Experienced farm worker",
            "city": "Amaravati",
            "state": "Andhra Pradesh",
            "preferred_language": "te",
            "experience_years": "3.50",
            "is_available_for_work": False,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["city"] == "Amaravati"

    assert data["preferred_language"] == "te"

    assert data["is_available_for_work"] is False

    assert Decimal(
        data["experience_years"]
    ) == Decimal("3.50")


def test_invalid_profile_coordinates(
    client,
    account,
):

    response = client.patch(
        f"{BASE_URL}/profiles/me",
        headers=auth_headers(account),
        json={
            "latitude": 16.50,
        },
    )

    assert response.status_code == 422


def test_profile_owner_injection_rejected(
    client,
    account,
):

    response = client.patch(
        f"{BASE_URL}/profiles/me",
        headers=auth_headers(account),
        json={
            "user_id": 500,
            "city": "Amaravati",
        },
    )

    assert response.status_code == 422


def test_account_admin_injection_rejected(
    client,
    account,
):

    response = client.patch(
        f"{BASE_URL}/users/me",
        headers=auth_headers(account),
        json={
            "is_admin": True,
        },
    )

    assert response.status_code == 422


def test_profile_completeness_lifecycle(
    client,
    account,
    catalogue_skill,
):

    headers = auth_headers(account)

    path = f"{BASE_URL}/profiles/me/completeness"

    initial = client.get(
        path,
        headers=headers,
    )

    assert initial.status_code == 200

    assert initial.json()[
        "completeness_percentage"
    ] == 30

    updated = client.patch(
        f"{BASE_URL}/profiles/me",
        headers=headers,
        json={
            "city": "Amaravati",
            "state": "Andhra Pradesh",
        },
    )

    assert updated.status_code == 200

    response = client.get(
        path,
        headers=headers,
    )

    assert response.json()[
        "completeness_percentage"
    ] == 50

    assigned = assign_skill(
        client,
        account,
        catalogue_skill["id"],
    )

    assert assigned.status_code == 201

    response = client.get(
        path,
        headers=headers,
    )

    assert response.json()[
        "completeness_percentage"
    ] == 75

    removed = client.delete(
        f"{BASE_URL}/profiles/me/skills/"
        f"{catalogue_skill['id']}",
        headers=headers,
    )

    assert removed.status_code == 204

    response = client.get(
        path,
        headers=headers,
    )

    assert response.json()[
        "completeness_percentage"
    ] == 50


# ========================================
# Public skills catalogue tests
# ========================================


def test_public_skill_search(
    client,
    catalogue_skill,
):

    response = client.get(
        f"{BASE_URL}/skills",
        params={
            "search": catalogue_skill["name"],
            "category": catalogue_skill["category"],
            "page": 1,
            "page_size": 10,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 1

    assert data["page"] == 1

    assert data["page_size"] == 10

    assert data["items"][0]["id"] == (
        catalogue_skill["id"]
    )


def test_public_skill_categories(
    client,
    catalogue_skill,
):

    response = client.get(
        f"{BASE_URL}/skills/categories"
    )

    assert response.status_code == 200

    assert catalogue_skill["category"] in (
        response.json()
    )


def test_public_skill_details(
    client,
    catalogue_skill,
):

    response = client.get(
        f"{BASE_URL}/skills/"
        f"{catalogue_skill['id']}"
    )

    assert response.status_code == 200

    assert response.json()["name"] == (
        catalogue_skill["name"]
    )


def test_public_missing_skill(client):

    response = client.get(
        f"{BASE_URL}/skills/"
        "9223372036854775807"
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page_size": 101},
        {"category": "x" * 101},
        {"page": 1_000_001},
    ],
)
def test_invalid_catalogue_parameters(
    client,
    params,
):

    response = client.get(
        f"{BASE_URL}/skills",
        params=params,
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "skill_id",
    [
        0,
        9223372036854775808,
    ],
)
def test_invalid_skill_id(
    client,
    skill_id,
):

    response = client.get(
        f"{BASE_URL}/skills/{skill_id}"
    )

    assert response.status_code == 422


# ========================================
# Personal skill API tests
# ========================================


def test_add_my_skill(
    client,
    account,
    catalogue_skill,
):

    response = assign_skill(
        client,
        account,
        catalogue_skill["id"],
        experience="3.50",
    )

    assert response.status_code == 201

    data = response.json()

    assert data["user_id"] == (
        account["user"]["id"]
    )

    assert data["skill_id"] == (
        catalogue_skill["id"]
    )

    assert data["skill"]["name"] == (
        catalogue_skill["name"]
    )

    assert Decimal(
        data["experience_years"]
    ) == Decimal("3.50")


def test_list_my_skills(
    client,
    account,
    catalogue_skill,
):

    assigned = assign_skill(
        client,
        account,
        catalogue_skill["id"],
    )

    assert assigned.status_code == 201

    response = client.get(
        f"{BASE_URL}/profiles/me/skills",
        headers=auth_headers(account),
    )

    assert response.status_code == 200

    assert len(response.json()) == 1

    assert response.json()[0]["skill_id"] == (
        catalogue_skill["id"]
    )


def test_duplicate_personal_skill(
    client,
    account,
    catalogue_skill,
):

    first = assign_skill(
        client,
        account,
        catalogue_skill["id"],
    )

    assert first.status_code == 201

    duplicate = assign_skill(
        client,
        account,
        catalogue_skill["id"],
    )

    assert duplicate.status_code == 409


def test_update_my_skill(
    client,
    account,
    catalogue_skill,
):

    assigned = assign_skill(
        client,
        account,
        catalogue_skill["id"],
    )

    assert assigned.status_code == 201

    response = client.patch(
        f"{BASE_URL}/profiles/me/skills/"
        f"{catalogue_skill['id']}",
        headers=auth_headers(account),
        json={
            "experience_years": "5.75"
        },
    )

    assert response.status_code == 200

    assert Decimal(
        response.json()["experience_years"]
    ) == Decimal("5.75")


def test_remove_my_skill(
    client,
    account,
    catalogue_skill,
):

    assigned = assign_skill(
        client,
        account,
        catalogue_skill["id"],
    )

    assert assigned.status_code == 201

    response = client.delete(
        f"{BASE_URL}/profiles/me/skills/"
        f"{catalogue_skill['id']}",
        headers=auth_headers(account),
    )

    assert response.status_code == 204

    assert response.content == b""

    remaining = client.get(
        f"{BASE_URL}/profiles/me/skills",
        headers=auth_headers(account),
    )

    assert remaining.status_code == 200

    assert remaining.json() == []

    catalogue_response = client.get(
        f"{BASE_URL}/skills/"
        f"{catalogue_skill['id']}"
    )

    assert catalogue_response.status_code == 200


@pytest.mark.parametrize(
    "method, body",
    [
        ("PATCH", {"experience_years": "2.00"}),
        ("DELETE", None),
    ],
)
def test_unassigned_skill_operation(
    client,
    account,
    catalogue_skill,
    method,
    body,
):

    response = client.request(
        method,
        f"{BASE_URL}/profiles/me/skills/"
        f"{catalogue_skill['id']}",
        headers=auth_headers(account),
        json=body,
    )

    assert response.status_code == 404


def test_add_missing_catalogue_skill(
    client,
    account,
):

    response = assign_skill(
        client,
        account,
        9223372036854775807,
    )

    assert response.status_code == 404


def test_user_skill_owner_injection(
    client,
    account,
    catalogue_skill,
):

    response = client.post(
        f"{BASE_URL}/profiles/me/skills",
        headers=auth_headers(account),
        json={
            "skill_id": catalogue_skill["id"],
            "user_id": 500,
            "experience_years": "2.50",
        },
    )

    assert response.status_code == 422


# ========================================
# Administrator skill API tests
# ========================================


def test_admin_create_skill(client, admin):

    name = f"Test-{uuid4().hex} Plumbing"

    response = client.post(
        f"{BASE_URL}/admin/skills",
        headers=auth_headers(admin),
        json={
            "name": name,
            "category": "Construction",
        },
    )

    assert response.status_code == 201

    assert response.json()["name"] == name


def test_admin_update_skill(
    client,
    admin,
    catalogue_skill,
):

    response = client.patch(
        f"{BASE_URL}/admin/skills/"
        f"{catalogue_skill['id']}",
        headers=auth_headers(admin),
        json={
            "category": "Farming"
        },
    )

    assert response.status_code == 200

    assert response.json()["category"] == (
        "Farming"
    )

    assert response.json()["name"] == (
        catalogue_skill["name"]
    )


def test_admin_delete_unused_skill(
    client,
    admin,
    catalogue_skill,
):

    response = client.delete(
        f"{BASE_URL}/admin/skills/"
        f"{catalogue_skill['id']}",
        headers=auth_headers(admin),
    )

    assert response.status_code == 204

    assert response.content == b""

    missing = client.get(
        f"{BASE_URL}/skills/"
        f"{catalogue_skill['id']}"
    )

    assert missing.status_code == 404


def test_admin_cannot_delete_assigned_skill(
    client,
    admin,
    account,
    catalogue_skill,
):

    assigned = assign_skill(
        client,
        account,
        catalogue_skill["id"],
    )

    assert assigned.status_code == 201

    response = client.delete(
        f"{BASE_URL}/admin/skills/"
        f"{catalogue_skill['id']}",
        headers=auth_headers(admin),
    )

    assert response.status_code == 409

    remaining = client.get(
        f"{BASE_URL}/profiles/me/skills",
        headers=auth_headers(account),
    )

    assert remaining.status_code == 200

    assert len(remaining.json()) == 1


def test_admin_duplicate_skill_rejected(
    client,
    admin,
    catalogue_skill,
):

    response = client.post(
        f"{BASE_URL}/admin/skills",
        headers=auth_headers(admin),
        json={
            "name": catalogue_skill["name"],
            "category": catalogue_skill["category"],
        },
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    "category_data",
    [
        {},
        {"category": None},
        {"category": "   "},
    ],
)
def test_admin_invalid_skill_category(
    client,
    admin,
    category_data,
):

    response = client.post(
        f"{BASE_URL}/admin/skills",
        headers=auth_headers(admin),
        json={
            "name": f"Test-{uuid4().hex}",
            **category_data,
        },
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "method, path, body",
    [
        (
            "POST",
            "/admin/skills",
            {
                "name": "Unauthorized Skill",
                "category": "Agriculture",
            },
        ),
        (
            "PATCH",
            "/admin/skills/{skill_id}",
            {"category": "Unauthorized"},
        ),
        (
            "DELETE",
            "/admin/skills/{skill_id}",
            None,
        ),
    ],
)
def test_regular_user_admin_access_rejected(
    client,
    account,
    catalogue_skill,
    method,
    path,
    body,
):

    path = path.format(
        skill_id=catalogue_skill["id"]
    )

    response = client.request(
        method,
        f"{BASE_URL}{path}",
        headers=auth_headers(account),
        json=body,
    )

    assert response.status_code == 403


# ========================================
# Authentication enforcement tests
# ========================================


@pytest.mark.parametrize(
    "method, path, body",
    [
        (
            "GET",
            "/users/me",
            None,
        ),
        (
            "PATCH",
            "/users/me",
            {"full_name": "Guest User"},
        ),
        (
            "GET",
            "/profiles/me",
            None,
        ),
        (
            "PATCH",
            "/profiles/me",
            {"city": "Amaravati"},
        ),
        (
            "GET",
            "/profiles/me/completeness",
            None,
        ),
        (
            "GET",
            "/profiles/me/skills",
            None,
        ),
        (
            "POST",
            "/profiles/me/skills",
            {"skill_id": 1},
        ),
        (
            "PATCH",
            "/profiles/me/skills/1",
            {"experience_years": "2.00"},
        ),
        (
            "DELETE",
            "/profiles/me/skills/1",
            None,
        ),
        (
            "POST",
            "/admin/skills",
            {
                "name": "Guest Skill",
                "category": "Agriculture",
            },
        ),
        (
            "PATCH",
            "/admin/skills/1",
            {"category": "Agriculture"},
        ),
        (
            "DELETE",
            "/admin/skills/1",
            None,
        ),
    ],
)
def test_protected_endpoint_requires_auth(
    client,
    method,
    path,
    body,
):

    response = client.request(
        method,
        f"{BASE_URL}{path}",
        json=body,
    )

    assert response.status_code == 401

    assert response.headers[
        "WWW-Authenticate"
    ] == "Bearer"


# ========================================
# User ownership isolation
# ========================================


def test_personal_skill_ownership_isolation(
    client,
    account,
    catalogue_skill,
):

    second_account = register(client)

    skill_id = catalogue_skill["id"]

    first_assignment = assign_skill(
        client,
        account,
        skill_id,
        experience="3.00",
    )

    assert first_assignment.status_code == 201

    second_headers = auth_headers(
        second_account
    )

    unauthorized_update = client.patch(
        f"{BASE_URL}/profiles/me/skills/"
        f"{skill_id}",
        headers=second_headers,
        json={
            "experience_years": "10.00"
        },
    )

    assert unauthorized_update.status_code == 404

    unauthorized_delete = client.delete(
        f"{BASE_URL}/profiles/me/skills/"
        f"{skill_id}",
        headers=second_headers,
    )

    assert unauthorized_delete.status_code == 404

    second_assignment = assign_skill(
        client,
        second_account,
        skill_id,
        experience="7.00",
    )

    assert second_assignment.status_code == 201

    first_skills = client.get(
        f"{BASE_URL}/profiles/me/skills",
        headers=auth_headers(account),
    )

    second_skills = client.get(
        f"{BASE_URL}/profiles/me/skills",
        headers=second_headers,
    )

    assert first_skills.status_code == 200

    assert second_skills.status_code == 200

    assert Decimal(
        first_skills.json()[0]["experience_years"]
    ) == Decimal("3.00")

    assert Decimal(
        second_skills.json()[0]["experience_years"]
    ) == Decimal("7.00")


# ========================================
# Inactive account protection
# ========================================


def test_inactive_account_profile_access(
    client,
    db,
    account,
):

    user = db.get(
        User,
        account["user"]["id"],
    )

    user.is_active = False

    db.commit()

    response = client.get(
        f"{BASE_URL}/profiles/me",
        headers=auth_headers(account),
    )

    assert response.status_code == 403

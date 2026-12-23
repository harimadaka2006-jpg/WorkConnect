
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app

from app.core.security import create_access_token

from app.database.connection import engine, get_db

from app.models.notification import Notification

from app.repositories import (
    UserRepository,
    JobRepository,
    ApplicationRepository,
    IndexingTaskRepository,
)

from app.schemas import (
    JobCreateRequest,
    JobModerationRequest,
    JobPublishRequest,
    JobUpdateRequest,
    ApplicationCreateRequest,
    ApplicationReviewRequest,
)

from app.services import (
    JobService,
    ApplicationService,
)


BASE = "/api/v1"


# ========================================
# Database fixtures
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
def client(db):

    previous = app.dependency_overrides.copy()

    def override_db():

        try:

            yield db

        except Exception:

            db.rollback()

            raise

    app.dependency_overrides[get_db] = override_db

    try:

        with TestClient(app) as test_client:

            yield test_client

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(previous)


@pytest.fixture
def make_user(db):

    def create(*, admin=False, phone=None):

        user = UserRepository(db).create(
            full_name="Recruitment Test User",
            email=f"{uuid4().hex}@example.com",
            phone=phone,
            password_hash="test-only-hash",
        )

        user.is_admin = admin

        user_id = user.id

        db.commit()

        return {
            "id": user_id,
            "headers": {
                "Authorization": (
                    "Bearer "
                    + create_access_token(user_id)
                )
            },
        }

    return create


@pytest.fixture
def employer(make_user):

    return make_user()


@pytest.fixture
def worker(make_user):

    return make_user()


@pytest.fixture
def admin(make_user):

    return make_user(admin=True)


@pytest.fixture
def make_job(db, employer, admin):

    def create(*, capacity=2, publish=True):

        service = JobService(db)

        job = service.create_job(
            employer["id"],

            JobCreateRequest(
                title=f"Test-{uuid4().hex} Harvesting",
                description=(
                    "Workers required for seasonal "
                    "agricultural harvesting."
                ),
                wage_amount="600.00",
                wage_type="daily",
                location="Amaravati",
                workers_required=capacity,
            ),
        )

        if publish:

            service.moderate_job(
                admin["id"],
                job.id,

                JobModerationRequest(
                    moderation_status="approved",
                    expected_content_hash=(
                        job.content_hash
                    ),
                ),
            )

            job = service.publish_job(
                employer["id"],
                job.id,
                JobPublishRequest(),
            )

        return job

    return create


@pytest.fixture
def job(make_job):

    return make_job()


# ========================================
# API helpers
# ========================================

def apply(client, user, job_id):

    return client.post(
        f"{BASE}/jobs/{job_id}/applications",
        headers=user["headers"],
        json={
            "cover_message": (
                "I have experience in harvesting."
            )
        },
    )


def review(
    client,
    employer,
    job_id,
    application_id,
    status,
):

    return client.patch(
        f"{BASE}/jobs/me/{job_id}/applications/"
        f"{application_id}/review",

        headers=employer["headers"],

        json={
            "status": status,
            "employer_note": "Application reviewed",
        },
    )


def withdraw(client, user, application_id):

    return client.post(
        f"{BASE}/applications/me/"
        f"{application_id}/withdraw",

        headers=user["headers"],
    )


def summary(client, employer, job_id):

    response = client.get(
        f"{BASE}/jobs/me/{job_id}/recruitment",
        headers=employer["headers"],
    )

    assert response.status_code == 200

    return response.json()


def get_notifications(db, user_id):

    statement = (
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.id)
    )

    return list(
        db.scalars(statement).all()
    )


# ========================================
# Test 1: Complete application lifecycle
# ========================================

def test_complete_application_lifecycle(
    db,
    client,
    worker,
    employer,
    job,
):

    response = apply(
        client,
        worker,
        job.id,
    )

    assert response.status_code == 201

    application = response.json()

    assert application["status"] == "pending"

    assert application["applicant_id"] == worker["id"]

    shortlisted = review(
        client,
        employer,
        job.id,
        application["id"],
        "shortlisted",
    )

    assert shortlisted.status_code == 200

    assert shortlisted.json()["status"] == (
        "shortlisted"
    )

    accepted = review(
        client,
        employer,
        job.id,
        application["id"],
        "accepted",
    )

    assert accepted.status_code == 200

    assert accepted.json()["status"] == "accepted"

    assert accepted.json()["reviewed_at"] is not None

    worker_events = get_notifications(
        db,
        worker["id"],
    )

    assert [
        event.notification_type
        for event in worker_events
    ] == [
        "application_shortlisted",
        "application_accepted",
    ]

    employer_events = get_notifications(
        db,
        employer["id"],
    )

    assert employer_events[0].notification_type == (
        "application_received"
    )


# ========================================
# Test 2: Duplicate applications
# ========================================

def test_duplicate_application_rejected(
    client,
    worker,
    job,
):

    assert apply(
        client,
        worker,
        job.id,
    ).status_code == 201

    assert apply(
        client,
        worker,
        job.id,
    ).status_code == 409


# ========================================
# Test 3: Self application
# ========================================

def test_self_application_rejected(
    client,
    employer,
    job,
):

    assert apply(
        client,
        employer,
        job.id,
    ).status_code == 403


# ========================================
# Test 4: Authentication
# ========================================

def test_anonymous_application_rejected(
    client,
    job,
):

    response = client.post(
        f"{BASE}/jobs/{job.id}/applications",
        json={},
    )

    assert response.status_code == 401


# ========================================
# Test 5: Unauthorized field injection
# ========================================

def test_application_field_injection(
    client,
    worker,
    job,
):

    response = client.post(
        f"{BASE}/jobs/{job.id}/applications",

        headers=worker["headers"],

        json={
            "applicant_id": 999,
            "status": "accepted",
        },
    )

    assert response.status_code == 422


# ========================================
# Test 6: Draft job unavailable
# ========================================

def test_cannot_apply_for_draft(
    client,
    worker,
    make_job,
):

    job = make_job(publish=False)

    assert apply(
        client,
        worker,
        job.id,
    ).status_code == 409


# ========================================
# Test 7: Expired job unavailable
# ========================================

def test_cannot_apply_for_expired_job(
    db,
    client,
    worker,
    job,
):

    repository = JobRepository(db)

    stored = repository.get_by_id(job.id)

    repository.update_lifecycle(
        stored,
        {
            "expires_at": (
                datetime.now(timezone.utc)
                - timedelta(days=1)
            ),
        },
    )

    db.commit()

    assert apply(
        client,
        worker,
        job.id,
    ).status_code == 409


# ========================================
# Test 8: Employer ownership protection
# ========================================

def test_other_employer_access_denied(
    client,
    worker,
    make_user,
    job,
):

    application = apply(
        client,
        worker,
        job.id,
    ).json()

    other = make_user()

    assert client.get(
        f"{BASE}/jobs/me/{job.id}/applications",
        headers=other["headers"],
    ).status_code == 404

    assert client.get(
        f"{BASE}/jobs/me/{job.id}/applications/"
        f"{application['id']}",
        headers=other["headers"],
    ).status_code == 404

    assert review(
        client,
        other,
        job.id,
        application["id"],
        "accepted",
    ).status_code == 404

    assert client.get(
        f"{BASE}/jobs/me/{job.id}/recruitment",
        headers=other["headers"],
    ).status_code == 404


# ========================================
# Test 9: Worker privacy
# ========================================

def test_other_worker_access_denied(
    client,
    worker,
    make_user,
    job,
):

    application = apply(
        client,
        worker,
        job.id,
    ).json()

    other = make_user()

    assert client.get(
        f"{BASE}/applications/me/"
        f"{application['id']}",
        headers=other["headers"],
    ).status_code == 404

    assert withdraw(
        client,
        other,
        application["id"],
    ).status_code == 404


# ========================================
# Test 9b: Applicant names are employer-only
# ========================================

def test_applicant_name_visible_to_job_owner_only(
    client,
    worker,
    employer,
    job,
):

    created = apply(client, worker, job.id)

    assert created.status_code == 201

    application_id = created.json()["id"]

    job_url = f"{BASE}/jobs/me/{job.id}/applications"

    listed = client.get(
        job_url,
        headers=employer["headers"],
    ).json()["items"][0]

    single = client.get(
        f"{job_url}/{application_id}",
        headers=employer["headers"],
    ).json()

    reviewed = review(
        client,
        employer,
        job.id,
        application_id,
        "shortlisted",
    ).json()

    for item in (listed, single, reviewed):

        assert item["applicant_name"] == (
            "Recruitment Test User"
        )

        # Contact and account details stay private.

        assert set(item) == (
            set(created.json())
            - {"employer_phone", "job", "job_state"}
            | {"applicant_name", "applicant_phone"}
        )

        assert item["applicant_phone"] is None

    own = client.get(
        f"{BASE}/applications/me/{application_id}",
        headers=worker["headers"],
    ).json()

    history = client.get(
        f"{BASE}/applications/me",
        headers=worker["headers"],
    ).json()["items"][0]

    for item in (created.json(), own, history):

        assert "applicant_name" not in item

        assert "applicant_phone" not in item


# ========================================
# Test 9c: Phone numbers after hiring
# ========================================

def set_phone(db, user, phone):

    UserRepository(db).get_by_id(user["id"]).phone = phone

    db.commit()


def phones_seen(
    client,
    employer,
    worker,
    job_id,
    application_id,
):

    """Every number each side can read, list and detail."""

    def get(user, path):

        response = client.get(
            f"{BASE}{path}",
            headers=user["headers"],
        )

        assert response.status_code == 200

        return response.json()

    jobs = f"/jobs/me/{job_id}/applications"

    listed = {
        item["id"]: item["applicant_phone"]
        for item in get(employer, jobs)["items"]
    }

    history = {
        item["id"]: item["employer_phone"]
        for item in get(worker, "/applications/me")["items"]
    }

    single = get(employer, f"{jobs}/{application_id}")

    own = get(worker, f"/applications/me/{application_id}")

    assert listed[application_id] == single["applicant_phone"]

    assert history[application_id] == own["employer_phone"]

    return own["employer_phone"], single["applicant_phone"]


def unique_phone():

    return f"+9198{uuid4().int % 10**8:08d}"


def test_phones_shared_only_after_acceptance(
    db,
    client,
    worker,
    employer,
    job,
):

    employer_phone, worker_phone = unique_phone(), unique_phone()

    set_phone(db, employer, employer_phone)

    set_phone(db, worker, worker_phone)

    created = apply(client, worker, job.id).json()

    assert created["employer_phone"] is None

    seen = (client, employer, worker, job.id, created["id"])

    assert phones_seen(*seen) == (None, None)

    shortlisted = review(
        client, employer, job.id, created["id"], "shortlisted",
    ).json()

    assert shortlisted["applicant_phone"] is None

    assert phones_seen(*seen) == (None, None)

    accepted = review(
        client, employer, job.id, created["id"], "accepted",
    ).json()

    assert accepted["applicant_phone"] == worker_phone

    assert phones_seen(*seen) == (employer_phone, worker_phone)

    # A number added, changed or removed later is followed.

    set_phone(db, worker, None)

    assert phones_seen(*seen) == (employer_phone, None)


@pytest.mark.parametrize("outcome", ["rejected", "withdrawn"])
def test_phones_stay_private_when_not_hired(
    db,
    client,
    worker,
    employer,
    job,
    outcome,
):

    set_phone(db, employer, unique_phone())

    set_phone(db, worker, unique_phone())

    application_id = apply(client, worker, job.id).json()["id"]

    if outcome == "withdrawn":

        response = withdraw(client, worker, application_id)

        assert response.json()["employer_phone"] is None

    else:

        response = review(
            client, employer, job.id, application_id, outcome,
        )

        assert response.json()["applicant_phone"] is None

    assert response.status_code == 200

    assert phones_seen(
        client, employer, worker, job.id, application_id,
    ) == (None, None)


def test_filling_the_job_shares_only_the_hired_worker(
    db,
    client,
    make_user,
    make_job,
    employer,
):

    employer_phone = unique_phone()

    set_phone(db, employer, employer_phone)

    hired_phone = unique_phone()

    hired = make_user(phone=hired_phone)

    other = make_user(phone=unique_phone())

    job = make_job(capacity=1)

    hired_id = apply(client, hired, job.id).json()["id"]

    other_id = apply(client, other, job.id).json()["id"]

    assert review(
        client, employer, job.id, hired_id, "accepted",
    ).status_code == 200

    assert phones_seen(
        client, employer, hired, job.id, hired_id,
    ) == (employer_phone, hired_phone)

    assert phones_seen(
        client, employer, other, job.id, other_id,
    ) == (None, None)

    # Other people cannot open the hired application.

    assert client.get(
        f"{BASE}/applications/me/{hired_id}",
        headers=other["headers"],
    ).status_code == 404

    assert client.get(
        f"{BASE}/jobs/me/{job.id}/applications/{hired_id}",
        headers=other["headers"],
    ).status_code == 404


# ========================================
# Test 10: Application withdrawal
# ========================================

def test_withdraw_application(
    db,
    client,
    worker,
    employer,
    job,
):

    application = apply(
        client,
        worker,
        job.id,
    ).json()

    response = withdraw(
        client,
        worker,
        application["id"],
    )

    assert response.status_code == 200

    assert response.json()["status"] == "withdrawn"

    assert review(
        client,
        employer,
        job.id,
        application["id"],
        "accepted",
    ).status_code == 409

    assert apply(
        client,
        worker,
        job.id,
    ).status_code == 409

    events = get_notifications(
        db,
        employer["id"],
    )

    assert events[-1].notification_type == (
        "application_withdrawn"
    )


# ========================================
# Test 11: Accepted application is terminal
# ========================================

def test_accepted_application_is_terminal(
    client,
    worker,
    employer,
    job,
):

    application = apply(
        client,
        worker,
        job.id,
    ).json()

    assert review(
        client,
        employer,
        job.id,
        application["id"],
        "accepted",
    ).status_code == 200

    assert withdraw(
        client,
        worker,
        application["id"],
    ).status_code == 409

    assert review(
        client,
        employer,
        job.id,
        application["id"],
        "rejected",
    ).status_code == 409


# ========================================
# Test 12: Fill job automatically
# ========================================

def test_automatic_recruitment_completion(
    db,
    client,
    worker,
    employer,
    make_user,
    make_job,
):

    job = make_job(capacity=1)

    other = make_user()

    first = apply(
        client,
        worker,
        job.id,
    ).json()

    second = apply(
        client,
        other,
        job.id,
    ).json()

    result = review(
        client,
        employer,
        job.id,
        first["id"],
        "accepted",
    )

    assert result.status_code == 200

    data = summary(
        client,
        employer,
        job.id,
    )

    assert data["job_status"] == "filled"

    assert data["accepted"] == 1

    assert data["rejected"] == 1

    assert data["remaining_positions"] == 0

    assert data["hiring_complete"] is True

    rejected = client.get(
        f"{BASE}/applications/me/{second['id']}",
        headers=other["headers"],
    )

    assert rejected.json()["status"] == "rejected"

    assert client.get(
        f"{BASE}/jobs/{job.id}"
    ).status_code == 404

    tasks = IndexingTaskRepository(
        db
    ).list_by_job(job.id)

    assert tasks[-1].operation == "delete"

    assert tasks[0].status == "cancelled"

    events = get_notifications(
        db,
        other["id"],
    )

    assert events[-1].notification_type == (
        "application_rejected"
    )


# ========================================
# Test 13: Partial hiring capacity
# ========================================

def test_partial_hiring_remains_open(
    client,
    worker,
    employer,
    job,
):

    application = apply(
        client,
        worker,
        job.id,
    ).json()

    assert review(
        client,
        employer,
        job.id,
        application["id"],
        "accepted",
    ).status_code == 200

    data = summary(
        client,
        employer,
        job.id,
    )

    assert data["job_status"] == "open"

    assert data["accepted"] == 1

    assert data["remaining_positions"] == 1

    assert not data["hiring_complete"]


# ========================================
# Test 14: Application transaction rollback
# ========================================

def test_application_notification_rollback(
    db,
    worker,
    job,
    monkeypatch,
):

    service = ApplicationService(db)

    def fail_notification(**kwargs):

        raise RuntimeError(
            "Simulated notification failure"
        )

    monkeypatch.setattr(
        service.notifications,
        "create",
        fail_notification,
    )

    with pytest.raises(RuntimeError):

        service.apply_for_job(
            worker["id"],
            job.id,
            ApplicationCreateRequest(),
        )

    stored = ApplicationRepository(
        db
    ).get_by_job_and_applicant(
        job.id,
        worker["id"],
    )

    assert stored is None


# ========================================
# Test 15: Final acceptance rollback
# ========================================

def test_final_acceptance_atomic_rollback(
    db,
    client,
    worker,
    employer,
    make_job,
    monkeypatch,
):

    job = make_job(capacity=1)

    application = apply(
        client,
        worker,
        job.id,
    ).json()

    service = ApplicationService(db)

    def fail_indexing(**kwargs):

        raise RuntimeError(
            "Simulated index task failure"
        )

    monkeypatch.setattr(
        service.indexing,
        "enqueue",
        fail_indexing,
    )

    with pytest.raises(RuntimeError):

        service.review_application(
            employer["id"],
            job.id,
            application["id"],

            ApplicationReviewRequest(
                status="accepted"
            ),
        )

    stored = service.get_my_application(
        worker["id"],
        application["id"],
    )

    assert stored.status == "pending"

    job_result = JobService(db).get_job(
        employer["id"],
        job.id,
    )

    assert job_result.status == "open"

    events = get_notifications(
        db,
        worker["id"],
    )

    assert events == []


# ========================================
# Test 16: Closed job review rules
# ========================================

def test_closed_job_review_rules(
    client,
    employer,
    worker,
    job,
):

    application = apply(
        client,
        worker,
        job.id,
    ).json()

    closed = client.patch(
        f"{BASE}/jobs/me/{job.id}/status",
        headers=employer["headers"],
        json={"status": "closed"},
    )

    assert closed.status_code == 200

    assert review(
        client,
        employer,
        job.id,
        application["id"],
        "accepted",
    ).status_code == 409

    assert review(
        client,
        employer,
        job.id,
        application["id"],
        "rejected",
    ).status_code == 200


# ========================================
# Applicants keep seeing the job they applied for
# ========================================

PRIVATE_JOB_FIELDS = {
    "moderation_status",
    "moderation_reason",
    "risk_score",
    "risk_reason",
    "content_hash",
}


def my_applications(client, user):

    response = client.get(
        f"{BASE}/applications/me",
        headers=user["headers"],
    )

    assert response.status_code == 200

    items = response.json()["items"]

    for item in items:

        single = client.get(
            f"{BASE}/applications/me/{item['id']}",
            headers=user["headers"],
        )

        assert single.json() == item

    return items


def test_hired_and_rejected_workers_keep_filled_job(
    client,
    employer,
    worker,
    make_user,
    make_job,
):

    job = make_job(capacity=1)

    other, stranger = make_user(), make_user()

    hired = apply(client, worker, job.id).json()

    assert hired["job_state"] == "open"

    assert hired["job"]["title"] == job.title

    assert apply(client, other, job.id).status_code == 201

    assert review(
        client,
        employer,
        job.id,
        hired["id"],
        "accepted",
    ).status_code == 200

    for user, status in (
        (worker, "accepted"),
        (other, "rejected"),
    ):

        [item] = my_applications(client, user)

        assert item["status"] == status

        assert item["job_state"] == "filled"

        assert item["job"]["title"] == job.title

        assert item["job"]["location"] == "Amaravati"

        assert Decimal(
            item["job"]["wage_amount"]
        ) == Decimal("600.00")

        assert not PRIVATE_JOB_FIELDS & set(item["job"])

    # The job itself is still not public.

    assert my_applications(client, stranger) == []

    for user in (worker, stranger):

        assert client.get(
            f"{BASE}/jobs/{job.id}",
            headers=user["headers"],
        ).status_code == 404


@pytest.mark.parametrize(
    "status",
    ["closed", "cancelled"],
)
def test_applicant_keeps_job_ended_by_employer(
    client,
    employer,
    worker,
    job,
    status,
):

    apply(client, worker, job.id)

    assert client.patch(
        f"{BASE}/jobs/me/{job.id}/status",
        headers=employer["headers"],
        json={"status": status},
    ).status_code == 200

    [item] = my_applications(client, worker)

    assert item["job_state"] == status

    assert item["job"]["title"] == job.title


def test_applicant_keeps_expired_job(
    client,
    db,
    worker,
    job,
):

    apply(client, worker, job.id)

    JobRepository(db).get_by_id(job.id).expires_at = (
        datetime.now(timezone.utc)
        .replace(tzinfo=None, microsecond=0)
        - timedelta(hours=1)
    )

    db.commit()

    [item] = my_applications(client, worker)

    assert item["job_state"] == "expired"

    assert item["job"]["title"] == job.title


def test_applicant_never_sees_unapproved_content(
    client,
    db,
    employer,
    worker,
    job,
):

    apply(client, worker, job.id)

    # Editing sends the job back to moderation.

    assert client.patch(
        f"{BASE}/jobs/me/{job.id}",
        headers=employer["headers"],
        json={"title": "Unreviewed new title"},
    ).status_code == 200

    stored = JobRepository(db).get_by_id(job.id)

    for moderation in ("pending", "flagged", "rejected"):

        stored.moderation_status = moderation

        db.commit()

        [item] = my_applications(client, worker)

        assert item["job"] is None

        assert item["job_state"] == "unavailable"


# ========================================
# Test 17: Listing and pagination
# ========================================

def test_application_listing_and_pagination(
    client,
    employer,
    worker,
    make_user,
    job,
):

    other = make_user()

    apply(client, worker, job.id)

    apply(client, other, job.id)

    personal = client.get(
        f"{BASE}/applications/me",
        headers=worker["headers"],
    )

    assert personal.status_code == 200

    assert personal.json()["total"] == 1

    assert personal.headers["Cache-Control"] == (
        "no-store"
    )

    first = client.get(
        f"{BASE}/jobs/me/{job.id}/applications",
        headers=employer["headers"],
        params={
            "page": 1,
            "page_size": 1,
            "status": "pending",
        },
    )

    second = client.get(
        f"{BASE}/jobs/me/{job.id}/applications",
        headers=employer["headers"],
        params={
            "page": 2,
            "page_size": 1,
            "status": "pending",
        },
    )

    assert first.status_code == 200

    assert second.status_code == 200

    assert first.json()["total"] == 2

    assert second.json()["total"] == 2

    assert (
        first.json()["items"][0]["id"]
        != second.json()["items"][0]["id"]
    )


# ========================================
# Test 18: Inactive applicant
# ========================================

def test_inactive_applicant_cannot_be_accepted(
    db,
    client,
    worker,
    employer,
    job,
):

    application = apply(
        client,
        worker,
        job.id,
    ).json()

    stored_user = UserRepository(db).get_by_id(
        worker["id"]
    )

    stored_user.is_active = False

    db.commit()

    assert review(
        client,
        employer,
        job.id,
        application["id"],
        "accepted",
    ).status_code == 403


# ========================================
# Test 19: Protect accepted employment terms
# ========================================

def test_job_content_frozen_after_acceptance(
    client,
    worker,
    employer,
    job,
):

    application = apply(
        client,
        worker,
        job.id,
    ).json()

    assert review(
        client,
        employer,
        job.id,
        application["id"],
        "accepted",
    ).status_code == 200

    result = client.patch(
        f"{BASE}/jobs/me/{job.id}",
        headers=employer["headers"],
        json={
            "workers_required": 1,
            "wage_amount": "100.00",
        },
    )

    assert result.status_code == 409

    current = client.get(
        f"{BASE}/jobs/me/{job.id}",
        headers=employer["headers"],
    ).json()

    assert current["workers_required"] == 2

    assert Decimal(
        current["wage_amount"]
    ) == Decimal("600.00")


# ========================================
# Test 20: Coordinate-pair regression
# ========================================

def test_single_changed_coordinate(
    db,
    employer,
    make_job,
):

    job = make_job(publish=False)

    service = JobService(db)

    service.update_job(
        employer["id"],
        job.id,

        JobUpdateRequest(
            latitude="16.500000",
            longitude="80.600000",
        ),
    )

    result = service.update_job(
        employer["id"],
        job.id,

        JobUpdateRequest(
            latitude="16.510000",
            longitude="80.600000",
        ),
    )

    assert result.latitude == Decimal(
        "16.510000"
    )

    assert result.longitude == Decimal(
        "80.600000"
    )

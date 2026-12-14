
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app

from app.core.security import create_access_token

from app.database.connection import engine, get_db

from app.repositories import (
    UserRepository,
    NotificationRepository,
    SavedJobRepository,
    InteractionRepository,
)

from app.schemas import (
    JobCreateRequest,
    JobModerationRequest,
    JobPublishRequest,
    JobStatusUpdateRequest,
)

from app.services import (
    JobService,
    EngagementService,
)


BASE = "/api/v1"


# ========================================
# Fixtures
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

    def create(*, admin=False):

        user = UserRepository(db).create(
            full_name="Engagement Test User",
            email=f"{uuid4().hex}@example.com",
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
                ),
            },
        }

    return create


@pytest.fixture
def worker(make_user):
    return make_user()


@pytest.fixture
def employer(make_user):
    return make_user()


@pytest.fixture
def admin(make_user):
    return make_user(admin=True)


@pytest.fixture
def make_job(db, employer, admin):

    def create(*, publish=True):

        service = JobService(db)

        job = service.create_job(
            employer["id"],
            JobCreateRequest(
                title=f"Test-{uuid4().hex} Farm Work",
                description=(
                    "Workers required for seasonal "
                    "agricultural harvesting."
                ),
                wage_amount="600.00",
                wage_type="daily",
                location="Amaravati",
                workers_required=3,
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


@pytest.fixture
def make_notification(db):

    def create(user_id, title="Test notification"):

        notification = NotificationRepository(db).create(
            user_id=user_id,
            notification_type="system",
            title=title,
            message="Engagement integration test",
            payload={"test": True},
        )

        notification_id = notification.id

        db.commit()

        return notification_id

    return create


def save(client, user, job_id):

    return client.put(
        f"{BASE}/saved-jobs/{job_id}",
        headers=user["headers"],
    )


def unsave(client, user, job_id):

    return client.delete(
        f"{BASE}/saved-jobs/{job_id}",
        headers=user["headers"],
    )


def record(client, user, **event):

    return client.post(
        f"{BASE}/interactions",
        headers=user["headers"],
        json=event,
    )


def unread_count(client, user):

    response = client.get(
        f"{BASE}/notifications/unread-count",
        headers=user["headers"],
    )

    assert response.status_code == 200

    return response.json()["unread_count"]


# ========================================
# Test 1: Save is idempotent
# ========================================

def test_save_job_idempotency(
    db, client, worker, job
):

    first = save(client, worker, job.id)

    second = save(client, worker, job.id)

    assert first.status_code == 200

    assert first.json() == {
        "job_id": job.id,
        "saved": True,
        "changed": True,
    }

    assert second.status_code == 200

    assert second.json()["changed"] is False

    events, total = InteractionRepository(db).list_by_user(
        worker["id"],
        interaction_type="save",
    )

    assert total == 1

    assert events[0].job_id == job.id


# ========================================
# Test 2: Unsave is idempotent
# ========================================

def test_unsave_job_idempotency(
    db, client, worker, job
):

    assert save(
        client, worker, job.id
    ).status_code == 200

    first = unsave(client, worker, job.id)

    second = unsave(client, worker, job.id)

    assert first.status_code == 200

    assert first.json()["saved"] is False

    assert first.json()["changed"] is True

    assert second.status_code == 200

    assert second.json()["changed"] is False

    events, total = InteractionRepository(db).list_by_user(
        worker["id"],
        interaction_type="unsave",
    )

    assert total == 1


# ========================================
# Test 3: Unavailable bookmark privacy
# ========================================

def test_unavailable_saved_job(
    db, client, worker, employer, job
):

    assert save(
        client, worker, job.id
    ).status_code == 200

    JobService(db).change_job_status(
        employer["id"],
        job.id,
        JobStatusUpdateRequest(status="closed"),
    )

    response = client.get(
        f"{BASE}/saved-jobs",
        headers=worker["headers"],
    )

    assert response.status_code == 200

    item = response.json()["items"][0]

    assert item["available"] is False

    assert item["job"] is None

    filtered = client.get(
        f"{BASE}/saved-jobs",
        headers=worker["headers"],
        params={"available_only": True},
    )

    assert filtered.json()["total"] == 0

    assert unsave(
        client, worker, job.id
    ).status_code == 200


# ========================================
# Test 4: Own jobs and draft jobs
# ========================================

def test_invalid_bookmark_targets(
    client, employer, worker, job, make_job
):

    assert save(
        client, employer, job.id
    ).status_code == 403

    draft = make_job(publish=False)

    assert save(
        client, worker, draft.id
    ).status_code == 404


# ========================================
# Test 5: Saved job ownership
# ========================================

def test_saved_job_privacy(
    client, worker, make_user, job
):

    other = make_user()

    assert save(
        client, worker, job.id
    ).status_code == 200

    response = client.get(
        f"{BASE}/saved-jobs",
        headers=other["headers"],
    )

    assert response.json()["total"] == 0

    removed = unsave(
        client, other, job.id
    )

    assert removed.json()["changed"] is False

    state = client.get(
        f"{BASE}/saved-jobs/{job.id}",
        headers=worker["headers"],
    )

    assert state.json()["saved"] is True


# ========================================
# Test 6: Client interaction validation
# ========================================

def test_invalid_client_interactions(
    client, worker, job
):

    invalid_events = [
        {"interaction_type": "apply", "job_id": job.id},
        {"interaction_type": "withdraw", "job_id": job.id},
        {"interaction_type": "save", "job_id": job.id},
        {"interaction_type": "unsave", "job_id": job.id},
        {"interaction_type": "view"},
        {"interaction_type": "search"},
        {
            "interaction_type": "view",
            "job_id": job.id,
            "duration_seconds": -1,
        },
        {
            "interaction_type": "click",
            "job_id": job.id,
            "duration_seconds": 20,
        },
        {
            "interaction_type": "view",
            "job_id": job.id,
            "user_id": 999,
        },
        {
            "interaction_type": "search",
            "search_query": "   ",
        },
        {
            "interaction_type": "search",
            "search_query": "farm work",
            "job_id": job.id,
        },
    ]

    for event in invalid_events:

        response = record(
            client,
            worker,
            **event,
        )

        assert response.status_code == 422, event


# ========================================
# Test 7: Interaction and search history
# ========================================

def test_interaction_and_search_history(
    client, worker, make_user, job
):

    other = make_user()

    events = [
        {
            "interaction_type": "view",
            "job_id": job.id,
            "duration_seconds": 25,
        },
        {
            "interaction_type": "click",
            "job_id": job.id,
        },
        {
            "interaction_type": "dismiss",
            "job_id": job.id,
            "source": "recommendation",
        },
        {
            "interaction_type": "search",
            "search_query": "  Farm   work  ",
        },
        {
            "interaction_type": "voice_search",
            "search_query": "వరి కోత పని",
        },
    ]

    for event in events:

        assert record(
            client, worker, **event
        ).status_code == 201

    history = client.get(
        f"{BASE}/interactions/me",
        headers=worker["headers"],
    )

    assert history.status_code == 200

    assert history.json()["total"] == 5

    searches = client.get(
        f"{BASE}/interactions/me/search-history",
        headers=worker["headers"],
    )

    assert searches.json()["total"] == 2

    assert {
        event["search_query"]
        for event in searches.json()["items"]
    } == {
        "Farm work",
        "వరి కోత పని",
    }

    private_history = client.get(
        f"{BASE}/interactions/me",
        headers=other["headers"],
    )

    assert private_history.json()["total"] == 0


# ========================================
# Test 8: Hidden job events rejected
# ========================================

def test_hidden_job_interaction(
    client, worker, make_job
):

    draft = make_job(publish=False)

    response = record(
        client,
        worker,
        interaction_type="view",
        job_id=draft.id,
    )

    assert response.status_code == 404


# ========================================
# Test 9: Automatic recruitment events
# ========================================

def test_application_events_recorded(
    db, client, worker, job
):

    application = client.post(
        f"{BASE}/jobs/{job.id}/applications",
        headers=worker["headers"],
        json={},
    )

    assert application.status_code == 201

    application_id = application.json()["id"]

    duplicate = client.post(
        f"{BASE}/jobs/{job.id}/applications",
        headers=worker["headers"],
        json={},
    )

    assert duplicate.status_code == 409

    withdrawn = client.post(
        f"{BASE}/applications/me/"
        f"{application_id}/withdraw",
        headers=worker["headers"],
    )

    assert withdrawn.status_code == 200

    events, total = InteractionRepository(db).list_by_user(
        worker["id"]
    )

    assert total == 2

    assert [
        event.interaction_type
        for event in events
    ] == [
        "withdraw",
        "apply",
    ]

    assert all(
        event.event_metadata["application_id"]
        == application_id
        for event in events
    )


# ========================================
# Test 10: Atomic bookmark rollback
# ========================================

def test_save_rolls_back_on_event_failure(
    db, worker, job, monkeypatch
):

    service = EngagementService(db)

    def fail(**kwargs):
        raise RuntimeError(
            "Simulated interaction write failure"
        )

    monkeypatch.setattr(
        service.interactions,
        "create",
        fail,
    )

    with pytest.raises(RuntimeError):

        service.save_job(
            worker["id"],
            job.id,
        )

    saved = SavedJobRepository(db).get(
        worker["id"],
        job.id,
    )

    assert saved is None


# ========================================
# Test 11: Recruitment notification listing
# ========================================

def test_real_application_notification(
    client, worker, employer, job
):

    response = client.post(
        f"{BASE}/jobs/{job.id}/applications",
        headers=worker["headers"],
        json={},
    )

    assert response.status_code == 201

    notifications = client.get(
        f"{BASE}/notifications",
        headers=employer["headers"],
        params={
            "notification_type": "application_received",
            "unread_only": True,
        },
    )

    assert notifications.status_code == 200

    data = notifications.json()

    assert data["total"] == 1

    assert data["items"][0]["payload"][
        "application_id"
    ] == response.json()["id"]

    assert unread_count(client, employer) == 1

    assert unread_count(client, worker) == 0


# ========================================
# Test 12: Read and unread state
# ========================================

def test_notification_read_state(
    client, worker, make_notification
):

    notification_id = make_notification(
        worker["id"]
    )

    path = (
        f"{BASE}/notifications/"
        f"{notification_id}/read"
    )

    first = client.patch(
        path,
        headers=worker["headers"],
        json={"is_read": True},
    )

    assert first.status_code == 200

    assert first.json()["is_read"] is True

    timestamp = first.json()["read_at"]

    assert timestamp is not None

    repeated = client.patch(
        path,
        headers=worker["headers"],
        json={"is_read": True},
    )

    assert repeated.json()["read_at"] == timestamp

    assert unread_count(client, worker) == 0

    unread = client.patch(
        path,
        headers=worker["headers"],
        json={"is_read": False},
    )

    assert unread.json()["is_read"] is False

    assert unread.json()["read_at"] is None

    assert unread_count(client, worker) == 1


# ========================================
# Test 13: Mark all notifications read
# ========================================

def test_mark_all_notifications_read(
    client, worker, make_user, make_notification
):

    other = make_user()

    for _ in range(3):
        make_notification(worker["id"])

    make_notification(other["id"])

    response = client.post(
        f"{BASE}/notifications/read-all",
        headers=worker["headers"],
    )

    assert response.status_code == 200

    assert response.json()["updated_count"] == 3

    assert unread_count(client, worker) == 0

    assert unread_count(client, other) == 1

    repeated = client.post(
        f"{BASE}/notifications/read-all",
        headers=worker["headers"],
    )

    assert repeated.json()["updated_count"] == 0


# ========================================
# Test 14: Notification ownership
# ========================================

def test_notification_privacy(
    client, worker, make_user, make_notification
):

    other = make_user()

    notification_id = make_notification(
        worker["id"]
    )

    path = (
        f"{BASE}/notifications/{notification_id}"
    )

    assert client.get(
        path,
        headers=other["headers"],
    ).status_code == 404

    assert client.patch(
        f"{path}/read",
        headers=other["headers"],
        json={"is_read": True},
    ).status_code == 404

    assert unread_count(client, worker) == 1


# ========================================
# Test 15: Authentication required
# ========================================

def test_engagement_authentication(
    client, job
):

    requests = [
        ("PUT", f"/saved-jobs/{job.id}", None),
        ("DELETE", f"/saved-jobs/{job.id}", None),
        ("GET", "/saved-jobs", None),
        ("GET", f"/saved-jobs/{job.id}", None),
        (
            "POST",
            "/interactions",
            {
                "interaction_type": "view",
                "job_id": job.id,
            },
        ),
        ("GET", "/interactions/me", None),
        ("GET", "/interactions/me/search-history", None),
        ("GET", "/notifications", None),
        ("GET", "/notifications/unread-count", None),
        ("POST", "/notifications/read-all", None),
        ("GET", "/notifications/1", None),
        (
            "PATCH",
            "/notifications/1/read",
            {"is_read": True},
        ),
    ]

    for method, path, body in requests:

        response = client.request(
            method,
            f"{BASE}{path}",
            json=body,
        )

        assert response.status_code == 401, path


# ========================================
# Test 16: Pagination and private caching
# ========================================

def test_engagement_pagination(
    client, worker, make_job, make_notification
):

    for _ in range(3):

        job = make_job()

        assert save(
            client, worker, job.id
        ).status_code == 200

        make_notification(worker["id"])

    for path in [
        "/saved-jobs",
        "/interactions/me",
        "/notifications",
    ]:

        first = client.get(
            f"{BASE}{path}",
            headers=worker["headers"],
            params={"page": 1, "page_size": 2},
        )

        second = client.get(
            f"{BASE}{path}",
            headers=worker["headers"],
            params={"page": 2, "page_size": 2},
        )

        assert first.status_code == 200

        assert second.status_code == 200

        assert first.json()["total"] == 3

        assert len(first.json()["items"]) == 2

        assert len(second.json()["items"]) == 1

        assert first.headers["Cache-Control"] == (
            "no-store"
        )

        invalid = client.get(
            f"{BASE}{path}",
            headers=worker["headers"],
            params={"page_size": 101},
        )

        assert invalid.status_code == 422


from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app

from app.core.security import create_access_token

from app.database.connection import engine, get_db

from app.repositories import (
    UserRepository,
    JobRepository,
    IndexingTaskRepository,
)

from app.models.job_embedding import JobEmbedding

from app.schemas import (
    JobCreateRequest,
    JobPublishRequest,
    JobScreeningResult,
)

from app.services import JobService

from app.services.exceptions import (
    JobStaleContentError,
    JobModerationConflictError,
)


BASE = "/api/v1"


# ========================================
# Database and API fixtures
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

    app.dependency_overrides[get_db] = (
        override_db
    )

    try:

        with TestClient(app) as test_client:

            yield test_client

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(previous)


@pytest.fixture
def create_user(db):

    def create(*, admin=False):

        user = UserRepository(db).create(
            full_name="Job Integration User",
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
                )
            },
        }

    return create


@pytest.fixture
def employer(create_user):

    return create_user()


@pytest.fixture
def admin(create_user):

    return create_user(admin=True)


@pytest.fixture
def payload():

    return {
        "title": (
            f"Test-{uuid4().hex[:16]} "
            "Paddy Harvesting"
        ),

        "description": (
            "Experienced agricultural workers "
            "required for seasonal harvesting."
        ),

        "category": "Agriculture",

        "wage_amount": "600.00",

        "wage_type": "daily",

        "workers_required": 10,

        "experience_required": "2.00",

        "location": "Amaravati",

        "city": "Amaravati",

        "state": "Andhra Pradesh",

        "language": "te",
    }


@pytest.fixture
def draft(client, employer, payload):

    response = client.post(
        f"{BASE}/jobs",
        headers=employer["headers"],
        json=payload,
    )

    assert response.status_code == 201

    return response.json()


def moderate(
    client,
    admin,
    job,
    status="approved",
    reason=None,
):

    return client.patch(
        f"{BASE}/admin/jobs/{job['id']}/moderation",

        headers=admin["headers"],

        json={
            "moderation_status": status,
            "reason": reason,
            "expected_content_hash": (
                job["content_hash"]
            ),
        },
    )


@pytest.fixture
def published(
    client,
    employer,
    admin,
    draft,
):

    approved = moderate(
        client,
        admin,
        draft,
    )

    assert approved.status_code == 200

    response = client.post(
        f"{BASE}/jobs/me/{draft['id']}/publish",
        headers=employer["headers"],
        json={},
    )

    assert response.status_code == 200

    return response.json()


# ========================================
# Test 1: Complete public lifecycle
# ========================================

def test_complete_job_lifecycle(
    client,
    employer,
    admin,
    draft,
):

    job_id = draft["id"]

    assert draft["status"] == "draft"

    assert draft["moderation_status"] == "pending"

    assert client.get(
        f"{BASE}/jobs/{job_id}"
    ).status_code == 404

    denied = client.post(
        f"{BASE}/jobs/me/{job_id}/publish",
        headers=employer["headers"],
        json={},
    )

    assert denied.status_code == 409

    approved = moderate(
        client,
        admin,
        draft,
    )

    assert approved.status_code == 200

    assert approved.json()["status"] == "draft"

    published = client.post(
        f"{BASE}/jobs/me/{job_id}/publish",
        headers=employer["headers"],
        json={},
    )

    assert published.status_code == 200

    assert published.json()["status"] == "open"

    public = client.get(
        f"{BASE}/jobs/{job_id}"
    )

    assert public.status_code == 200

    closed = client.patch(
        f"{BASE}/jobs/me/{job_id}/status",

        headers=employer["headers"],

        json={"status": "closed"},
    )

    assert closed.status_code == 200

    assert client.get(
        f"{BASE}/jobs/{job_id}"
    ).status_code == 404


# ========================================
# Test 2: Unauthorized requests
# ========================================

def test_anonymous_cannot_create_job(
    client,
    payload,
):

    response = client.post(
        f"{BASE}/jobs",
        json=payload,
    )

    assert response.status_code == 401


# ========================================
# Test 3: Employer injection
# ========================================

def test_employer_id_injection_rejected(
    client,
    employer,
    payload,
):

    response = client.post(
        f"{BASE}/jobs",
        headers=employer["headers"],
        json={
            **payload,
            "employer_id": 999,
        },
    )

    assert response.status_code == 422


# ========================================
# Test 4: Ownership isolation
# ========================================

def test_cross_employer_access(
    client,
    create_user,
    draft,
):

    other = create_user()

    path = f"{BASE}/jobs/me/{draft['id']}"

    assert client.get(
        path,
        headers=other["headers"],
    ).status_code == 404

    assert client.patch(
        path,
        headers=other["headers"],
        json={"wage_amount": "999.00"},
    ).status_code == 404

    assert client.post(
        f"{path}/publish",
        headers=other["headers"],
        json={},
    ).status_code == 404

    assert client.patch(
        f"{path}/status",
        headers=other["headers"],
        json={"status": "cancelled"},
    ).status_code == 404


# ========================================
# Test 5: Administrator protection
# ========================================

def test_regular_user_cannot_moderate(
    client,
    employer,
    draft,
):

    response = moderate(
        client,
        employer,
        draft,
    )

    assert response.status_code == 403

    response = client.get(
        f"{BASE}/admin/jobs",
        headers=employer["headers"],
    )

    assert response.status_code == 403


# ========================================
# Test 6: Stale moderation
# ========================================

def test_stale_moderation_rejected(
    client,
    employer,
    admin,
    draft,
):

    updated = client.patch(
        f"{BASE}/jobs/me/{draft['id']}",

        headers=employer["headers"],

        json={
            "wage_amount": "850.00"
        },
    )

    assert updated.status_code == 200

    assert (
        updated.json()["content_hash"]
        != draft["content_hash"]
    )

    stale = moderate(
        client,
        admin,
        draft,
    )

    assert stale.status_code == 409

    fresh = moderate(
        client,
        admin,
        updated.json(),
    )

    assert fresh.status_code == 200


# ========================================
# Test 7: Public response privacy
# ========================================

def test_public_response_privacy(
    client,
    published,
):

    response = client.get(
        f"{BASE}/jobs/{published['id']}"
    )

    assert response.status_code == 200

    body = response.json()

    for field in (
        "risk_score",
        "risk_reason",
        "moderation_reason",
        "moderation_status",
        "content_hash",
    ):

        assert field not in body


# ========================================
# Test 8: Public search
# ========================================

def test_public_search_and_filters(
    client,
    published,
):

    response = client.get(
        f"{BASE}/jobs",

        params={
            "search": published["title"],
            "category": "agriculture",
            "wage_type": "daily",
            "min_wage": "500",
            "max_wage": "700",
            "page": 1,
            "page_size": 10,
        },
    )

    assert response.status_code == 200

    body = response.json()

    assert body["total"] == 1

    assert body["items"][0]["id"] == (
        published["id"]
    )


# ========================================
# Test 9: Invalid search filters
# ========================================

def test_invalid_public_search(client):

    response = client.get(
        f"{BASE}/jobs",
        params={
            "min_wage": "500"
        },
    )

    assert response.status_code == 422


# ========================================
# Test 10: Employer static routes
# ========================================

def test_employer_job_listing(
    client,
    employer,
    draft,
):

    response = client.get(
        f"{BASE}/jobs/me",
        headers=employer["headers"],
    )

    assert response.status_code == 200

    assert response.json()["total"] == 1

    assert response.json()["items"][0]["id"] == (
        draft["id"]
    )

    assert response.headers["Cache-Control"] == (
        "no-store"
    )


# ========================================
# Test 11: Publication creates index task
# ========================================

def test_publication_creates_upsert_task(
    db,
    published,
):

    tasks = IndexingTaskRepository(
        db
    ).list_by_job(
        published["id"]
    )

    assert len(tasks) == 1

    assert tasks[0].operation == "upsert"

    assert tasks[0].status == "pending"

    assert tasks[0].content_hash == (
        published["content_hash"]
    )


# ========================================
# Test 12: Edit invalidates indexing
# ========================================

def test_edit_invalidates_index(
    db,
    client,
    employer,
    published,
):

    job_id = published["id"]

    response = client.patch(
        f"{BASE}/jobs/me/{job_id}",

        headers=employer["headers"],

        json={
            "description": (
                "Updated seasonal agricultural "
                "worker requirements."
            )
        },
    )

    assert response.status_code == 200

    assert response.json()["status"] == "draft"

    assert response.json()[
        "moderation_status"
    ] == "pending"

    tasks = IndexingTaskRepository(
        db
    ).list_by_job(job_id)

    assert len(tasks) == 2

    assert tasks[0].operation == "upsert"

    assert tasks[0].status == "cancelled"

    assert tasks[1].operation == "delete"

    assert tasks[1].status == "pending"

    assert client.get(
        f"{BASE}/jobs/{job_id}"
    ).status_code == 404


# ========================================
# Test 13: Admin flag invalidates index
# ========================================

def test_flagged_job_removed(
    db,
    client,
    admin,
    published,
):

    result = moderate(
        client,
        admin,
        published,
        status="flagged",
        reason="Manual verification required",
    )

    assert result.status_code == 200

    body = result.json()

    assert body["status"] == "draft"

    assert body["moderation_status"] == "flagged"

    assert body["moderation_reason"] == (
        "Manual verification required"
    )

    tasks = IndexingTaskRepository(
        db
    ).list_by_job(
        published["id"]
    )

    assert tasks[-1].operation == "delete"

    assert client.get(
        f"{BASE}/jobs/{published['id']}"
    ).status_code == 404


# ========================================
# Test 14: Human and AI reasons separated
# ========================================

def test_screening_and_human_moderation(
    db,
    client,
    admin,
    draft,
):

    service = JobService(db)

    screened = service.apply_screening_result(
        draft["id"],

        JobScreeningResult(
            expected_content_hash=(
                draft["content_hash"]
            ),
            risk_score=Decimal("0.85000"),
            risk_reason="Synthetic test risk result",
            flagged=True,
        ),
    )

    assert screened.moderation_status == "flagged"

    approved = moderate(
        client,
        admin,
        screened.model_dump(mode="json"),
        reason="Administrator reviewed evidence",
    )

    assert approved.status_code == 200

    body = approved.json()

    assert body["risk_reason"] == (
        "Synthetic test risk result"
    )

    assert body["moderation_reason"] == (
        "Administrator reviewed evidence"
    )

    assert body["status"] == "draft"


# ========================================
# Test 15: Late AI results rejected
# ========================================

def test_late_screening_cannot_override_admin(
    db,
    client,
    admin,
    draft,
):

    response = moderate(
        client,
        admin,
        draft,
    )

    assert response.status_code == 200

    with pytest.raises(
        JobModerationConflictError
    ):

        JobService(db).apply_screening_result(
            draft["id"],

            JobScreeningResult(
                expected_content_hash=(
                    draft["content_hash"]
                ),
                risk_score="0.90000",
                risk_reason="Synthetic test result",
                flagged=True,
            ),
        )


# ========================================
# Test 16: Stale AI screening rejected
# ========================================

def test_stale_screening_rejected(
    db,
    client,
    employer,
    draft,
):

    edited = client.patch(
        f"{BASE}/jobs/me/{draft['id']}",

        headers=employer["headers"],

        json={
            "wage_amount": "950.00"
        },
    )

    assert edited.status_code == 200

    with pytest.raises(JobStaleContentError):

        JobService(db).apply_screening_result(
            draft["id"],

            JobScreeningResult(
                expected_content_hash=(
                    draft["content_hash"]
                ),
                risk_score="0.10000",
                risk_reason="Synthetic test result",
                flagged=False,
            ),
        )


# ========================================
# Test 17: Atomic publication rollback
# ========================================

def test_indexing_failure_rolls_back_publication(
    db,
    client,
    employer,
    admin,
    draft,
    monkeypatch,
):

    approved = moderate(
        client,
        admin,
        draft,
    )

    assert approved.status_code == 200

    service = JobService(db)

    def failing_enqueue(**kwargs):

        raise RuntimeError(
            "Simulated indexing failure"
        )

    monkeypatch.setattr(
        service.indexing,
        "enqueue",
        failing_enqueue,
    )

    with pytest.raises(RuntimeError):

        service.publish_job(
            employer["id"],
            draft["id"],
            JobPublishRequest(),
        )

    stored = service.get_job(
        employer["id"],
        draft["id"],
    )

    assert stored.status == "draft"

    assert stored.published_at is None

    assert service.indexing.list_by_job(
        draft["id"]
    ) == []


# ========================================
# Test 18: Stored embedding invalidation
# ========================================

def test_stored_embedding_removed_on_close(
    db,
    client,
    employer,
    published,
):

    embedding = JobEmbedding(
        job_id=published["id"],
        embedding=bytes(384 * 4),
        embedding_dimension=384,
        model_name="test-model",
        model_version="test-version",
        content_hash=published["content_hash"],
    )

    db.add(embedding)

    db.flush()

    embedding_id = embedding.id

    db.commit()

    response = client.patch(
        f"{BASE}/jobs/me/{published['id']}/status",

        headers=employer["headers"],

        json={
            "status": "closed"
        },
    )

    assert response.status_code == 200

    db.expire_all()

    assert db.get(
        JobEmbedding,
        embedding_id,
    ) is None


# ========================================
# Test 19: Missing content hash rejected
# ========================================

def test_moderation_requires_fingerprint(
    client,
    admin,
    draft,
):

    response = client.patch(
        f"{BASE}/admin/jobs/{draft['id']}/moderation",

        headers=admin["headers"],

        json={
            "moderation_status": "approved"
        },
    )

    assert response.status_code == 409


# ========================================
# Test 20: Future publication hidden
# ========================================

def test_future_publication_hidden(
    db,
    client,
    published,
):

    repository = JobRepository(db)

    stored = repository.get_by_id(
        published["id"]
    )

    repository.update_lifecycle(
        stored,
        {
            "published_at": (
                datetime.now(timezone.utc)
                + timedelta(days=1)
            )
        },
    )

    db.commit()

    assert client.get(
        f"{BASE}/jobs/{published['id']}"
    ).status_code == 404

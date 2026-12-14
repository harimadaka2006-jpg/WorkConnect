
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from sqlalchemy.orm import Session

from app.database.connection import engine

from app.repositories import (
    UserRepository,
    JobRepository,
)

from app.schemas import (
    JobCreateRequest,
    JobUpdateRequest,
    JobPublishRequest,
    JobStatusUpdateRequest,
    JobSearchRequest,
)

from app.services import JobService

from app.services.exceptions import (
    JobNotFoundError,
    JobEmployerNotFoundError,
    JobInactiveEmployerError,
    JobInvalidTransitionError,
    JobNotApprovedError,
    JobNotEditableError,
    JobExpiredError,
    JobPublicationError,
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
def service(db):

    return JobService(db)


@pytest.fixture
def prefix():

    return f"Test-{uuid4().hex[:16]}"


# ========================================
# Account fixtures
# ========================================

def create_employer(db):

    user = UserRepository(db).create(
        full_name="Job Service Test Employer",
        email=f"{uuid4().hex}@example.com",
        password_hash="test-only-hash",
    )

    user_id = user.id

    db.commit()

    return user_id


@pytest.fixture
def employer_id(db):

    return create_employer(db)


@pytest.fixture
def other_employer_id(db):

    return create_employer(db)


# ========================================
# Job fixtures
# ========================================

@pytest.fixture
def job_request(prefix):

    return JobCreateRequest(
        title=f"{prefix} Paddy Harvesting",
        description=(
            "Experienced workers required "
            "for seasonal agricultural work."
        ),
        category="Agriculture",
        subcategory="Paddy Harvesting",
        wage_amount="600.00",
        wage_type="daily",
        workers_required=10,
        experience_required="2.00",
        required_skills="Paddy Harvesting",
        location="Amaravati",
        city="Amaravati",
        state="Andhra Pradesh",
        country="India",
        language="te",
    )


@pytest.fixture
def job(
    service,
    employer_id,
    job_request,
):

    return service.create_job(
        employer_id,
        job_request,
    )


def approve_job(db, job_id):

    # Test-only moderation helper.
    # Real moderation is implemented later.

    repository = JobRepository(db)

    stored = repository.get_by_id(
        job_id,
        for_update=True,
    )

    repository.update_moderation(
        stored,
        {
            "moderation_status": "approved",
            "risk_score": Decimal("0.05000"),
            "risk_reason": "Test screening result",
        },
    )

    db.commit()


@pytest.fixture
def approved_job(db, job):

    approve_job(
        db,
        job.id,
    )

    return job


@pytest.fixture
def open_job(
    service,
    employer_id,
    approved_job,
):

    return service.publish_job(
        employer_id,
        approved_job.id,
        JobPublishRequest(),
    )


def deactivate_employer(db, employer_id):

    employer = UserRepository(db).get_by_id(
        employer_id,
        for_update=True,
    )

    employer.is_active = False

    db.commit()


# ========================================
# Creation and ownership: 10 tests
# ========================================

# Test 1

def test_create_job(
    service,
    employer_id,
    job_request,
):

    result = service.create_job(
        employer_id,
        job_request,
    )

    assert result.id > 0

    assert result.employer_id == employer_id

    assert result.status == "draft"

    assert result.moderation_status == "pending"

    assert result.risk_score is None


# Test 2

def test_created_job_persisted(db, job):

    db.expire_all()

    stored = JobRepository(db).get_by_id(
        job.id
    )

    assert stored is not None

    assert stored.title == job.title


# Test 3

def test_missing_employer(
    service,
    job_request,
):

    with pytest.raises(
        JobEmployerNotFoundError
    ):

        service.create_job(
            -1,
            job_request,
        )


# Test 4

def test_inactive_employer_cannot_create(
    db,
    service,
    employer_id,
    job_request,
):

    deactivate_employer(
        db,
        employer_id,
    )

    with pytest.raises(
        JobInactiveEmployerError
    ):

        service.create_job(
            employer_id,
            job_request,
        )


# Test 5

def test_get_owned_job(
    service,
    employer_id,
    job,
):

    result = service.get_job(
        employer_id,
        job.id,
    )

    assert result.id == job.id


# Test 6

def test_get_other_employer_job_denied(
    service,
    other_employer_id,
    job,
):

    with pytest.raises(JobNotFoundError):

        service.get_job(
            other_employer_id,
            job.id,
        )


# Test 7

def test_get_missing_job(
    service,
    employer_id,
):

    with pytest.raises(JobNotFoundError):

        service.get_job(
            employer_id,
            -1,
        )


# Tests 8-10

@pytest.mark.parametrize(
    "operation",
    ["update", "publish", "cancel"],
)
def test_other_employer_mutation_denied(
    service,
    other_employer_id,
    approved_job,
    operation,
):

    with pytest.raises(JobNotFoundError):

        if operation == "update":

            service.update_job(
                other_employer_id,
                approved_job.id,
                JobUpdateRequest(
                    wage_amount="900.00"
                ),
            )

        elif operation == "publish":

            service.publish_job(
                other_employer_id,
                approved_job.id,
                JobPublishRequest(),
            )

        else:

            service.change_job_status(
                other_employer_id,
                approved_job.id,
                JobStatusUpdateRequest(
                    status="cancelled"
                ),
            )


# ========================================
# Job editing: 10 tests
# ========================================

# Test 11

def test_update_draft_job(
    service,
    employer_id,
    job,
):

    result = service.update_job(
        employer_id,
        job.id,
        JobUpdateRequest(
            wage_amount="750.00"
        ),
    )

    assert result.wage_amount == Decimal(
        "750.00"
    )

    assert result.status == "draft"

    assert result.moderation_status == "pending"


# Test 12

def test_edit_open_job_resets_lifecycle(
    service,
    employer_id,
    open_job,
):

    result = service.update_job(
        employer_id,
        open_job.id,
        JobUpdateRequest(
            wage_amount="900.00"
        ),
    )

    assert result.status == "draft"

    assert result.published_at is None

    assert result.moderation_status == "pending"

    assert result.risk_score is None

    assert result.risk_reason is None


# Test 13

def test_edit_approved_draft_resets_moderation(
    service,
    employer_id,
    approved_job,
):

    result = service.update_job(
        employer_id,
        approved_job.id,
        JobUpdateRequest(
            title="Updated Harvesting Workers"
        ),
    )

    assert result.status == "draft"

    assert result.moderation_status == "pending"

    assert result.risk_score is None


# Test 14

def test_empty_edit_preserves_approval(
    service,
    employer_id,
    open_job,
):

    result = service.update_job(
        employer_id,
        open_job.id,
        JobUpdateRequest(),
    )

    assert result.status == "open"

    assert result.moderation_status == "approved"


# Test 15

def test_same_value_preserves_approval(
    service,
    employer_id,
    open_job,
):

    result = service.update_job(
        employer_id,
        open_job.id,
        JobUpdateRequest(
            wage_amount="600.00"
        ),
    )

    assert result.status == "open"

    assert result.moderation_status == "approved"


# Tests 16-18

@pytest.mark.parametrize(
    "status",
    ["closed", "cancelled", "filled"],
)
def test_terminal_job_not_editable(
    db,
    service,
    employer_id,
    job,
    status,
):

    repository = JobRepository(db)

    stored = repository.get_by_id(job.id)

    repository.update_lifecycle(
        stored,
        {"status": status},
    )

    db.commit()

    with pytest.raises(JobNotEditableError):

        service.update_job(
            employer_id,
            job.id,
            JobUpdateRequest(
                wage_amount="900.00"
            ),
        )


# Test 19

def test_clear_optional_content(
    service,
    employer_id,
    job,
):

    result = service.update_job(
        employer_id,
        job.id,
        JobUpdateRequest(
            category=None,
            required_skills=None,
        ),
    )

    assert result.category is None

    assert result.required_skills is None


# Test 20

def test_update_expiration(
    service,
    employer_id,
    job,
):

    expiration = (
        datetime.now(timezone.utc)
        + timedelta(days=10)
    ).replace(microsecond=0)

    result = service.update_job(
        employer_id,
        job.id,
        JobUpdateRequest(
            expires_at=expiration,
        ),
    )

    assert result.expires_at == (
        expiration.replace(tzinfo=None)
    )

    assert result.moderation_status == "pending"


# ========================================
# Publication: 10 tests
# ========================================

# Test 21

def test_publish_approved_job(open_job):

    assert open_job.status == "open"

    assert open_job.moderation_status == "approved"

    assert open_job.published_at is not None


# Tests 22-24

@pytest.mark.parametrize(
    "moderation_status",
    ["pending", "flagged", "rejected"],
)
def test_publish_unapproved_job_denied(
    db,
    service,
    employer_id,
    job,
    moderation_status,
):

    repository = JobRepository(db)

    stored = repository.get_by_id(job.id)

    repository.update_moderation(
        stored,
        {
            "moderation_status": moderation_status,
        },
    )

    db.commit()

    with pytest.raises(JobNotApprovedError):

        service.publish_job(
            employer_id,
            job.id,
            JobPublishRequest(),
        )


# Test 25

def test_duplicate_publication_denied(
    service,
    employer_id,
    open_job,
):

    with pytest.raises(
        JobInvalidTransitionError
    ):

        service.publish_job(
            employer_id,
            open_job.id,
            JobPublishRequest(),
        )


# Test 26

def test_expired_draft_cannot_publish(
    db,
    service,
    employer_id,
    approved_job,
):

    repository = JobRepository(db)

    stored = repository.get_by_id(
        approved_job.id
    )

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

    with pytest.raises(JobExpiredError):

        service.publish_job(
            employer_id,
            approved_job.id,
            JobPublishRequest(),
        )


# Test 27

def test_publication_deadline_bypass_denied(
    service,
    employer_id,
    approved_job,
):

    with pytest.raises(JobPublicationError):

        service.publish_job(
            employer_id,
            approved_job.id,
            JobPublishRequest(
                expires_at=(
                    datetime.now(timezone.utc)
                    + timedelta(days=30)
                ),
            ),
        )


# Test 28

def test_publish_with_same_expiration(
    db,
    service,
    employer_id,
    job,
):

    expiration = (
        datetime.now(timezone.utc)
        + timedelta(days=7)
    ).replace(microsecond=0)

    service.update_job(
        employer_id,
        job.id,
        JobUpdateRequest(
            expires_at=expiration
        ),
    )

    approve_job(db, job.id)

    result = service.publish_job(
        employer_id,
        job.id,
        JobPublishRequest(
            expires_at=expiration
        ),
    )

    assert result.status == "open"

    assert result.expires_at == (
        expiration.replace(tzinfo=None)
    )


# Test 29

def test_inactive_employer_cannot_publish(
    db,
    service,
    employer_id,
    approved_job,
):

    deactivate_employer(
        db,
        employer_id,
    )

    with pytest.raises(
        JobInactiveEmployerError
    ):

        service.publish_job(
            employer_id,
            approved_job.id,
            JobPublishRequest(),
        )


# Test 30

def test_edited_job_requires_new_approval(
    service,
    employer_id,
    open_job,
):

    service.update_job(
        employer_id,
        open_job.id,
        JobUpdateRequest(
            wage_amount="800.00"
        ),
    )

    with pytest.raises(JobNotApprovedError):

        service.publish_job(
            employer_id,
            open_job.id,
            JobPublishRequest(),
        )


# ========================================
# Status management: 4 tests
# ========================================

# Tests 31-32

@pytest.mark.parametrize(
    "status",
    ["closed", "cancelled"],
)
def test_close_or_cancel_open_job(
    service,
    employer_id,
    open_job,
    status,
):

    result = service.change_job_status(
        employer_id,
        open_job.id,
        JobStatusUpdateRequest(
            status=status
        ),
    )

    assert result.status == status

    with pytest.raises(JobNotFoundError):

        service.get_public_job(
            open_job.id
        )


# Test 33

def test_cancel_draft_job(
    service,
    employer_id,
    job,
):

    result = service.change_job_status(
        employer_id,
        job.id,
        JobStatusUpdateRequest(
            status="cancelled"
        ),
    )

    assert result.status == "cancelled"


# Test 34

def test_filled_requires_recruitment(
    service,
    employer_id,
    open_job,
):

    with pytest.raises(
        JobInvalidTransitionError
    ):

        service.change_job_status(
            employer_id,
            open_job.id,
            JobStatusUpdateRequest(
                status="filled"
            ),
        )

    stored = service.get_job(
        employer_id,
        open_job.id,
    )

    assert stored.status == "open"


# ========================================
# Listing and visibility: 4 tests
# ========================================

# Test 35

def test_list_employer_jobs_isolated(
    service,
    employer_id,
    other_employer_id,
    job,
    job_request,
):

    service.create_job(
        other_employer_id,
        job_request,
    )

    result = service.list_employer_jobs(
        employer_id
    )

    assert result.total == 1

    assert result.items[0].id == job.id


# Test 36

def test_employer_status_filter(
    service,
    employer_id,
    open_job,
    job_request,
):

    service.create_job(
        employer_id,
        job_request,
    )

    result = service.list_employer_jobs(
        employer_id,
        status="open",
    )

    assert result.total == 1

    assert result.items[0].id == open_job.id


# Test 37

def test_public_response_hides_risk(
    service,
    open_job,
):

    result = service.get_public_job(
        open_job.id
    )

    data = result.model_dump()

    assert data["status"] == "open"

    assert "risk_score" not in data

    assert "risk_reason" not in data

    assert "moderation_status" not in data


# Test 38

def test_public_search_excludes_draft(
    service,
    employer_id,
    open_job,
    job_request,
    prefix,
):

    service.create_job(
        employer_id,
        job_request,
    )

    result = service.list_public_jobs(
        JobSearchRequest(
            search=prefix
        )
    )

    assert result.total == 1

    assert result.items[0].id == open_job.id


# ========================================
# Transaction integrity: 2 tests
# ========================================

# Test 39

def test_create_job_rollback(
    service,
    employer_id,
    job_request,
    monkeypatch,
):

    original_create = service.jobs.create

    def failing_create(**kwargs):

        original_create(**kwargs)

        raise RuntimeError(
            "Simulated creation failure"
        )

    monkeypatch.setattr(
        service.jobs,
        "create",
        failing_create,
    )

    with pytest.raises(RuntimeError):

        service.create_job(
            employer_id,
            job_request,
        )

    assert service.jobs.count_by_employer(
        employer_id
    ) == 0


# Test 40

def test_content_edit_atomic_rollback(
    service,
    employer_id,
    open_job,
    monkeypatch,
):

    def failing_moderation(*args, **kwargs):

        raise RuntimeError(
            "Simulated moderation update failure"
        )

    monkeypatch.setattr(
        service.jobs,
        "update_moderation",
        failing_moderation,
    )

    with pytest.raises(RuntimeError):

        service.update_job(
            employer_id,
            open_job.id,
            JobUpdateRequest(
                wage_amount="1500.00"
            ),
        )

    restored = service.get_job(
        employer_id,
        open_job.id,
    )

    assert restored.wage_amount == Decimal(
        "600.00"
    )

    assert restored.status == "open"

    assert restored.moderation_status == "approved"

    assert restored.published_at is not None

    assert restored.risk_score == Decimal(
        "0.05000"
    )

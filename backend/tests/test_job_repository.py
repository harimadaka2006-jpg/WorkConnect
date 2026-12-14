
from datetime import (
    datetime,
    timedelta,
    timezone,
)

from decimal import Decimal

from uuid import uuid4

import pytest

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.connection import engine

from app.repositories import (
    UserRepository,
    JobRepository,
)

from app.schemas import (
    JobCreateRequest,
    JobUpdateRequest,
    JobSearchRequest,
    JobResponse,
    JobPublicResponse,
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

    return JobRepository(db)


@pytest.fixture
def prefix():

    return f"Test-{uuid4().hex[:16]}"


# ========================================
# Employer creation
# ========================================

def create_employer(db):

    user = UserRepository(db).create(
        full_name="Job Test Employer",
        email=f"{uuid4().hex}@example.com",
        password_hash="test-only-hash",
    )

    return user.id


@pytest.fixture
def employer_id(db):

    return create_employer(db)


# ========================================
# Job creation helpers
# ========================================

def make_job(
    repository,
    employer_id,
    prefix,
    **overrides,
):

    data = {
        "title": f"{prefix} Paddy Harvesting",
        "description": (
            "Experienced workers required "
            "for seasonal agricultural work."
        ),
        "category": "Agriculture",
        "subcategory": "Paddy Harvesting",
        "wage_amount": "600.00",
        "wage_type": "daily",
        "workers_required": 10,
        "experience_required": "2.00",
        "required_skills": "Paddy Harvesting",
        "location": "Amaravati",
        "city": "Amaravati",
        "state": "Andhra Pradesh",
        "country": "India",
        "language": "te",
    }

    data.update(overrides)

    return repository.create(
        employer_id=employer_id,
        request=JobCreateRequest(**data),
    )


def make_public(repository, job):

    repository.update_moderation(
        job,
        {
            "moderation_status": "approved",
        },
    )

    return repository.update_lifecycle(
        job,
        {
            "status": "open",

            "published_at": (
                datetime.now(timezone.utc)
                - timedelta(minutes=1)
            ),
        },
    )


@pytest.fixture
def job(
    repository,
    employer_id,
    prefix,
):

    return make_job(
        repository,
        employer_id,
        prefix,
    )


@pytest.fixture
def public_job(repository, job):

    return make_public(
        repository,
        job,
    )


# ========================================
# Creation and retrieval
# 6 test cases
# ========================================


# Test 1

def test_create_job(job, employer_id):

    assert job.id > 0

    assert job.employer_id == employer_id

    assert job.wage_amount == Decimal("600.00")

    assert job.workers_required == 10

    assert job.created_at is not None

    assert job.updated_at is not None


# Test 2

def test_new_job_is_draft(job):

    assert job.status == "draft"

    assert job.moderation_status == "pending"

    assert job.published_at is None

    assert job.risk_score is None

    assert job.risk_reason is None


# Test 3

def test_get_job_by_id(repository, job):

    result = repository.get_by_id(job.id)

    assert result is not None

    assert result.id == job.id


# Test 4

def test_get_missing_job(repository):

    assert repository.get_by_id(-1) is None


# Test 5

def test_get_job_for_update(repository, job):

    result = repository.get_by_id(
        job.id,
        for_update=True,
    )

    assert result is not None

    assert result.id == job.id


# Test 6

def test_job_expiration_utc_storage(
    repository,
    employer_id,
    prefix,
):

    local_timezone = timezone(
        timedelta(hours=5, minutes=30)
    )

    expiration = (
        datetime.now(local_timezone)
        + timedelta(days=2)
    ).replace(microsecond=0)

    result = make_job(
        repository,
        employer_id,
        prefix,
        expires_at=expiration,
    )

    expected = expiration.astimezone(
        timezone.utc
    ).replace(tzinfo=None)

    assert result.expires_at == expected

    assert result.expires_at.tzinfo is None


# ========================================
# Employer ownership
# 5 test cases
# ========================================


# Test 7

def test_get_employer_owned_job(
    repository,
    employer_id,
    job,
):

    result = repository.get_by_employer(
        employer_id,
        job.id,
        for_update=True,
    )

    assert result is not None

    assert result.id == job.id


# Test 8

def test_other_employer_job_isolation(
    db,
    repository,
    job,
):

    other_id = create_employer(db)

    assert repository.get_by_employer(
        other_id,
        job.id,
    ) is None


# Test 9

def test_list_employer_jobs(
    db,
    repository,
    employer_id,
    prefix,
    job,
):

    other_id = create_employer(db)

    make_job(
        repository,
        other_id,
        prefix,
    )

    jobs, total = repository.list_by_employer(
        employer_id
    )

    assert total == 1

    assert len(jobs) == 1

    assert jobs[0].id == job.id


# Test 10

def test_count_employer_jobs(
    repository,
    employer_id,
    prefix,
    job,
):

    make_job(
        repository,
        employer_id,
        prefix,
    )

    assert repository.count_by_employer(
        employer_id
    ) == 2


# Test 11

def test_filter_employer_jobs(
    repository,
    employer_id,
    prefix,
    job,
):

    another = make_job(
        repository,
        employer_id,
        prefix,
    )

    make_public(repository, another)

    jobs, total = repository.list_by_employer(
        employer_id,
        status="open",
        moderation_status="approved",
    )

    assert total == 1

    assert jobs[0].id == another.id


# ========================================
# Content updates
# 5 test cases
# ========================================


# Test 12

def test_update_job_title(
    repository,
    job,
):

    result = repository.update(
        job,
        JobUpdateRequest(
            title="Updated Harvesting Job",
        ),
    )

    assert result.title == (
        "Updated Harvesting Job"
    )

    assert result.wage_amount == (
        Decimal("600.00")
    )


# Test 13

def test_update_job_wage(
    repository,
    job,
):

    result = repository.update(
        job,
        JobUpdateRequest(
            wage_amount="750.00",
        ),
    )

    assert result.wage_amount == (
        Decimal("750.00")
    )


# Test 14

def test_clear_optional_job_fields(
    repository,
    job,
):

    result = repository.update(
        job,
        JobUpdateRequest(
            category=None,
            required_skills=None,
        ),
    )

    assert result.category is None

    assert result.required_skills is None


# Test 15

def test_update_and_clear_coordinates(
    repository,
    job,
):

    updated = repository.update(
        job,
        JobUpdateRequest(
            latitude="16.506200",
            longitude="80.648000",
        ),
    )

    assert updated.latitude == (
        Decimal("16.506200")
    )

    assert updated.longitude == (
        Decimal("80.648000")
    )

    cleared = repository.update(
        job,
        JobUpdateRequest(
            latitude=None,
            longitude=None,
        ),
    )

    assert cleared.latitude is None

    assert cleared.longitude is None


# Test 16

def test_empty_job_update(
    repository,
    job,
):

    original = JobResponse.model_validate(job)

    updated = repository.update(
        job,
        JobUpdateRequest(),
    )

    assert JobResponse.model_validate(
        updated
    ) == original


# ========================================
# Public visibility
# 11 test cases
# ========================================


# Test 17

def test_public_job_visible(
    repository,
    public_job,
):

    result = repository.get_public_job(
        public_job.id
    )

    assert result is not None

    assert result.id == public_job.id


# Tests 18-21

@pytest.mark.parametrize(
    "status",
    [
        "draft",
        "closed",
        "cancelled",
        "filled",
    ],
)
def test_non_open_jobs_hidden(
    repository,
    public_job,
    prefix,
    status,
):

    repository.update_lifecycle(
        public_job,
        {"status": status},
    )

    assert repository.get_public_job(
        public_job.id
    ) is None

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(search=prefix)
    )

    assert jobs == []

    assert total == 0


# Tests 22-24

@pytest.mark.parametrize(
    "moderation_status",
    [
        "pending",
        "flagged",
        "rejected",
    ],
)
def test_unapproved_jobs_hidden(
    repository,
    public_job,
    prefix,
    moderation_status,
):

    repository.update_moderation(
        public_job,
        {
            "moderation_status": moderation_status,
        },
    )

    assert repository.get_public_job(
        public_job.id
    ) is None

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(search=prefix)
    )

    assert total == 0

    assert jobs == []


# Test 25

def test_expired_job_hidden(
    repository,
    public_job,
    prefix,
):

    repository.update_lifecycle(
        public_job,
        {
            "expires_at": (
                datetime.now(timezone.utc)
                - timedelta(minutes=1)
            ),
        },
    )

    assert repository.get_public_job(
        public_job.id
    ) is None

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(search=prefix)
    )

    assert total == 0

    assert jobs == []


# Test 26

def test_unpublished_job_hidden(
    repository,
    public_job,
    prefix,
):

    repository.update_lifecycle(
        public_job,
        {"published_at": None},
    )

    assert repository.get_public_job(
        public_job.id
    ) is None

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(search=prefix)
    )

    assert total == 0

    assert jobs == []


# Test 27

def test_inactive_employer_jobs_hidden(
    db,
    repository,
    employer_id,
    public_job,
    prefix,
):

    employer = UserRepository(db).get_by_id(
        employer_id
    )

    employer.is_active = False

    db.flush()

    assert repository.get_public_job(
        public_job.id
    ) is None

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(search=prefix)
    )

    assert total == 0

    assert jobs == []


# ========================================
# Public search and filtering
# 8 test cases
# ========================================


# Test 28

def test_public_keyword_search(
    repository,
    public_job,
    prefix,
):

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(
            search=prefix.upper()
        )
    )

    assert total == 1

    assert jobs[0].id == public_job.id


# Test 29

def test_search_description(
    repository,
    employer_id,
    prefix,
):

    job = make_job(
        repository,
        employer_id,
        prefix,
        title="Farm Worker Required",
        description=(
            f"{prefix} seasonal harvesting work"
        ),
    )

    make_public(repository, job)

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(search=prefix)
    )

    assert total == 1

    assert jobs[0].id == job.id


# Test 30

def test_filter_category(
    repository,
    employer_id,
    public_job,
    prefix,
):

    construction = make_job(
        repository,
        employer_id,
        prefix,
        category="Construction",
    )

    make_public(
        repository,
        construction,
    )

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(
            search=prefix,
            category="agriculture",
        )
    )

    assert total == 1

    assert jobs[0].id == public_job.id


# Test 31

def test_filter_location(
    repository,
    public_job,
    prefix,
):

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(
            search=prefix,
            city="amaravati",
            state="andhra pradesh",
        )
    )

    assert total == 1

    assert jobs[0].id == public_job.id

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(
            search=prefix,
            city="Hyderabad",
        )
    )

    assert total == 0

    assert jobs == []


# Test 32

def test_filter_wage_range(
    repository,
    public_job,
    employer_id,
    prefix,
):

    expensive = make_job(
        repository,
        employer_id,
        prefix,
        wage_amount="1000.00",
    )

    make_public(repository, expensive)

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(
            search=prefix,
            wage_type="daily",
            min_wage="500.00",
            max_wage="700.00",
        )
    )

    assert total == 1

    assert jobs[0].id == public_job.id


# Test 33

def test_filter_wage_type(
    repository,
    public_job,
    employer_id,
    prefix,
):

    hourly = make_job(
        repository,
        employer_id,
        prefix,
        wage_type="hourly",
        wage_amount="100.00",
    )

    make_public(repository, hourly)

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(
            search=prefix,
            wage_type="hourly",
        )
    )

    assert total == 1

    assert jobs[0].id == hourly.id


# Test 34

def test_filter_experience_and_language(
    repository,
    public_job,
    prefix,
):

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(
            search=prefix,
            max_experience_required="2.00",
            language="te",
        )
    )

    assert total == 1

    assert jobs[0].id == public_job.id

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(
            search=prefix,
            max_experience_required="1.00",
        )
    )

    assert total == 0


# Test 35

def test_wage_sorting(
    repository,
    employer_id,
    prefix,
):

    for wage in [
        "600.00",
        "900.00",
        "500.00",
    ]:

        job = make_job(
            repository,
            employer_id,
            prefix,
            wage_amount=wage,
        )

        make_public(repository, job)

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(
            search=prefix,
            wage_type="daily",
            sort_by="wage_high",
        )
    )

    assert total == 3

    assert [
        job.wage_amount
        for job in jobs
    ] == [
        Decimal("900.00"),
        Decimal("600.00"),
        Decimal("500.00"),
    ]

    jobs, total = repository.list_public_jobs(
        JobSearchRequest(
            search=prefix,
            wage_type="daily",
            sort_by="wage_low",
        )
    )

    assert [
        job.wage_amount
        for job in jobs
    ] == [
        Decimal("500.00"),
        Decimal("600.00"),
        Decimal("900.00"),
    ]


# ========================================
# Pagination, lifecycle and integrity
# 5 test cases
# ========================================


# Test 36

def test_public_and_employer_pagination(
    repository,
    employer_id,
    prefix,
):

    for index in range(5):

        job = make_job(
            repository,
            employer_id,
            prefix,
            title=f"{prefix} Job {index}",
        )

        make_public(repository, job)

    first_page, first_total = (
        repository.list_public_jobs(
            JobSearchRequest(
                search=prefix,
                page=1,
                page_size=2,
            )
        )
    )

    second_page, second_total = (
        repository.list_public_jobs(
            JobSearchRequest(
                search=prefix,
                page=2,
                page_size=2,
            )
        )
    )

    assert first_total == 5

    assert second_total == 5

    assert len(first_page) == 2

    assert len(second_page) == 2

    assert {
        job.id for job in first_page
    }.isdisjoint({
        job.id for job in second_page
    })

    employer_jobs, employer_total = (
        repository.list_by_employer(
            employer_id,
            page=3,
            page_size=2,
        )
    )

    assert employer_total == 5

    assert len(employer_jobs) == 1


# Test 37

def test_internal_field_allowlist(
    repository,
    job,
):

    original_employer = job.employer_id

    with pytest.raises(ValueError):

        repository.update_lifecycle(
            job,
            {
                "status": "open",
                "employer_id": 999,
            },
        )

    assert job.status == "draft"

    assert job.employer_id == original_employer

    with pytest.raises(ValueError):

        repository.update_moderation(
            job,
            {
                "title": "Unauthorized Update",
            },
        )


# Test 38

def test_job_moderation_and_serialization(
    repository,
    public_job,
):

    repository.update_moderation(
        public_job,
        {
            "risk_score": Decimal("0.05000"),
            "risk_reason": "Screening result",
        },
    )

    internal = JobResponse.model_validate(
        public_job
    )

    public = JobPublicResponse.model_validate(
        public_job
    )

    assert internal.risk_score == (
        Decimal("0.05000")
    )

    assert internal.risk_reason == (
        "Screening result"
    )

    assert "risk_score" not in (
        public.model_dump()
    )

    assert "risk_reason" not in (
        public.model_dump()
    )


# Test 39

def test_invalid_employer_foreign_key(
    db,
    repository,
    prefix,
):

    with pytest.raises(IntegrityError) as error:

        make_job(
            repository,
            -1,
            prefix,
        )

    assert error.value.orig.args[0] == 1452

    db.rollback()


# Test 40

def test_job_transaction_rollback(
    db,
    repository,
    job,
):

    job_id = job.id

    original_wage = job.wage_amount

    # Preserve the initial record inside
    # the outer test transaction.

    db.commit()

    stored = repository.get_by_id(job_id)

    repository.update(
        stored,
        JobUpdateRequest(
            wage_amount="1500.00",
        ),
    )

    db.rollback()

    restored = repository.get_by_id(
        job_id
    )

    assert restored is not None

    assert restored.wage_amount == original_wage

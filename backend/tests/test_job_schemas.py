
from datetime import (
    datetime,
    timedelta,
    timezone,
)

from decimal import Decimal

import pytest

from pydantic import ValidationError

from app.models.job import Job

from app.schemas import (
    JobCreateRequest,
    JobUpdateRequest,
    JobPublicResponse,
    JobResponse,
    JobListResponse,
    EmployerJobListResponse,
    JobSearchRequest,
    JobPublishRequest,
    JobStatusUpdateRequest,
    JobModerationRequest,
)


# ========================================
# Fixtures
# ========================================

@pytest.fixture
def valid_job():

    return {
        "title": "Paddy Harvesting Workers",
        "description": (
            "Experienced workers required "
            "for seasonal paddy harvesting."
        ),
        "wage_amount": "600.00",
        "wage_type": "daily",
        "location": "Amaravati",
    }


@pytest.fixture
def sample_job():

    now = datetime.now(
        timezone.utc
    ).replace(tzinfo=None)

    return Job(
        id=1,
        employer_id=10,
        title="Paddy Harvesting Workers",
        description=(
            "Experienced workers required "
            "for seasonal paddy harvesting."
        ),
        category="Agriculture",
        subcategory="Paddy Harvesting",
        wage_amount=Decimal("600.00"),
        wage_type="daily",
        currency="INR",
        workers_required=10,
        experience_required=Decimal("1.00"),
        required_skills="Paddy Harvesting",
        location="Amaravati",
        city="Amaravati",
        state="Andhra Pradesh",
        country="India",
        latitude=None,
        longitude=None,
        language="te",
        status="open",
        moderation_status="approved",
        risk_score=Decimal("0.05000"),
        risk_reason="Internal screening result",
        published_at=now,
        expires_at=None,
        created_at=now,
        updated_at=now,
    )


# ========================================
# Valid creation tests: 10 cases
# ========================================

def test_create_valid_job(valid_job):

    request = JobCreateRequest(
        **valid_job
    )

    assert request.title == (
        valid_job["title"]
    )

    assert request.wage_amount == (
        Decimal("600.00")
    )


def test_job_defaults(valid_job):

    request = JobCreateRequest(
        **valid_job
    )

    assert request.currency == "INR"

    assert request.workers_required == 1

    assert request.country == "India"

    assert request.language == "en"

    assert request.experience_required == (
        Decimal("0.00")
    )


def test_job_text_normalization(valid_job):

    request = JobCreateRequest(
        **{
            **valid_job,
            "title": "  Paddy   Harvesting  ",
            "location": "  Amaravati  ",
        }
    )

    assert request.title == "Paddy Harvesting"

    assert request.location == "Amaravati"


@pytest.mark.parametrize(
    "wage_type",
    ["hourly", "daily", "monthly"],
)
def test_supported_wage_types(
    valid_job,
    wage_type,
):

    request = JobCreateRequest(
        **{
            **valid_job,
            "wage_type": wage_type,
        }
    )

    assert request.wage_type == wage_type


def test_job_language_normalization(valid_job):

    request = JobCreateRequest(
        **valid_job,
        language=" TE ",
    )

    assert request.language == "te"


def test_job_coordinate_pair(valid_job):

    request = JobCreateRequest(
        **valid_job,
        latitude="16.506200",
        longitude="80.648000",
    )

    assert request.latitude == (
        Decimal("16.506200")
    )

    assert request.longitude == (
        Decimal("80.648000")
    )


def test_blank_optional_fields(valid_job):

    request = JobCreateRequest(
        **valid_job,
        category="   ",
        required_skills="   ",
    )

    assert request.category is None

    assert request.required_skills is None


def test_job_expiration_utc_conversion(
    valid_job,
):

    local_timezone = timezone(
        timedelta(
            hours=5,
            minutes=30,
        )
    )

    expires_at = (
        datetime.now(local_timezone)
        + timedelta(days=2)
    )

    request = JobCreateRequest(
        **valid_job,
        expires_at=expires_at,
    )

    assert request.expires_at.utcoffset() == (
        timedelta(0)
    )

    assert request.expires_at == expires_at


# ========================================
# Invalid creation tests: 28 cases
# ========================================

@pytest.mark.parametrize(
    "field, value",
    [
        ("title", "abc"),
        ("title", "x" * 256),
        ("description", "short"),
        ("description", "x" * 5001),
        ("wage_amount", 0),
        ("wage_amount", -100),
        ("wage_amount", "600.001"),
        ("wage_amount", "10000000000.00"),
        ("wage_amount", "NaN"),
        ("wage_amount", True),
        ("wage_type", "weekly"),
        ("currency", "USD"),
        ("workers_required", 0),
        ("workers_required", 10001),
        ("workers_required", 1.5),
        ("workers_required", True),
        ("experience_required", -1),
        ("experience_required", 81),
        ("experience_required", "2.555"),
        ("location", ""),
        ("location", "x" * 256),
        ("category", "x" * 101),
        ("subcategory", "x" * 151),
        ("required_skills", "x" * 2001),
        ("city", "x" * 101),
        ("state", "x" * 101),
        ("country", ""),
        ("language", "fr"),
    ],
)
def test_invalid_job_fields(
    valid_job,
    field,
    value,
):

    with pytest.raises(ValidationError):

        JobCreateRequest(
            **{
                **valid_job,
                field: value,
            }
        )


# ========================================
# Coordinates and expiration: 7 cases
# ========================================

@pytest.mark.parametrize(
    "coordinates",
    [
        {"latitude": 16.5},
        {"longitude": 80.6},
        {
            "latitude": 91,
            "longitude": 80,
        },
        {
            "latitude": 16,
            "longitude": 181,
        },
        {
            "latitude": None,
            "longitude": 80,
        },
    ],
)
def test_invalid_job_coordinates(
    valid_job,
    coordinates,
):

    with pytest.raises(ValidationError):

        JobCreateRequest(
            **valid_job,
            **coordinates,
        )


def test_past_expiration_rejected(valid_job):

    expires_at = (
        datetime.now(timezone.utc)
        - timedelta(days=1)
    )

    with pytest.raises(ValidationError):

        JobCreateRequest(
            **valid_job,
            expires_at=expires_at,
        )


def test_naive_expiration_rejected(valid_job):

    expires_at = (
        datetime.now()
        + timedelta(days=1)
    )

    with pytest.raises(ValidationError):

        JobCreateRequest(
            **valid_job,
            expires_at=expires_at,
        )


# ========================================
# Security tests: 7 cases
# ========================================

@pytest.mark.parametrize(
    "extra_fields",
    [
        {"id": 100},
        {"employer_id": 500},
        {"status": "open"},
        {"moderation_status": "approved"},
        {"risk_score": 0},
        {"risk_reason": "Trusted"},
        {
            "published_at": (
                "2030-01-01T00:00:00Z"
            ),
        },
    ],
)
def test_internal_job_fields_rejected(
    valid_job,
    extra_fields,
):

    with pytest.raises(ValidationError):

        JobCreateRequest(
            **valid_job,
            **extra_fields,
        )

    with pytest.raises(ValidationError):

        JobUpdateRequest(
            **extra_fields
        )


# ========================================
# Partial update tests: 12 cases
# ========================================

def test_partial_job_update():

    request = JobUpdateRequest(
        wage_amount="750.00"
    )

    assert request.model_dump(
        exclude_unset=True
    ) == {
        "wage_amount": Decimal("750.00")
    }


def test_empty_job_update():

    request = JobUpdateRequest()

    assert request.model_dump(
        exclude_unset=True
    ) == {}


def test_clear_optional_job_fields():

    request = JobUpdateRequest(
        category=None,
        city=None,
        required_skills=None,
    )

    assert request.model_dump(
        exclude_unset=True
    ) == {
        "category": None,
        "city": None,
        "required_skills": None,
    }


def test_clear_job_coordinates():

    request = JobUpdateRequest(
        latitude=None,
        longitude=None,
    )

    assert request.model_dump(
        exclude_unset=True
    ) == {
        "latitude": None,
        "longitude": None,
    }


@pytest.mark.parametrize(
    "field",
    [
        "title",
        "description",
        "wage_amount",
        "wage_type",
        "workers_required",
        "location",
        "country",
        "language",
    ],
)
def test_required_job_field_null_rejected(
    field,
):

    with pytest.raises(ValidationError):

        JobUpdateRequest(
            **{field: None}
        )


# ========================================
# Search tests: 8 cases
# ========================================

def test_default_job_search():

    request = JobSearchRequest()

    assert request.page == 1

    assert request.page_size == 20

    assert request.sort_by == "newest"


def test_job_search_filters():

    request = JobSearchRequest(
        search="  Paddy   Harvesting  ",
        category="Agriculture",
        wage_type="daily",
        min_wage="500.00",
        max_wage="1000.00",
        sort_by="wage_high",
    )

    assert request.search == (
        "Paddy Harvesting"
    )

    assert request.min_wage == (
        Decimal("500.00")
    )


@pytest.mark.parametrize(
    "filters",
    [
        {"page": 0},
        {"page_size": 101},
        {
            "wage_type": "daily",
            "min_wage": 1000,
            "max_wage": 500,
        },
        {"min_wage": 500},
        {"sort_by": "wage_high"},
        {"max_experience_required": -1},
    ],
)
def test_invalid_search_filters(
    filters,
):

    with pytest.raises(ValidationError):

        JobSearchRequest(
            **filters
        )


# ========================================
# Publication and moderation: 5 cases
# ========================================

def test_job_publish_request():

    request = JobPublishRequest(
        expires_at=(
            datetime.now(timezone.utc)
            + timedelta(days=7)
        ),
    )

    assert request.expires_at is not None


def test_job_status_transition_request():

    request = JobStatusUpdateRequest(
        status="closed"
    )

    assert request.status == "closed"

    with pytest.raises(ValidationError):

        JobStatusUpdateRequest(
            status="open"
        )


def test_job_moderation_approval():

    request = JobModerationRequest(
        moderation_status="approved"
    )

    assert request.moderation_status == (
        "approved"
    )


@pytest.mark.parametrize(
    "moderation_status",
    ["flagged", "rejected"],
)
def test_moderation_requires_reason(
    moderation_status,
):

    with pytest.raises(ValidationError):

        JobModerationRequest(
            moderation_status=(
                moderation_status
            ),
        )

    request = JobModerationRequest(
        moderation_status=moderation_status,
        reason="Requires further review",
    )

    assert request.reason == (
        "Requires further review"
    )


# ========================================
# Response serialization: 3 cases
# ========================================

def test_public_job_response(sample_job):

    response = (
        JobPublicResponse.model_validate(
            sample_job
        )
    )

    result = response.model_dump()

    assert result["id"] == 1

    assert result["wage_amount"] == (
        Decimal("600.00")
    )

    assert "risk_score" not in result

    assert "risk_reason" not in result

    assert "moderation_status" not in result


def test_management_job_response(sample_job):

    response = JobResponse.model_validate(
        sample_job
    )

    assert response.moderation_status == (
        "approved"
    )

    assert response.risk_score == (
        Decimal("0.05000")
    )


def test_paginated_job_responses(sample_job):

    public_job = (
        JobPublicResponse.model_validate(
            sample_job
        )
    )

    management_job = (
        JobResponse.model_validate(
            sample_job
        )
    )

    public_response = JobListResponse(
        items=[public_job],
        total=1,
        page=1,
        page_size=20,
    )

    employer_response = EmployerJobListResponse(
        items=[management_job],
        total=1,
        page=1,
        page_size=20,
    )

    assert public_response.total == 1

    assert employer_response.total == 1

    assert len(public_response.items) == 1

    assert (
        "risk_score"
        not in public_response.model_dump()[
            "items"
        ][0]
    )

    assert (
        "risk_score"
        in employer_response.model_dump()[
            "items"
        ][0]
    )


from datetime import (
    datetime,
    timedelta,
    timezone,
)

from decimal import Decimal

from itertools import product

import pytest

from app.models.job import Job

from app.schemas import (
    JobPublishRequest,
    JobStatusUpdateRequest,
    JobUpdateRequest,
)

from app.services.job_lifecycle import (
    JobLifecycle,
    JobEditPlan,
)

from app.services.exceptions import (
    JobInactiveEmployerError,
    JobInvalidTransitionError,
    JobNotApprovedError,
    JobExpiredError,
    JobNotEditableError,
    JobNotAvailableError,
    JobPublicationError,
)


# ========================================
# Fixtures
# ========================================

@pytest.fixture
def now():

    return datetime.now(
        timezone.utc
    ).replace(microsecond=0)


@pytest.fixture
def job(now):

    return Job(
        id=1,

        employer_id=10,

        title="Paddy Harvesting Workers",

        description=(
            "Experienced workers required "
            "for seasonal agricultural work."
        ),

        category="Agriculture",

        subcategory="Paddy Harvesting",

        wage_amount=Decimal("600.00"),

        wage_type="daily",

        currency="INR",

        workers_required=10,

        experience_required=Decimal("2.00"),

        required_skills="Paddy Harvesting",

        location="Amaravati",

        city="Amaravati",

        state="Andhra Pradesh",

        country="India",

        latitude=None,

        longitude=None,

        language="te",

        status="draft",

        moderation_status="pending",

        risk_score=None,

        risk_reason=None,

        published_at=None,

        expires_at=(
            now + timedelta(days=7)
        ).replace(tzinfo=None),
    )


@pytest.fixture
def open_job(job, now):

    job.status = "open"

    job.moderation_status = "approved"

    job.published_at = (
        now - timedelta(hours=1)
    ).replace(tzinfo=None)

    job.risk_score = Decimal("0.05000")

    job.risk_reason = "Screening completed"

    return job


# ========================================
# Status transition matrix
# 25 test cases
# ========================================

STATUSES = (
    "draft",
    "open",
    "closed",
    "cancelled",
    "filled",
)


EXPECTED_TRANSITIONS = {
    ("draft", "open"),
    ("draft", "cancelled"),
    ("open", "closed"),
    ("open", "cancelled"),
    ("open", "filled"),
}


@pytest.mark.parametrize(
    "current, target",
    list(product(STATUSES, STATUSES)),
)
def test_status_transition_matrix(
    current,
    target,
):

    if (current, target) in (
        EXPECTED_TRANSITIONS
    ):

        JobLifecycle.validate_transition(
            current,
            target,
        )

    else:

        with pytest.raises(
            JobInvalidTransitionError
        ):

            JobLifecycle.validate_transition(
                current,
                target,
            )


# ========================================
# Public eligibility
# 10 test cases
# ========================================

def test_open_approved_job_available(
    open_job,
    now,
):

    assert JobLifecycle.is_publicly_available(
        open_job,

        employer_is_active=True,

        now=now,
    )


def test_draft_job_unavailable(
    job,
    now,
):

    assert not JobLifecycle.is_publicly_available(
        job,

        employer_is_active=True,

        now=now,
    )


@pytest.mark.parametrize(
    "moderation_status",
    [
        "pending",
        "flagged",
        "rejected",
    ],
)
def test_unapproved_job_unavailable(
    open_job,
    now,
    moderation_status,
):

    open_job.moderation_status = (
        moderation_status
    )

    assert not JobLifecycle.is_publicly_available(
        open_job,

        employer_is_active=True,

        now=now,
    )


def test_inactive_employer_unavailable(
    open_job,
    now,
):

    assert not JobLifecycle.is_publicly_available(
        open_job,

        employer_is_active=False,

        now=now,
    )


def test_expired_job_unavailable(
    open_job,
    now,
):

    open_job.expires_at = (
        now - timedelta(seconds=1)
    ).replace(tzinfo=None)

    assert JobLifecycle.is_expired(
        open_job,
        now=now,
    )

    assert not JobLifecycle.is_publicly_available(
        open_job,

        employer_is_active=True,

        now=now,
    )


def test_exact_expiration_boundary(
    open_job,
    now,
):

    open_job.expires_at = now.replace(
        tzinfo=None
    )

    assert JobLifecycle.is_expired(
        open_job,
        now=now,
    )

    with pytest.raises(
        JobNotAvailableError
    ):

        JobLifecycle.ensure_accepting_applications(
            open_job,

            employer_is_active=True,

            now=now,
        )


def test_unpublished_job_unavailable(
    open_job,
    now,
):

    open_job.published_at = None

    assert not JobLifecycle.is_publicly_available(
        open_job,

        employer_is_active=True,

        now=now,
    )


def test_future_publication_unavailable(
    open_job,
    now,
):

    open_job.published_at = (
        now + timedelta(days=1)
    ).replace(tzinfo=None)

    assert not JobLifecycle.is_publicly_available(
        open_job,

        employer_is_active=True,

        now=now,
    )


# ========================================
# Publication
# 9 test cases
# ========================================

def test_publish_approved_draft(
    job,
    now,
):

    job.moderation_status = "approved"

    updates = JobLifecycle.prepare_publication(
        job,

        JobPublishRequest(),

        employer_is_active=True,

        now=now,
    )

    assert updates["status"] == "open"

    assert updates["published_at"] == now

    assert updates["expires_at"] == (
        now + timedelta(days=7)
    )

    # Lifecycle planning must not mutate
    # the original database model.

    assert job.status == "draft"

    assert job.published_at is None


@pytest.mark.parametrize(
    "moderation_status",
    [
        "pending",
        "flagged",
        "rejected",
    ],
)
def test_publish_unapproved_job_rejected(
    job,
    now,
    moderation_status,
):

    job.moderation_status = moderation_status

    with pytest.raises(
        JobNotApprovedError
    ):

        JobLifecycle.prepare_publication(
            job,

            JobPublishRequest(),

            employer_is_active=True,

            now=now,
        )


def test_inactive_employer_cannot_publish(
    job,
    now,
):

    job.moderation_status = "approved"

    with pytest.raises(
        JobInactiveEmployerError
    ):

        JobLifecycle.prepare_publication(
            job,

            JobPublishRequest(),

            employer_is_active=False,

            now=now,
        )


def test_publish_expired_draft_rejected(
    job,
    now,
):

    job.moderation_status = "approved"

    job.expires_at = (
        now - timedelta(days=1)
    ).replace(tzinfo=None)

    with pytest.raises(JobExpiredError):

        JobLifecycle.prepare_publication(
            job,

            JobPublishRequest(),

            employer_is_active=True,

            now=now,
        )


def test_publish_with_new_expiration(
    job,
    now,
):

    job.moderation_status = "approved"

    expiration = now + timedelta(days=14)

    updates = JobLifecycle.prepare_publication(
        job,

        JobPublishRequest(
            expires_at=expiration
        ),

        employer_is_active=True,

        now=now,
    )

    assert updates["expires_at"] == expiration


def test_publish_with_no_expiration(
    job,
    now,
):

    job.moderation_status = "approved"

    updates = JobLifecycle.prepare_publication(
        job,

        JobPublishRequest(
            expires_at=None
        ),

        employer_is_active=True,

        now=now,
    )

    assert updates["expires_at"] is None


def test_already_open_job_cannot_publish_again(
    open_job,
    now,
):

    with pytest.raises(
        JobInvalidTransitionError
    ):

        JobLifecycle.prepare_publication(
            open_job,

            JobPublishRequest(),

            employer_is_active=True,

            now=now,
        )


# ========================================
# Content editing
# 10 test cases
# ========================================

def test_empty_edit_does_not_reset_moderation(
    open_job,
    now,
):

    plan = JobLifecycle.prepare_content_edit(
        open_job,

        JobUpdateRequest(),

        employer_is_active=True,

        now=now,
    )

    assert isinstance(plan, JobEditPlan)

    assert not plan.has_changes

    assert not plan.requires_remoderation


def test_same_wage_does_not_reset_moderation(
    open_job,
    now,
):

    plan = JobLifecycle.prepare_content_edit(
        open_job,

        JobUpdateRequest(
            wage_amount="600.00",
        ),

        employer_is_active=True,

        now=now,
    )

    assert not plan.has_changes

    assert plan.moderation_updates == {}


def test_edit_draft_job(
    job,
    now,
):

    plan = JobLifecycle.prepare_content_edit(
        job,

        JobUpdateRequest(
            title="Updated Harvesting Workers",
        ),

        employer_is_active=True,

        now=now,
    )

    assert plan.content_updates == {
        "title": "Updated Harvesting Workers",
    }

    assert plan.lifecycle_updates == {}

    assert plan.requires_remoderation

    assert plan.moderation_updates[
        "moderation_status"
    ] == "pending"


def test_edit_open_job_returns_to_draft(
    open_job,
    now,
):

    plan = JobLifecycle.prepare_content_edit(
        open_job,

        JobUpdateRequest(
            wage_amount="750.00",
        ),

        employer_is_active=True,

        now=now,
    )

    assert plan.content_updates == {
        "wage_amount": Decimal("750.00"),
    }

    assert plan.lifecycle_updates == {
        "status": "draft",
        "published_at": None,
    }

    assert plan.requires_remoderation

    # Verify that the planning function
    # does not mutate the original job.

    assert open_job.status == "open"

    assert open_job.wage_amount == (
        Decimal("600.00")
    )


def test_content_edit_clears_old_risk_result(
    open_job,
    now,
):

    plan = JobLifecycle.prepare_content_edit(
        open_job,

        JobUpdateRequest(
            description=(
                "Updated agricultural work "
                "description for applicants."
            )
        ),

        employer_is_active=True,

        now=now,
    )

    assert plan.moderation_updates == {
        "moderation_status": "pending",

        "risk_score": None,

        "risk_reason": None,
    }

    assert open_job.risk_score == (
        Decimal("0.05000")
    )


@pytest.mark.parametrize(
    "status",
    [
        "closed",
        "cancelled",
        "filled",
    ],
)
def test_terminal_jobs_cannot_be_edited(
    job,
    now,
    status,
):

    job.status = status

    with pytest.raises(JobNotEditableError):

        JobLifecycle.prepare_content_edit(
            job,

            JobUpdateRequest(
                wage_amount="900.00"
            ),

            employer_is_active=True,

            now=now,
        )


def test_inactive_employer_cannot_edit(
    job,
    now,
):

    with pytest.raises(
        JobInactiveEmployerError
    ):

        JobLifecycle.prepare_content_edit(
            job,

            JobUpdateRequest(
                title="Updated Farm Workers"
            ),

            employer_is_active=False,

            now=now,
        )


def test_edit_expiration_utc_normalization(
    job,
    now,
):

    local_timezone = timezone(
        timedelta(
            hours=5,
            minutes=30,
        )
    )

    expiration = (
        now + timedelta(days=10)
    ).astimezone(local_timezone)

    plan = JobLifecycle.prepare_content_edit(
        job,

        JobUpdateRequest(
            expires_at=expiration,
        ),

        employer_is_active=True,

        now=now,
    )

    assert plan.content_updates[
        "expires_at"
    ] == now + timedelta(days=10)

    assert plan.content_updates[
        "expires_at"
    ].utcoffset() == timedelta(0)


# ========================================
# Status changes and moderation
# 6 test cases
# ========================================

@pytest.mark.parametrize(
    "target",
    [
        "closed",
        "cancelled",
        "filled",
    ],
)
def test_open_job_status_change(
    open_job,
    target,
):

    updates = JobLifecycle.prepare_status_change(
        open_job,

        JobStatusUpdateRequest(
            status=target
        ),

        employer_is_active=True,
    )

    assert updates == {
        "status": target,
    }

    assert open_job.status == "open"


def test_draft_job_cancellation(job):

    updates = JobLifecycle.prepare_status_change(
        job,

        JobStatusUpdateRequest(
            status="cancelled"
        ),

        employer_is_active=True,
    )

    assert updates == {
        "status": "cancelled",
    }


def test_flagged_open_job_returns_to_draft(
    open_job,
):

    updates = (
        JobLifecycle.prepare_moderation_lifecycle(
            open_job,

            "flagged",
        )
    )

    assert updates == {
        "status": "draft",

        "published_at": None,
    }


def test_moderation_approval_does_not_publish(
    job,
):

    updates = (
        JobLifecycle.prepare_moderation_lifecycle(
            job,

            "approved",
        )
    )

    assert updates == {}

    assert job.status == "draft"


from decimal import Decimal
from uuid import uuid4

import pytest

from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.database.connection import engine
from app.models import (
    User,
    Profile,
    Job,
    Application,
)


# ----------------------------------------
# Database fixture
# ----------------------------------------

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


# ----------------------------------------
# Helper functions
# ----------------------------------------

def create_user(db, name="Test User", email=None):

    user = User(
        full_name=name,
        email=email or f"{uuid4().hex}@example.com",
        password_hash="test-only-not-a-real-password-hash",
    )

    db.add(user)
    db.flush()

    return user


def create_job(db, employer_id, wage=Decimal("600.00")):

    job = Job(
        employer_id=employer_id,
        title="Paddy Harvesting Worker",
        description="Workers required for paddy harvesting.",
        category="Agriculture",
        wage_amount=wage,
        wage_type="daily",
        workers_required=5,
        location="Amaravati",
        city="Amaravati",
        state="Andhra Pradesh",
    )

    db.add(job)
    db.flush()

    return job


# ----------------------------------------
# Test 1: User insertion
# ----------------------------------------

def test_user_creation(db):

    user = create_user(db)

    assert user.id is not None

    stored_user = db.get(User, user.id)

    assert stored_user is not None
    assert stored_user.email == user.email
    assert stored_user.full_name == "Test User"


# ----------------------------------------
# Test 2: Profile relationship
# ----------------------------------------

def test_profile_creation(db):

    user = create_user(db)

    profile = Profile(
        user_id=user.id,
        city="Amaravati",
        state="Andhra Pradesh",
        experience_years=Decimal("2.50"),
    )

    db.add(profile)
    db.flush()

    assert profile.id is not None
    assert profile.user.id == user.id
    assert user.profile.id == profile.id
    assert profile.experience_years == Decimal("2.50")


# ----------------------------------------
# Test 3: Duplicate email
# ----------------------------------------

def test_duplicate_email_rejected(db):

    user = create_user(db)

    duplicate_user = User(
        full_name="Duplicate User",
        email=user.email,
        password_hash="test-only-hash",
    )

    db.add(duplicate_user)

    with pytest.raises(IntegrityError) as error:
        db.flush()

    assert error.value.orig.args[0] == 1062

    db.rollback()


# ----------------------------------------
# Test 4: Foreign key enforcement
# ----------------------------------------

def test_invalid_profile_user_rejected(db):

    profile = Profile(
        user_id=-1,
        city="Amaravati",
    )

    db.add(profile)

    with pytest.raises(IntegrityError) as error:
        db.flush()

    assert error.value.orig.args[0] == 1452

    db.rollback()


# ----------------------------------------
# Test 5: MySQL server default values
# ----------------------------------------

def test_user_default_values(db):

    email = f"{uuid4().hex}@example.com"

    # Core INSERT bypasses ORM object creation.
    # The table's server defaults are used
    # when no client-side defaults are supplied.
    connection = db.connection()

    connection.exec_driver_sql(
        """
        INSERT INTO users (
            full_name,
            email,
            password_hash
        )
        VALUES (%s, %s, %s)
        """,
        (
            "Default Test User",
            email,
            "test-only-hash",
        ),
    )

    user = db.scalar(
        select(User).where(User.email == email)
    )

    assert user is not None
    assert user.is_active is True
    assert user.is_admin is False
    assert user.is_email_verified is False
    assert user.created_at is not None
    assert user.updated_at is not None


# ----------------------------------------
# Test 6: Job creation
# ----------------------------------------

def test_job_creation(db):

    employer = create_user(db, name="Test Employer")

    job = create_job(db, employer.id)

    assert job.id is not None
    assert job.employer.id == employer.id
    assert job.title == "Paddy Harvesting Worker"
    assert job.wage_amount == Decimal("600.00")
    assert job.currency == "INR"
    assert job.status == "draft"
    assert job.moderation_status == "pending"


# ----------------------------------------
# Test 7: Invalid wage constraint
# ----------------------------------------

def test_negative_wage_rejected(db):

    employer = create_user(db)

    with pytest.raises(OperationalError) as error:
        create_job(
            db,
            employer.id,
            wage=Decimal("-100.00"),
        )

    assert error.value.orig.args[0] == 3819
    assert "ck_jobs_positive_wage" in str(error.value.orig)

    db.rollback()


# ----------------------------------------
# Test 8: Application creation
# ----------------------------------------

def test_application_creation(db):

    employer = create_user(db, name="Test Employer")
    worker = create_user(db, name="Test Worker")

    job = create_job(db, employer.id)

    application = Application(
        job_id=job.id,
        applicant_id=worker.id,
        cover_message="I am interested in this job.",
    )

    db.add(application)
    db.flush()

    assert application.id is not None
    assert application.job_id == job.id
    assert application.applicant_id == worker.id
    assert application.status == "pending"


# ----------------------------------------
# Test 9: Duplicate application
# ----------------------------------------

def test_duplicate_application_rejected(db):

    employer = create_user(db)
    worker = create_user(db)

    job = create_job(db, employer.id)

    first_application = Application(
        job_id=job.id,
        applicant_id=worker.id,
    )

    db.add(first_application)
    db.flush()

    duplicate_application = Application(
        job_id=job.id,
        applicant_id=worker.id,
    )

    db.add(duplicate_application)

    with pytest.raises(IntegrityError) as error:
        db.flush()

    assert error.value.orig.args[0] == 1062

    db.rollback()


# ----------------------------------------
# Test 10: Transaction rollback
# ----------------------------------------

def test_transaction_rollback(db):

    email = f"{uuid4().hex}@example.com"

    user = create_user(db, email=email)

    assert user.id is not None

    db.rollback()

    stored_user = db.scalar(
        select(User).where(User.email == email)
    )

    assert stored_user is None

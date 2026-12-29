
from sqlalchemy import inspect
from sqlalchemy.orm import configure_mappers

import app.models
from app.database.base import Base
from app.database.connection import engine


EXPECTED_TABLES = {
    "users",
    "profiles",
    "skills",
    "user_skills",
    "jobs",
    "applications",
    "saved_jobs",
    "interactions",
    "notifications",
    "refresh_tokens",
    "email_verifications",
    "password_resets",
    "job_embeddings",
    "indexing_tasks",
    "training_consents",
    "shown_lists",
    "shown_jobs",
    "job_snapshots",
}


def test_model_registration():
    assert set(Base.metadata.tables.keys()) == EXPECTED_TABLES


def test_model_relationships():
    configure_mappers()


def test_database_tables():
    inspector = inspect(engine)

    assert EXPECTED_TABLES.issubset(
        set(inspector.get_table_names())
    )


def test_alembic_version_table():
    assert inspect(engine).has_table("alembic_version")


def test_user_unique_constraints():
    constraints = inspect(engine).get_unique_constraints(
        "users"
    )

    columns = {
        tuple(item["column_names"])
        for item in constraints
    }

    assert ("email",) in columns
    assert ("phone",) in columns


def test_application_unique_constraint():
    constraints = inspect(engine).get_unique_constraints(
        "applications"
    )

    assert any(
        set(item["column_names"]) == {
            "job_id", "applicant_id"
        }
        for item in constraints
    )


def test_user_skill_primary_key():
    primary_key = inspect(engine).get_pk_constraint(
        "user_skills"
    )

    assert set(primary_key["constrained_columns"]) == {
        "user_id",
        "skill_id",
    }


def test_saved_job_primary_key():
    primary_key = inspect(engine).get_pk_constraint(
        "saved_jobs"
    )

    assert set(primary_key["constrained_columns"]) == {
        "user_id",
        "job_id",
    }


def test_job_employer_foreign_key():
    foreign_keys = inspect(engine).get_foreign_keys(
        "jobs"
    )

    assert any(
        item["constrained_columns"] == ["employer_id"]
        and item["referred_table"] == "users"
        and item["referred_columns"] == ["id"]
        for item in foreign_keys
    )


def test_profile_user_foreign_key():
    foreign_keys = inspect(engine).get_foreign_keys(
        "profiles"
    )

    assert any(
        item["constrained_columns"] == ["user_id"]
        and item["referred_table"] == "users"
        for item in foreign_keys
    )

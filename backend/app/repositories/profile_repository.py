
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.profile import Profile


class ProfileRepository:

    # Only these profile fields may be updated.

    UPDATABLE_FIELDS = frozenset({
        "bio",
        "location",
        "city",
        "state",
        "country",
        "latitude",
        "longitude",
        "preferred_language",
        "experience_years",
        "is_available_for_work",
        "profile_image_url",
    })

    def __init__(self, db: Session):

        self.db = db

    # ----------------------------------------
    # Get profile by ID
    # ----------------------------------------

    def get_by_id(
        self,
        profile_id: int,
        *,
        for_update: bool = False,
    ) -> Profile | None:

        statement = select(Profile).where(
            Profile.id == profile_id
        )

        if for_update:

            statement = (
                statement
                .with_for_update()
                .execution_options(
                    populate_existing=True
                )
            )

        return self.db.scalar(statement)

    # ----------------------------------------
    # Get profile by user ID
    # ----------------------------------------

    def get_by_user_id(
        self,
        user_id: int,
        *,
        for_update: bool = False,
    ) -> Profile | None:

        statement = select(Profile).where(
            Profile.user_id == user_id
        )

        if for_update:

            statement = (
                statement
                .with_for_update()
                .execution_options(
                    populate_existing=True
                )
            )

        return self.db.scalar(statement)

    # ----------------------------------------
    # Check whether profile exists
    # ----------------------------------------

    def exists_for_user(
        self,
        user_id: int,
    ) -> bool:

        statement = select(Profile.id).where(
            Profile.user_id == user_id
        )

        return (
            self.db.scalar(statement)
            is not None
        )

    # ----------------------------------------
    # Create profile
    # ----------------------------------------

    def create(
        self,
        user_id: int,
    ) -> Profile:

        profile = Profile(
            user_id=user_id,
        )

        self.db.add(profile)

        self.db.flush()

        self.db.refresh(profile)

        return profile

    # ----------------------------------------
    # Update profile
    # ----------------------------------------

    def update(
        self,
        profile: Profile,
        updates: dict[str, Any],
    ) -> Profile:

        invalid_fields = (
            set(updates)
            - self.UPDATABLE_FIELDS
        )

        if invalid_fields:

            raise ValueError(
                "Unsupported profile fields: "
                + ", ".join(
                    sorted(invalid_fields)
                )
            )

        if not updates:

            return profile

        for field, value in updates.items():

            setattr(
                profile,
                field,
                value,
            )

        self.db.flush()

        self.db.refresh(profile)

        return profile


from __future__ import annotations
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.profile import Profile


class UserRepository:

    def __init__(self, db: Session):

        self.db = db

    # ----------------------------------------
    # Retrieve user by ID
    # ----------------------------------------

    def get_by_id(
        self,
        user_id: int,
        *,
        for_update: bool = False,
    ) -> User | None:

        statement = select(User).where(
            User.id == user_id
        )

        if for_update:
            statement = statement.with_for_update()

        return self.db.scalar(statement)

    # ----------------------------------------
    # Retrieve user by email
    # ----------------------------------------

    def get_by_email(
        self,
        email: str,
    ) -> User | None:

        normalized_email = email.strip().lower()

        statement = select(User).where(
            User.email == normalized_email
        )

        return self.db.scalar(statement)

    # ----------------------------------------
    # Retrieve user by phone
    # ----------------------------------------

    def get_by_phone(
        self,
        phone: str,
    ) -> User | None:

        statement = select(User).where(
            User.phone == phone
        )

        return self.db.scalar(statement)

    # ----------------------------------------
    # Check duplicate email
    # ----------------------------------------

    def email_exists(
        self,
        email: str,
    ) -> bool:

        statement = select(User.id).where(
            User.email == email.strip().lower()
        )

        return self.db.scalar(statement) is not None

    # ----------------------------------------
    # Check duplicate phone
    # ----------------------------------------

    def phone_exists(
        self,
        phone: str,
    ) -> bool:

        statement = select(User.id).where(
            User.phone == phone
        )

        return self.db.scalar(statement) is not None

    # ----------------------------------------
    # Create user account
    # ----------------------------------------

    def create(
        self,
        *,
        full_name: str,
        email: str,
        password_hash: str,
        phone: str | None = None,
    ) -> User:

        user = User(
            full_name=full_name,
            email=email.strip().lower(),
            phone=phone,
            password_hash=password_hash,
            is_active=True,
            is_admin=False,
            is_email_verified=False,
        )

        self.db.add(user)

        self.db.flush()

        self.db.refresh(user)

        return user

    # ----------------------------------------
    # Create initial user profile
    # ----------------------------------------

    def create_profile(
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
    # Update password hash
    # ----------------------------------------

    def update_password_hash(
        self,
        user: User,
        password_hash: str,
    ) -> User:

        user.password_hash = password_hash

        self.db.flush()

        return user


    # ----------------------------------------
    # Update account information
    # ----------------------------------------

    def update_account(
        self,
        user: User,
        updates: dict[str, Any],
    ) -> User:

        allowed_fields = {
            "full_name",
            "phone",
        }

        invalid_fields = (
            set(updates)
            - allowed_fields
        )

        if invalid_fields:

            raise ValueError(
                "Unsupported account fields: "
                + ", ".join(
                    sorted(invalid_fields)
                )
            )

        if not updates:

            return user

        for field, value in updates.items():

            setattr(
                user,
                field,
                value,
            )

        self.db.flush()

        self.db.refresh(user)

        return user

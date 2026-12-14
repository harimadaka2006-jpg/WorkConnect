
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.skill import Skill
from app.models.user_skill import UserSkill


class UserSkillRepository:

    def __init__(self, db: Session):

        self.db = db

    # ----------------------------------------
    # Validate experience
    # ----------------------------------------

    @staticmethod
    def validate_experience(
        experience_years: Decimal,
    ) -> Decimal:

        if not isinstance(
            experience_years,
            Decimal,
        ):

            raise ValueError(
                "Experience must be a Decimal"
            )

        if not experience_years.is_finite():

            raise ValueError(
                "Experience must be finite"
            )

        if not (
            Decimal("0.00")
            <= experience_years
            <= Decimal("80.00")
        ):

            raise ValueError(
                "Experience must be between "
                "0 and 80 years"
            )

        normalized = experience_years.quantize(
            Decimal("0.01")
        )

        if normalized != experience_years:

            raise ValueError(
                "Experience cannot exceed "
                "two decimal places"
            )

        return normalized

    # ----------------------------------------
    # Retrieve a particular association
    # ----------------------------------------

    def get(
        self,
        user_id: int,
        skill_id: int,
        *,
        for_update: bool = False,
    ) -> UserSkill | None:

        statement = select(UserSkill).where(
            UserSkill.user_id == user_id,
            UserSkill.skill_id == skill_id,
        )

        if for_update:

            statement = (
                statement
                .with_for_update()
                .execution_options(
                    populate_existing=True
                )
            )

        else:

            statement = statement.options(
                joinedload(UserSkill.skill)
            )

        return self.db.scalar(statement)

    # ----------------------------------------
    # Check whether association exists
    # ----------------------------------------

    def exists(
        self,
        user_id: int,
        skill_id: int,
    ) -> bool:

        statement = select(
            UserSkill.skill_id
        ).where(
            UserSkill.user_id == user_id,
            UserSkill.skill_id == skill_id,
        )

        return (
            self.db.scalar(statement)
            is not None
        )

    # ----------------------------------------
    # Retrieve all skills belonging to a user
    # ----------------------------------------

    def list_by_user(
        self,
        user_id: int,
    ) -> list[UserSkill]:

        statement = (
            select(UserSkill)
            .join(UserSkill.skill)
            .options(
                joinedload(UserSkill.skill)
            )
            .where(
                UserSkill.user_id == user_id
            )
            .order_by(
                Skill.name.asc(),
                Skill.id.asc(),
            )
        )

        return list(
            self.db.scalars(statement).all()
        )

    # ----------------------------------------
    # Count skills belonging to a user
    # ----------------------------------------

    def count_by_user(
        self,
        user_id: int,
    ) -> int:

        statement = (
            select(func.count())
            .select_from(UserSkill)
            .where(
                UserSkill.user_id == user_id
            )
        )

        return self.db.scalar(statement) or 0

    # ----------------------------------------
    # Add skill to user
    # ----------------------------------------

    def create(
        self,
        *,
        user_id: int,
        skill_id: int,
        experience_years: Decimal = Decimal(
            "0.00"
        ),
    ) -> UserSkill:

        association = UserSkill(
            user_id=user_id,
            skill_id=skill_id,
            experience_years=(
                self.validate_experience(
                    experience_years
                )
            ),
        )

        self.db.add(association)

        self.db.flush()

        self.db.refresh(association)

        return association

    # ----------------------------------------
    # Update experience
    # ----------------------------------------

    def update_experience(
        self,
        association: UserSkill,
        experience_years: Decimal,
    ) -> UserSkill:

        association.experience_years = (
            self.validate_experience(
                experience_years
            )
        )

        self.db.flush()

        self.db.refresh(association)

        return association

    # ----------------------------------------
    # Remove association
    # ----------------------------------------

    def delete(
        self,
        association: UserSkill,
    ) -> None:

        self.db.delete(association)

        self.db.flush()

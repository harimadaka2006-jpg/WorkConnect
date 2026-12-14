
from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.skill import Skill
from app.models.user_skill import UserSkill


class SkillRepository:

    UPDATABLE_FIELDS = frozenset({
        "name",
        "category",
    })

    def __init__(self, db: Session):

        self.db = db

    # ----------------------------------------
    # Normalize skill name
    # ----------------------------------------

    @staticmethod
    def normalize_name(name: str) -> str:

        if not isinstance(name, str):

            raise ValueError(
                "Skill name must be a string"
            )

        normalized = " ".join(name.split())

        if not 2 <= len(normalized) <= 150:

            raise ValueError(
                "Skill name must contain "
                "between 2 and 150 characters"
            )

        return normalized

    # ----------------------------------------
    # Normalize category
    # ----------------------------------------

    @staticmethod
    def normalize_category(
        category: str,
    ) -> str:

        if not isinstance(category, str):

            raise ValueError(
                "Skill category is required"
            )

        normalized = " ".join(
            category.split()
        )

        if not 1 <= len(normalized) <= 100:

            raise ValueError(
                "Category must contain "
                "between 1 and 100 characters"
            )

        return normalized

    # ----------------------------------------
    # Retrieve skill by ID
    # ----------------------------------------

    def get_by_id(
        self,
        skill_id: int,
        *,
        for_update: bool = False,
    ) -> Skill | None:

        statement = select(Skill).where(
            Skill.id == skill_id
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
    # Retrieve skill by name
    # ----------------------------------------

    def get_by_name(
        self,
        name: str,
    ) -> Skill | None:

        normalized = self.normalize_name(name)

        statement = select(Skill).where(
            func.lower(Skill.name)
            == normalized.lower()
        )

        return self.db.scalar(statement)

    # ----------------------------------------
    # Check duplicate skill name
    # ----------------------------------------

    def name_exists(
        self,
        name: str,
        *,
        exclude_skill_id: int | None = None,
    ) -> bool:

        normalized = self.normalize_name(name)

        statement = select(Skill.id).where(
            func.lower(Skill.name)
            == normalized.lower()
        )

        if exclude_skill_id is not None:

            statement = statement.where(
                Skill.id != exclude_skill_id
            )

        return self.db.scalar(
            statement.limit(1)
        ) is not None

    # ----------------------------------------
    # Create standardized skill
    # ----------------------------------------

    def create(
        self,
        *,
        name: str,
        category: str,
    ) -> Skill:

        skill = Skill(
            name=self.normalize_name(name),
            category=self.normalize_category(
                category
            ),
        )

        self.db.add(skill)

        self.db.flush()

        self.db.refresh(skill)

        return skill

    # ----------------------------------------
    # Search, filter and paginate skills
    # ----------------------------------------

    def list_skills(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Skill], int]:

        if page < 1:

            raise ValueError(
                "Page must be at least 1"
            )

        if not 1 <= page_size <= 100:

            raise ValueError(
                "Page size must be "
                "between 1 and 100"
            )

        conditions = []

        if search is not None:

            search = search.strip()

            if search:

                conditions.append(
                    or_(
                        func.lower(
                            Skill.name
                        ).contains(
                            search.lower(),
                            autoescape=True,
                        ),
                        func.lower(
                            Skill.category
                        ).contains(
                            search.lower(),
                            autoescape=True,
                        ),
                    )
                )

        if category is not None:

            category = self.normalize_category(
                category
            )

            conditions.append(
                func.lower(Skill.category)
                == category.lower()
            )

        count_statement = (
            select(func.count())
            .select_from(Skill)
            .where(*conditions)
        )

        total = self.db.scalar(
            count_statement
        ) or 0

        offset = (page - 1) * page_size

        statement = (
            select(Skill)
            .where(*conditions)
            .order_by(
                Skill.name.asc(),
                Skill.id.asc(),
            )
            .offset(offset)
            .limit(page_size)
        )

        skills = list(
            self.db.scalars(statement).all()
        )

        return skills, total

    # ----------------------------------------
    # Retrieve distinct categories
    # ----------------------------------------

    def list_categories(self) -> list[str]:

        statement = (
            select(Skill.category)
            .where(
                Skill.category.is_not(None),
                Skill.category != "",
            )
            .distinct()
            .order_by(Skill.category.asc())
        )

        return list(
            self.db.scalars(statement).all()
        )

    # ----------------------------------------
    # Update skill information
    # ----------------------------------------

    def update(
        self,
        skill: Skill,
        updates: dict[str, Any],
    ) -> Skill:

        invalid_fields = (
            set(updates)
            - self.UPDATABLE_FIELDS
        )

        if invalid_fields:

            raise ValueError(
                "Unsupported skill fields: "
                + ", ".join(
                    sorted(invalid_fields)
                )
            )

        if not updates:

            return skill

        normalized_updates = dict(updates)

        if "name" in normalized_updates:

            normalized_updates["name"] = (
                self.normalize_name(
                    normalized_updates["name"]
                )
            )

        if "category" in normalized_updates:

            normalized_updates["category"] = (
                self.normalize_category(
                    normalized_updates["category"]
                )
            )

        for field, value in (
            normalized_updates.items()
        ):

            setattr(skill, field, value)

        self.db.flush()

        self.db.refresh(skill)

        return skill

    # ----------------------------------------
    # Count users associated with skill
    # ----------------------------------------

    def count_users(
        self,
        skill_id: int,
    ) -> int:

        statement = (
            select(func.count())
            .select_from(UserSkill)
            .where(
                UserSkill.skill_id == skill_id
            )
        )

        return self.db.scalar(statement) or 0

    # ----------------------------------------
    # Delete skill
    # ----------------------------------------

    def delete(
        self,
        skill: Skill,
    ) -> None:

        self.db.delete(skill)

        self.db.flush()

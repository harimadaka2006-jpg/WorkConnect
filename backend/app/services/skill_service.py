
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.skill import Skill
from app.models.user_skill import UserSkill

from app.repositories import (
    SkillRepository,
    UserSkillRepository,
)

from app.schemas import (
    SkillCreateRequest,
    SkillUpdateRequest,
    SkillResponse,
    SkillListResponse,
    UserSkillCreateRequest,
    UserSkillUpdateRequest,
    UserSkillResponse,
)

from app.services.exceptions import (
    SkillNotFoundError,
    DuplicateSkillError,
    SkillInUseError,
    SkillPermissionError,
    SkillUserNotFoundError,
    SkillInactiveAccountError,
    DuplicateUserSkillError,
    UserSkillNotFoundError,
)


class SkillService:

    def __init__(self, db: Session):

        self.db = db

        self.skills = SkillRepository(db)

        self.user_skills = UserSkillRepository(db)

    # ========================================
    # Internal validation helpers
    # ========================================

    def _require_active_user(
        self,
        user_id: int,
        *,
        for_update: bool = False,
    ) -> User:

        statement = (
            select(User)
            .where(User.id == user_id)
            .execution_options(
                populate_existing=True
            )
        )

        if for_update:
            statement = statement.with_for_update()

        user = self.db.scalar(statement)

        if user is None:

            raise SkillUserNotFoundError(
                "User account not found"
            )

        if not user.is_active:

            raise SkillInactiveAccountError(
                "User account is inactive"
            )

        return user

    def _require_admin(
        self,
        admin_id: int,
    ) -> User:

        user = self._require_active_user(
            admin_id,
            for_update=True,
        )

        if not user.is_admin:

            raise SkillPermissionError(
                "Administrator permission required"
            )

        return user

    def _require_skill(
        self,
        skill_id: int,
        *,
        for_update: bool = False,
    ) -> Skill:

        skill = self.skills.get_by_id(
            skill_id,
            for_update=for_update,
        )

        if skill is None:

            raise SkillNotFoundError(
                "Skill not found"
            )

        return skill

    def _require_user_skill(
        self,
        user_id: int,
        skill_id: int,
        *,
        for_update: bool = False,
    ) -> UserSkill:

        association = self.user_skills.get(
            user_id,
            skill_id,
            for_update=for_update,
        )

        if association is None:

            raise UserSkillNotFoundError(
                "Skill is not assigned to this user"
            )

        return association

    @staticmethod
    def _is_duplicate_key_error(
        error: IntegrityError,
    ) -> bool:

        arguments = getattr(
            error.orig,
            "args",
            (),
        )

        return bool(
            arguments
            and arguments[0] == 1062
        )

    # ========================================
    # Public skill catalogue operations
    # ========================================

    def get_skill(
        self,
        skill_id: int,
    ) -> SkillResponse:

        skill = self._require_skill(
            skill_id
        )

        return SkillResponse.model_validate(
            skill
        )

    def list_skills(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> SkillListResponse:

        skills, total = self.skills.list_skills(
            search=search,
            category=category,
            page=page,
            page_size=page_size,
        )

        return SkillListResponse(
            items=[
                SkillResponse.model_validate(skill)
                for skill in skills
            ],
            total=total,
            page=page,
            page_size=page_size,
        )

    def list_categories(self) -> list[str]:

        return self.skills.list_categories()

    # ========================================
    # Administrator operations
    # ========================================

    def create_skill(
        self,
        admin_id: int,
        request: SkillCreateRequest,
    ) -> SkillResponse:

        try:

            self._require_admin(admin_id)

            if self.skills.name_exists(
                request.name
            ):

                raise DuplicateSkillError(
                    "Skill name already exists"
                )

            skill = self.skills.create(
                name=request.name,
                category=request.category,
            )

            response = (
                SkillResponse.model_validate(skill)
            )

            self.db.commit()

            return response

        except IntegrityError as error:

            self.db.rollback()

            if self._is_duplicate_key_error(error):

                raise DuplicateSkillError(
                    "Skill name already exists"
                ) from error

            raise

        except Exception:

            self.db.rollback()

            raise

    def update_skill(
        self,
        admin_id: int,
        skill_id: int,
        request: SkillUpdateRequest,
    ) -> SkillResponse:

        try:

            self._require_admin(admin_id)

            skill = self._require_skill(
                skill_id,
                for_update=True,
            )

            updates = request.model_dump(
                exclude_unset=True
            )

            if "name" in updates:

                if self.skills.name_exists(
                    updates["name"],
                    exclude_skill_id=skill_id,
                ):

                    raise DuplicateSkillError(
                        "Skill name already exists"
                    )

            updated = self.skills.update(
                skill,
                updates,
            )

            response = (
                SkillResponse.model_validate(updated)
            )

            self.db.commit()

            return response

        except IntegrityError as error:

            self.db.rollback()

            if self._is_duplicate_key_error(error):

                raise DuplicateSkillError(
                    "Skill name already exists"
                ) from error

            raise

        except Exception:

            self.db.rollback()

            raise

    def delete_skill(
        self,
        admin_id: int,
        skill_id: int,
    ) -> None:

        try:

            self._require_admin(admin_id)

            skill = self._require_skill(
                skill_id,
                for_update=True,
            )

            # Use a locking read to check the
            # current committed association state.

            statement = (
                select(UserSkill.user_id)
                .where(
                    UserSkill.skill_id == skill_id
                )
                .limit(1)
                .with_for_update()
            )

            assigned_user_id = self.db.scalar(
                statement
            )

            if assigned_user_id is not None:

                raise SkillInUseError(
                    "Cannot delete a skill "
                    "currently assigned to users"
                )

            self.skills.delete(skill)

            self.db.commit()

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # User skill operations
    # ========================================

    def get_user_skills(
        self,
        user_id: int,
    ) -> list[UserSkillResponse]:

        self._require_active_user(user_id)

        associations = (
            self.user_skills.list_by_user(
                user_id
            )
        )

        return [
            UserSkillResponse.model_validate(item)
            for item in associations
        ]

    def add_user_skill(
        self,
        user_id: int,
        request: UserSkillCreateRequest,
    ) -> UserSkillResponse:

        try:

            # Maintain a consistent locking order:
            # user -> skill -> user skill.

            self._require_active_user(
                user_id,
                for_update=True,
            )

            self._require_skill(
                request.skill_id,
                for_update=True,
            )

            existing = self.user_skills.get(
                user_id,
                request.skill_id,
                for_update=True,
            )

            if existing is not None:

                raise DuplicateUserSkillError(
                    "User already possesses this skill"
                )

            association = self.user_skills.create(
                user_id=user_id,
                skill_id=request.skill_id,
                experience_years=(
                    request.experience_years
                ),
            )

            response = (
                UserSkillResponse.model_validate(
                    association
                )
            )

            self.db.commit()

            return response

        except IntegrityError as error:

            self.db.rollback()

            if self._is_duplicate_key_error(error):

                raise DuplicateUserSkillError(
                    "User already possesses this skill"
                ) from error

            raise

        except Exception:

            self.db.rollback()

            raise

    def update_user_skill(
        self,
        user_id: int,
        skill_id: int,
        request: UserSkillUpdateRequest,
    ) -> UserSkillResponse:

        try:

            self._require_active_user(
                user_id,
                for_update=True,
            )

            self._require_skill(
                skill_id,
                for_update=True,
            )

            association = self._require_user_skill(
                user_id,
                skill_id,
                for_update=True,
            )

            updated = (
                self.user_skills.update_experience(
                    association,
                    request.experience_years,
                )
            )

            response = (
                UserSkillResponse.model_validate(
                    updated
                )
            )

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    def remove_user_skill(
        self,
        user_id: int,
        skill_id: int,
    ) -> None:

        try:

            self._require_active_user(
                user_id,
                for_update=True,
            )

            self._require_skill(
                skill_id,
                for_update=True,
            )

            association = self._require_user_skill(
                user_id,
                skill_id,
                for_update=True,
            )

            self.user_skills.delete(
                association
            )

            self.db.commit()

        except Exception:

            self.db.rollback()

            raise

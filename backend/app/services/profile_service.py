
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.profile import Profile

from app.repositories import (
    UserRepository,
    ProfileRepository,
)

from app.schemas import (
    UserResponse,
    UserUpdateRequest,
    ProfileResponse,
    ProfileUpdateRequest,
)

from app.services.exceptions import (
    ProfileUserNotFoundError,
    ProfileInactiveAccountError,
    ProfileNotFoundError,
    DuplicatePhoneError,
    ProfilePhotoNotFoundError,
)

from app.repositories import UserSkillRepository

from app.schemas import ProfileCompletenessResponse

from app.services.profile_completeness import (
    calculate_profile_completeness,
)

from app.services.profile_photo import (
    check_photo,
    delete_photo,
    photo_path,
    save_photo,
)

class ProfileService:

    def __init__(self, db: Session):

        self.db = db

        self.users = UserRepository(db)

        self.profiles = ProfileRepository(db)

        self.user_skills = UserSkillRepository(db)
    # ========================================
    # Internal helper methods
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

            statement = (
                statement.with_for_update()
            )

        user = self.db.scalar(statement)

        if user is None:

            raise ProfileUserNotFoundError(
                "User account not found"
            )

        if not user.is_active:

            raise ProfileInactiveAccountError(
                "User account is inactive"
            )

        return user

    def _require_profile(
        self,
        user_id: int,
        *,
        for_update: bool = False,
    ) -> Profile:

        profile = self.profiles.get_by_user_id(
            user_id,
            for_update=for_update,
        )

        if profile is None:

            raise ProfileNotFoundError(
                "User profile not found"
            )

        return profile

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
    # Retrieve account information
    # ========================================

    def get_account(
        self,
        user_id: int,
    ) -> UserResponse:

        user = self._require_active_user(
            user_id
        )

        return UserResponse.model_validate(
            user
        )

    # ========================================
    # Update account information
    # ========================================

    def update_account(
        self,
        user_id: int,
        request: UserUpdateRequest,
    ) -> UserResponse:

        try:

            user = self._require_active_user(
                user_id,
                for_update=True,
            )

            updates = request.model_dump(
                exclude_unset=True
            )

            # Check phone number ownership.

            if "phone" in updates:

                phone = updates["phone"]

                if (
                    phone is not None
                    and phone != user.phone
                ):

                    existing_user = (
                        self.users.get_by_phone(
                            phone
                        )
                    )

                    if (
                        existing_user is not None
                        and existing_user.id != user.id
                    ):

                        raise DuplicatePhoneError(
                            "Phone number is "
                            "already registered"
                        )

            # Update only permitted fields.

            updated_user = (
                self.users.update_account(
                    user,
                    updates,
                )
            )

            response = (
                UserResponse.model_validate(
                    updated_user
                )
            )

            self.db.commit()

            return response

        except IntegrityError as error:

            self.db.rollback()

            # Database uniqueness is the final
            # protection against concurrent
            # duplicate phone updates.

            if self._is_duplicate_key_error(
                error
            ):

                raise DuplicatePhoneError(
                    "Phone number is "
                    "already registered"
                ) from error

            raise

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Retrieve user profile
    # ========================================

    def get_profile(
        self,
        user_id: int,
    ) -> ProfileResponse:

        self._require_active_user(
            user_id
        )

        profile = self._require_profile(
            user_id
        )

        return ProfileResponse.model_validate(
            profile
        )

    # ========================================
    # Update user profile
    # ========================================

    def update_profile(
        self,
        user_id: int,
        request: ProfileUpdateRequest,
    ) -> ProfileResponse:

        return self._save_profile(
            user_id,
            request.model_dump(
                exclude_unset=True
            ),
        )

    def _save_profile(
        self,
        user_id: int,
        updates: dict,
    ) -> ProfileResponse:

        try:

            # Always lock the user first.

            self._require_active_user(
                user_id,
                for_update=True,
            )

            # Then lock the user's profile.

            profile = self._require_profile(
                user_id,
                for_update=True,
            )

            old_photo = profile.profile_image_url

            updated_profile = (
                self.profiles.update(
                    profile,
                    updates,
                )
            )

            response = (
                ProfileResponse.model_validate(
                    updated_profile
                )
            )

            self.db.commit()

        except Exception:

            self.db.rollback()

            raise

        # Only after the commit, so a failed save keeps the old photo.

        if response.profile_image_url != old_photo:

            delete_photo(old_photo)

        return response

    # ========================================
    # Profile photo
    # ========================================

    def get_photo(
        self,
        user_id: int,
    ) -> bytes:

        profile = self.get_profile(user_id)

        path = photo_path(
            profile.profile_image_url
        )

        if path is None or not path.is_file():

            raise ProfilePhotoNotFoundError(
                "No profile photo"
            )

        return path.read_bytes()

    def set_photo(
        self,
        user_id: int,
        data: bytes,
    ) -> ProfileResponse:

        check_photo(data)

        url = save_photo(data)

        try:

            return self._save_profile(
                user_id,
                {"profile_image_url": url},
            )

        except Exception:

            delete_photo(url)

            raise

    def remove_photo(
        self,
        user_id: int,
    ) -> ProfileResponse:

        return self._save_profile(
            user_id,
            {"profile_image_url": None},
        )

    # ========================================
    # Calculate user profile completeness
    # ========================================

    def get_profile_completeness(
        self,
        user_id: int,
    ) -> ProfileCompletenessResponse:

        user = self._require_active_user(
            user_id
        )

        profile = self._require_profile(
            user_id
        )

        skill_count = (
            self.user_skills.count_by_user(
                user_id
            )
        )

        return calculate_profile_completeness(
            user=user,
            profile=profile,
            skill_count=skill_count,
        )

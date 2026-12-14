
from __future__ import annotations

from types import MappingProxyType

from app.models.user import User
from app.models.profile import Profile

from app.schemas import (
    ProfileCompletenessResponse,
)


# ========================================
# Profile component weights
# ========================================

PROFILE_WEIGHTS = MappingProxyType({
    "full_name": 5,
    "email": 5,
    "phone": 10,
    "bio": 10,
    "location": 20,
    "preferred_language": 5,
    "experience_years": 10,
    "is_available_for_work": 5,
    "skills": 25,
    "profile_image_url": 5,
})


def has_text(value: str | None) -> bool:

    return (
        isinstance(value, str)
        and bool(value.strip())
    )


# ========================================
# Check location completeness
# ========================================

def has_location(profile: Profile) -> bool:

    has_location_text = has_text(
        profile.location
    )

    has_city_and_state = (
        has_text(profile.city)
        and has_text(profile.state)
    )

    has_coordinates = (
        profile.latitude is not None
        and profile.longitude is not None
    )

    return (
        has_location_text
        or has_city_and_state
        or has_coordinates
    )


# ========================================
# Calculate profile completeness
# ========================================

def calculate_profile_completeness(
    *,
    user: User,
    profile: Profile,
    skill_count: int,
) -> ProfileCompletenessResponse:

    if user.id != profile.user_id:

        raise ValueError(
            "User and profile do not match"
        )

    if skill_count < 0:

        raise ValueError(
            "Skill count cannot be negative"
        )

    # Each component has an independent
    # completion condition.

    conditions = {
        "full_name": has_text(
            user.full_name
        ),

        "email": has_text(
            user.email
        ),

        "phone": has_text(
            user.phone
        ),

        "bio": has_text(
            profile.bio
        ),

        "location": has_location(
            profile
        ),

        "preferred_language": has_text(
            profile.preferred_language
        ),

        # Zero experience is valid.

        "experience_years": (
            profile.experience_years
            is not None
        ),

        # False is also a valid value.

        "is_available_for_work": (
            profile.is_available_for_work
            is not None
        ),

        "skills": skill_count > 0,

        "profile_image_url": has_text(
            profile.profile_image_url
        ),
    }

    completed_fields = []

    missing_fields = []

    percentage = 0

    for field, weight in (
        PROFILE_WEIGHTS.items()
    ):

        if conditions[field]:

            completed_fields.append(field)

            percentage += weight

        else:

            missing_fields.append(field)

    return ProfileCompletenessResponse(
        completeness_percentage=percentage,
        completed_fields=completed_fields,
        missing_fields=missing_fields,
        is_complete=(percentage == 100),
    )

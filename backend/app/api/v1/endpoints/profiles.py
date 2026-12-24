
from fastapi import (
    APIRouter,
    Depends,
    Request,
    Response,
    status,
)
from fastapi.concurrency import run_in_threadpool

from app.api.dependencies import (
    CurrentUser,
    ProfileServiceDependency,
    SkillServiceDependency,
    SkillId,
    prevent_private_caching,
)

from app.schemas import (
    ProfileResponse,
    ProfileUpdateRequest,
    ProfileCompletenessResponse,
    UserSkillCreateRequest,
    UserSkillUpdateRequest,
    UserSkillResponse,
)


router = APIRouter(
    prefix="/profiles",
    tags=["Profiles"],
    dependencies=[
        Depends(prevent_private_caching)
    ],
)


# ========================================
# Get current user's profile
# ========================================

@router.get(
    "/me",
    response_model=ProfileResponse,
    summary="Get my profile",
)
def get_my_profile(
    current_user: CurrentUser,
    service: ProfileServiceDependency,
):

    return service.get_profile(
        current_user.id
    )


# ========================================
# Update current user's profile
# ========================================

@router.patch(
    "/me",
    response_model=ProfileResponse,
    summary="Update my profile",
)
def update_my_profile(
    request: ProfileUpdateRequest,
    current_user: CurrentUser,
    service: ProfileServiceDependency,
):

    return service.update_profile(
        current_user.id,
        request,
    )


# ========================================
# Get profile completeness
# ========================================

@router.get(
    "/me/completeness",
    response_model=ProfileCompletenessResponse,
    summary="Get my profile completeness",
)
def get_my_profile_completeness(
    current_user: CurrentUser,
    service: ProfileServiceDependency,
):

    return service.get_profile_completeness(
        current_user.id
    )


# ========================================
# Current user's photo (visible only to them)
# ========================================

@router.get(
    "/me/photo",
    response_class=Response,
    responses={
        200: {
            "content": {"image/jpeg": {}},
        },
    },
    summary="Get my profile photo",
)
def get_my_photo(
    current_user: CurrentUser,
    service: ProfileServiceDependency,
):

    return Response(
        service.get_photo(current_user.id),
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-store"
        },
    )


@router.put(
    "/me/photo",
    response_model=ProfileResponse,
    summary="Add or replace my profile photo",
)
async def set_my_photo(
    request: Request,
    current_user: CurrentUser,
    service: ProfileServiceDependency,
):

    # Raw JPEG bytes in the body, like voice search; no multipart dependency.

    return await run_in_threadpool(
        service.set_photo,
        current_user.id,
        await request.body(),
    )


@router.delete(
    "/me/photo",
    response_model=ProfileResponse,
    summary="Remove my profile photo",
)
def remove_my_photo(
    current_user: CurrentUser,
    service: ProfileServiceDependency,
):

    return service.remove_photo(
        current_user.id
    )


# ========================================
# Get current user's skills
# ========================================

@router.get(
    "/me/skills",
    response_model=list[UserSkillResponse],
    summary="Get my skills",
)
def get_my_skills(
    current_user: CurrentUser,
    service: SkillServiceDependency,
):

    return service.get_user_skills(
        current_user.id
    )


# ========================================
# Add skill to current user's profile
# ========================================

@router.post(
    "/me/skills",
    response_model=UserSkillResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a skill to my profile",
)
def add_my_skill(
    request: UserSkillCreateRequest,
    current_user: CurrentUser,
    service: SkillServiceDependency,
):

    return service.add_user_skill(
        current_user.id,
        request,
    )


# ========================================
# Update personal skill experience
# ========================================

@router.patch(
    "/me/skills/{skill_id}",
    response_model=UserSkillResponse,
    summary="Update my skill experience",
)
def update_my_skill(
    skill_id: SkillId,
    request: UserSkillUpdateRequest,
    current_user: CurrentUser,
    service: SkillServiceDependency,
):

    return service.update_user_skill(
        current_user.id,
        skill_id,
        request,
    )


# ========================================
# Remove personal skill
# ========================================

@router.delete(
    "/me/skills/{skill_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Remove a skill from my profile",
)
def remove_my_skill(
    skill_id: SkillId,
    current_user: CurrentUser,
    service: SkillServiceDependency,
):

    service.remove_user_skill(
        current_user.id,
        skill_id,
    )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
        headers={
            "Cache-Control": "no-store"
        },
    )


from fastapi import (
    APIRouter,
    Depends,
    Response,
    status,
)

from app.api.dependencies import (
    AdminUser,
    SkillServiceDependency,
    SkillId,
    prevent_private_caching,
)

from app.schemas import (
    SkillCreateRequest,
    SkillUpdateRequest,
    SkillResponse,
)


router = APIRouter(
    prefix="/admin/skills",
    tags=["Admin - Skills"],
    dependencies=[
        Depends(prevent_private_caching)
    ],
)


# ========================================
# Create standardized skill
# ========================================

@router.post(
    "",
    response_model=SkillResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create catalogue skill",
)
def create_skill(
    request: SkillCreateRequest,
    admin_user: AdminUser,
    service: SkillServiceDependency,
):

    return service.create_skill(
        admin_user.id,
        request,
    )


# ========================================
# Update standardized skill
# ========================================

@router.patch(
    "/{skill_id}",
    response_model=SkillResponse,
    summary="Update catalogue skill",
)
def update_skill(
    skill_id: SkillId,
    request: SkillUpdateRequest,
    admin_user: AdminUser,
    service: SkillServiceDependency,
):

    return service.update_skill(
        admin_user.id,
        skill_id,
        request,
    )


# ========================================
# Delete standardized skill
# ========================================

@router.delete(
    "/{skill_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Delete unused catalogue skill",
)
def delete_skill(
    skill_id: SkillId,
    admin_user: AdminUser,
    service: SkillServiceDependency,
):

    service.delete_skill(
        admin_user.id,
        skill_id,
    )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
        headers={
            "Cache-Control": "no-store"
        },
    )


from fastapi import APIRouter, Depends

from app.api.dependencies import (
    CurrentUser,
    ProfileServiceDependency,
    prevent_private_caching,
)

from app.schemas import (
    UserResponse,
    UserUpdateRequest,
)


router = APIRouter(
    prefix="/users",
    tags=["Users"],
    dependencies=[
        Depends(prevent_private_caching)
    ],
)


# ========================================
# Get current account
# ========================================

@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get my account",
)
def get_my_account(
    current_user: CurrentUser,
    service: ProfileServiceDependency,
):

    return service.get_account(
        current_user.id
    )


# ========================================
# Update current account
# ========================================

@router.patch(
    "/me",
    response_model=UserResponse,
    summary="Update my account",
)
def update_my_account(
    request: UserUpdateRequest,
    current_user: CurrentUser,
    service: ProfileServiceDependency,
):

    return service.update_account(
        current_user.id,
        request,
    )

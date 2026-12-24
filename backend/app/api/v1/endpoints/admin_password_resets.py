
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    Path,
)

from app.api.dependencies import (
    AdminUser,
    EmailVerificationServiceDependency,
    PasswordResetServiceDependency,
    prevent_private_caching,
)

from app.schemas import (
    EmailVerificationStatus,
    PasswordResetCodeResponse,
    PasswordResetListResponse,
)


router = APIRouter(
    prefix="/admin/password-resets",
    tags=["Admin - Password resets"],
    dependencies=[
        Depends(prevent_private_caching)
    ],
)


# ========================================
# List waiting requests
# ========================================

@router.get(
    "",
    response_model=PasswordResetListResponse,
    summary="List password reset requests",
)
def list_password_resets(
    admin_user: AdminUser,
    service: PasswordResetServiceDependency,
):

    return service.list_requests()


# ========================================
# Issue a one-time code
# ========================================

@router.post(
    "/{user_id}/code",
    response_model=PasswordResetCodeResponse,
    summary="Issue a one-time password reset code",
)
def issue_password_reset_code(
    user_id: Annotated[
        int,
        Path(ge=1, le=9223372036854775807),
    ],
    admin_user: AdminUser,
    service: PasswordResetServiceDependency,
):

    return service.issue_code(
        admin_user.id,
        user_id,
    )


# ========================================
# Let one account work without a confirmed email
# ========================================

email_verifications_router = APIRouter(
    prefix="/admin/email-verifications",
    tags=["Admin - Email verification"],
    dependencies=[
        Depends(prevent_private_caching)
    ],
)


@email_verifications_router.post(
    "/{user_id}/waive",
    response_model=EmailVerificationStatus,
    summary="Let an account work without a confirmed email",
)
def waive_email_verification(
    user_id: Annotated[
        int,
        Path(ge=1, le=9223372036854775807),
    ],
    admin_user: AdminUser,
    service: EmailVerificationServiceDependency,
):

    return service.waive(user_id)

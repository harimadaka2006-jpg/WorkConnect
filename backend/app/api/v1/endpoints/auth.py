
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Response,
    status,
)

from app.api.dependencies import (
    AuthServiceDependency,
    CurrentUser,
    EmailVerificationServiceDependency,
    PasswordResetServiceDependency,
)

from app.schemas import (
    RegisterRequest,
    LoginRequest,
    RefreshTokenRequest,
    LogoutRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    ConfirmEmailRequest,
    ChangeEmailRequest,
    EmailVerificationStatus,
    ResetPasswordRequest,
    AuthResponse,
    TokenResponse,
    UserResponse,
    MessageResponse,
)

from app.core.config import settings
from app.services import email_sender


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


# ----------------------------------------
# Prevent caching sensitive responses
# ----------------------------------------

def prevent_token_caching(
    response: Response,
) -> None:

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


# ----------------------------------------
# Email a verification code after the response
# ----------------------------------------

def send_verification_code(
    background: BackgroundTasks,
    service: EmailVerificationServiceDependency,
    user_id: int,
) -> None:

    message = service.new_code(user_id)

    if message is not None:

        background.add_task(
            email_sender.send_code,
            "email_verification",
            *message,
        )


# ========================================
# POST /auth/register
# ========================================

@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new marketplace user",
)
def register(
    request: RegisterRequest,
    response: Response,
    background: BackgroundTasks,
    service: AuthServiceDependency,
    verification: EmailVerificationServiceDependency,
) -> AuthResponse:

    prevent_token_caching(response)

    result = service.register(request)

    if settings.email_enabled:

        send_verification_code(
            background,
            verification,
            result.user.id,
        )

    return result


# ========================================
# POST /auth/login
# ========================================

@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Authenticate user",
)
def login(
    request: LoginRequest,
    response: Response,
    service: AuthServiceDependency,
) -> AuthResponse:

    prevent_token_caching(response)

    return service.login(request)


# ========================================
# POST /auth/refresh
# ========================================

@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Rotate refresh token",
)
def refresh(
    request: RefreshTokenRequest,
    response: Response,
    service: AuthServiceDependency,
) -> TokenResponse:

    prevent_token_caching(response)

    return service.refresh(request)


# ========================================
# POST /auth/forgot-password
# ========================================

@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    summary="Ask for a password reset",
)
def forgot_password(
    request: ForgotPasswordRequest,
    background: BackgroundTasks,
    service: PasswordResetServiceDependency,
) -> ForgotPasswordResponse:

    message = service.request_reset(request)

    if message is not None:

        background.add_task(
            email_sender.send_code,
            "password_reset",
            *message,
        )

    # Same answer whether or not the account exists.
    return ForgotPasswordResponse(
        delivery="email" if settings.email_enabled else "admin",
    )


# ========================================
# POST /auth/reset-password
# ========================================

@router.post(
    "/reset-password",
    response_model=MessageResponse,
    summary="Set a new password with a one-time code",
)
def reset_password(
    request: ResetPasswordRequest,
    service: PasswordResetServiceDependency,
) -> MessageResponse:

    return service.reset_password(request)


# ========================================
# GET /auth/email-verification
# ========================================

@router.get(
    "/email-verification",
    response_model=EmailVerificationStatus,
    summary="Check whether the email is confirmed",
)
def get_email_verification(
    current_user: CurrentUser,
    service: EmailVerificationServiceDependency,
) -> EmailVerificationStatus:

    return service.status(current_user.id)


# ========================================
# POST /auth/email-verification/send
# ========================================

@router.post(
    "/email-verification/send",
    response_model=EmailVerificationStatus,
    summary="Email a new verification code",
)
def send_email_verification(
    current_user: CurrentUser,
    background: BackgroundTasks,
    service: EmailVerificationServiceDependency,
) -> EmailVerificationStatus:

    send_verification_code(
        background,
        service,
        current_user.id,
    )

    return service.status(current_user.id)


# ========================================
# POST /auth/email-verification/confirm
# ========================================

@router.post(
    "/email-verification/confirm",
    response_model=EmailVerificationStatus,
    summary="Confirm the email with a code",
)
def confirm_email(
    request: ConfirmEmailRequest,
    current_user: CurrentUser,
    service: EmailVerificationServiceDependency,
) -> EmailVerificationStatus:

    return service.confirm(
        current_user.id,
        request,
    )


# ========================================
# POST /auth/email-verification/change-email
# ========================================

@router.post(
    "/email-verification/change-email",
    response_model=EmailVerificationStatus,
    summary="Correct an email that is not confirmed yet",
)
def change_unverified_email(
    request: ChangeEmailRequest,
    current_user: CurrentUser,
    background: BackgroundTasks,
    service: EmailVerificationServiceDependency,
) -> EmailVerificationStatus:

    result = service.change_email(
        current_user.id,
        request,
    )

    if settings.email_enabled:

        send_verification_code(
            background,
            service,
            current_user.id,
        )

    return result


# ========================================
# POST /auth/logout
# ========================================

@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Logout from current session",
)
def logout(
    request: LogoutRequest,
    service: AuthServiceDependency,
) -> MessageResponse:

    return service.logout(request)


# ========================================
# POST /auth/logout-all
# ========================================

@router.post(
    "/logout-all",
    response_model=MessageResponse,
    summary="Logout from all sessions",
)
def logout_all(
    current_user: CurrentUser,
    service: AuthServiceDependency,
) -> MessageResponse:

    return service.logout_all(
        current_user.id
    )


# ========================================
# GET /auth/me
# ========================================

@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get authenticated user",
)
def get_me(
    current_user: CurrentUser,
    response: Response,
) -> UserResponse:

    prevent_token_caching(response)

    return current_user

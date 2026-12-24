
from fastapi import FastAPI, Request, status

from fastapi.exceptions import RequestValidationError

from fastapi.responses import JSONResponse

from app.services.exceptions import (
    AuthServiceError,
    DuplicateAccountError,
    InvalidCredentialsError,
    InactiveAccountError,
    InvalidRefreshTokenError,
    RefreshTokenReuseError,
    UserNotFoundError,
    InvalidResetCodeError,
    PasswordResetNotFoundError,
    EmailNotVerifiedError,
    EmailSendingOffError,
    IncorrectPasswordError,
)


from app.services.exceptions import (
    ProfileServiceError,
    ProfileUserNotFoundError,
    ProfileInactiveAccountError,
    ProfileNotFoundError,
    DuplicatePhoneError,
    ProfilePhotoNotFoundError,
    InvalidProfilePhotoError,

    SkillServiceError,
    SkillNotFoundError,
    DuplicateSkillError,
    SkillInUseError,
    SkillPermissionError,
    SkillUserNotFoundError,
    SkillInactiveAccountError,
    DuplicateUserSkillError,
    UserSkillNotFoundError,
)

from app.services.exceptions import (
    JobServiceError,
    JobNotFoundError,
    JobPermissionError,
    JobEmployerNotFoundError,
    JobInactiveEmployerError,
    JobInvalidTransitionError,
    JobNotApprovedError,
    JobExpiredError,
    JobNotEditableError,
    JobNotAvailableError,
    JobPublicationError,
    JobStaleContentError,
    JobModerationConflictError,
)

from app.services.exceptions import (
    ApplicationServiceError,
    ApplicationNotFoundError,
    ApplicationJobNotFoundError,
    ApplicationAccountNotFoundError,
    ApplicationPermissionError,
    ApplicationInactiveAccountError,
    DuplicateApplicationError,
    SelfApplicationError,
    ApplicationUnavailableError,
    ApplicationInvalidTransitionError,
    RecruitmentCapacityError,
)

from app.services.exceptions import (
    EngagementServiceError,
    EngagementAccountNotFoundError,
    EngagementInactiveAccountError,
    EngagementJobNotFoundError,
    NotificationNotFoundError,
    EngagementPermissionError,
    InvalidInteractionError,
)

# ----------------------------------------
# Authentication exception handler
# ----------------------------------------

async def auth_exception_handler(
    request: Request,
    exc: AuthServiceError,
) -> JSONResponse:

    headers = {
        "Cache-Control": "no-store",
    }

    if isinstance(exc, DuplicateAccountError):

        status_code = status.HTTP_409_CONFLICT
        message = str(exc)

    elif isinstance(exc, InvalidCredentialsError):

        status_code = status.HTTP_401_UNAUTHORIZED
        message = "Invalid email or password"

    elif isinstance(exc, InactiveAccountError):

        status_code = status.HTTP_403_FORBIDDEN
        message = "This account is inactive"

    elif isinstance(exc, RefreshTokenReuseError):

        status_code = status.HTTP_401_UNAUTHORIZED

        message = (
            "Refresh token reuse detected. "
            "Please log in again."
        )

    elif isinstance(exc, InvalidRefreshTokenError):

        status_code = status.HTTP_401_UNAUTHORIZED
        message = "Invalid or expired refresh token"

    elif isinstance(exc, UserNotFoundError):

        status_code = status.HTTP_404_NOT_FOUND
        message = "User not found"

    elif isinstance(exc, InvalidResetCodeError):

        status_code = status.HTTP_400_BAD_REQUEST
        message = "The code is wrong or has expired"

    elif isinstance(exc, PasswordResetNotFoundError):

        status_code = status.HTTP_404_NOT_FOUND
        message = "Password reset request not found"

    elif isinstance(exc, EmailNotVerifiedError):

        status_code = status.HTTP_403_FORBIDDEN
        message = "Email not verified"

    elif isinstance(exc, EmailSendingOffError):

        status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        message = "Email sending is not set up"

    elif isinstance(exc, IncorrectPasswordError):

        status_code = status.HTTP_403_FORBIDDEN
        message = "Incorrect password"

    else:

        status_code = (
            status.HTTP_500_INTERNAL_SERVER_ERROR
        )

        message = "Authentication operation failed"

    return JSONResponse(
        status_code=status_code,
        content={
            "detail": message,
        },
        headers=headers,
    )


# ----------------------------------------
# Safe request validation handler
# ----------------------------------------

async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:

    errors = [
        {
            "type": error["type"],
            "message": "Invalid or missing request field",
        }
        for error in exc.errors()
    ]

    return JSONResponse(
        status_code=422,
        content={
            "detail": "Request validation failed",
            "errors": errors,
        },
        headers={
            "Cache-Control": "no-store",
        },
    )


async def job_exception_handler(
    request: Request,
    exc: JobServiceError,
):

    if isinstance(
        exc,
        (
            JobNotFoundError,
            JobEmployerNotFoundError,
        ),
    ):

        status_code = 404

    elif isinstance(
        exc,
        (
            JobPermissionError,
            JobInactiveEmployerError,
        ),
    ):

        status_code = 403

    elif isinstance(
        exc,
        (
            JobInvalidTransitionError,
            JobNotApprovedError,
            JobExpiredError,
            JobNotEditableError,
            JobNotAvailableError,
            JobPublicationError,
            JobStaleContentError,
            JobModerationConflictError,
        ),
    ):

        status_code = 409

    else:

        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error"
            },
            headers={
                "Cache-Control": "no-store"
            },
        )

    return JSONResponse(
        status_code=status_code,
        content={
            "detail": str(exc)
        },
        headers={
            "Cache-Control": "no-store"
        },
    )

async def application_exception_handler(
    request: Request,
    exc: ApplicationServiceError,
):

    if isinstance(
        exc,
        (
            ApplicationNotFoundError,
            ApplicationJobNotFoundError,
            ApplicationAccountNotFoundError,
        ),
    ):

        status_code = 404

    elif isinstance(
        exc,
        (
            ApplicationPermissionError,
            ApplicationInactiveAccountError,
            SelfApplicationError,
        ),
    ):

        status_code = 403

    elif isinstance(
        exc,
        (
            DuplicateApplicationError,
            ApplicationUnavailableError,
            ApplicationInvalidTransitionError,
            RecruitmentCapacityError,
        ),
    ):

        status_code = 409

    else:

        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error"
            },
            headers={
                "Cache-Control": "no-store"
            },
        )

    return JSONResponse(
        status_code=status_code,
        content={
            "detail": str(exc)
        },
        headers={
            "Cache-Control": "no-store"
        },
    )

async def engagement_exception_handler(
    request: Request,
    exc: EngagementServiceError,
):

    if isinstance(
        exc,
        (
            EngagementAccountNotFoundError,
            EngagementJobNotFoundError,
            NotificationNotFoundError,
        ),
    ):
        status_code = 404

    elif isinstance(
        exc,
        (
            EngagementInactiveAccountError,
            EngagementPermissionError,
        ),
    ):
        status_code = 403

    elif isinstance(exc, InvalidInteractionError):
        status_code = 422

    else:
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error"
            },
            headers={
                "Cache-Control": "no-store"
            },
        )

    return JSONResponse(
        status_code=status_code,
        content={
            "detail": str(exc)
        },
        headers={
            "Cache-Control": "no-store"
        },
    )

# ----------------------------------------
# Register exception handlers
# ----------------------------------------


def register_exception_handlers(
    app: FastAPI,
) -> None:

    app.add_exception_handler(
        AuthServiceError,
        auth_exception_handler,
    )

    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,
    )

    app.add_exception_handler(
        ProfileServiceError,
        profile_exception_handler,
    )

    app.add_exception_handler(
        SkillServiceError,
        skill_exception_handler,
    )

    app.add_exception_handler(
        JobServiceError,
        job_exception_handler,
    )

    app.add_exception_handler(
        ApplicationServiceError,
        application_exception_handler,
    )

    app.add_exception_handler(
        EngagementServiceError,
        engagement_exception_handler,
    )
# ========================================
# Profile service exception handler
# ========================================

async def profile_exception_handler(
    request: Request,
    exc: ProfileServiceError,
):

    if isinstance(
        exc,
        (
            ProfileUserNotFoundError,
            ProfileNotFoundError,
            ProfilePhotoNotFoundError,
        ),
    ):

        status_code = 404

    elif isinstance(
        exc,
        InvalidProfilePhotoError,
    ):

        status_code = 400

    elif isinstance(
        exc,
        ProfileInactiveAccountError,
    ):

        status_code = 403

    elif isinstance(
        exc,
        DuplicatePhoneError,
    ):

        status_code = 409

    else:

        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error"
            },
            headers={
                "Cache-Control": "no-store"
            },
        )

    return JSONResponse(
        status_code=status_code,
        content={
            "detail": str(exc)
        },
        headers={
            "Cache-Control": "no-store"
        },
    )


# ========================================
# Skill service exception handler
# ========================================

async def skill_exception_handler(
    request: Request,
    exc: SkillServiceError,
):

    if isinstance(
        exc,
        (
            SkillNotFoundError,
            SkillUserNotFoundError,
            UserSkillNotFoundError,
        ),
    ):

        status_code = 404

    elif isinstance(
        exc,
        (
            SkillPermissionError,
            SkillInactiveAccountError,
        ),
    ):

        status_code = 403

    elif isinstance(
        exc,
        (
            DuplicateSkillError,
            DuplicateUserSkillError,
            SkillInUseError,
        ),
    ):

        status_code = 409

    else:

        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error"
            },
            headers={
                "Cache-Control": "no-store"
            },
        )

    return JSONResponse(
        status_code=status_code,
        content={
            "detail": str(exc)
        },
        headers={
            "Cache-Control": "no-store"
        },
    )

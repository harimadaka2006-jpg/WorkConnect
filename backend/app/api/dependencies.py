
from typing import Annotated

from fastapi import Depends, HTTPException, status,Path, Response

from app.services import JobService
from app.services.email_verification_service import EmailVerificationService
from app.services.password_reset_service import PasswordResetService


from app.services import (
    ProfileService,
    SkillService,
)
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials,
)

from sqlalchemy.orm import Session

from app.database.connection import get_db

from app.core.security import (
    AccessTokenError,
    get_token_user_id,
)

from app.schemas import UserResponse

from app.services import (
    AuthService,
    UserNotFoundError,
    InactiveAccountError,
)


# ----------------------------------------
# Database dependency
# ----------------------------------------

DatabaseSession = Annotated[
    Session,
    Depends(get_db),
]


# ----------------------------------------
# Bearer token security
# ----------------------------------------

bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="JWT Bearer Authentication",
    bearerFormat="JWT",
)


# ----------------------------------------
# Authentication service dependency
# ----------------------------------------

def get_auth_service(
    db: DatabaseSession,
) -> AuthService:

    return AuthService(db)


AuthServiceDependency = Annotated[
    AuthService,
    Depends(get_auth_service),
]


# ----------------------------------------
# Password reset service dependency
# ----------------------------------------

def get_password_reset_service(
    db: DatabaseSession,
) -> PasswordResetService:

    return PasswordResetService(db)


PasswordResetServiceDependency = Annotated[
    PasswordResetService,
    Depends(get_password_reset_service),
]


# ----------------------------------------
# Email verification service dependency
# ----------------------------------------

def get_email_verification_service(
    db: DatabaseSession,
) -> EmailVerificationService:

    return EmailVerificationService(db)


EmailVerificationServiceDependency = Annotated[
    EmailVerificationService,
    Depends(get_email_verification_service),
]


# ----------------------------------------
# Unauthorized response
# ----------------------------------------

def unauthorized_exception() -> HTTPException:

    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token",
        headers={
            "WWW-Authenticate": "Bearer",
        },
    )


# ----------------------------------------
# Extract authenticated user
# ----------------------------------------

def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    service: AuthServiceDependency,
) -> UserResponse:

    if credentials is None:

        raise unauthorized_exception()

    if credentials.scheme.lower() != "bearer":

        raise unauthorized_exception()

    try:

        user_id = get_token_user_id(
            credentials.credentials
        )

        return service.get_current_user(
            user_id
        )

    except (
        AccessTokenError,
        UserNotFoundError,
    ):

        raise unauthorized_exception() from None

    except InactiveAccountError:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive",
        ) from None


CurrentUser = Annotated[
    UserResponse,
    Depends(get_current_user),
]


# ----------------------------------------
# Signed-in user on a public page, if any
# ----------------------------------------

def get_optional_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    service: AuthServiceDependency,
) -> UserResponse | None:

    if credentials is None:

        return None

    try:

        return get_current_user(
            credentials,
            service,
        )

    except HTTPException:

        return None


OptionalUser = Annotated[
    UserResponse | None,
    Depends(get_optional_user),
]


# ----------------------------------------
# Administrator authorization
# ----------------------------------------

def require_admin(
    current_user: CurrentUser,
) -> UserResponse:

    if not current_user.is_admin:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required",
        )

    return current_user


AdminUser = Annotated[
    UserResponse,
    Depends(require_admin),
]



# ========================================
# Profile service dependency
# ========================================

def get_profile_service(
    db: DatabaseSession,
) -> ProfileService:

    return ProfileService(db)


ProfileServiceDependency = Annotated[
    ProfileService,
    Depends(get_profile_service),
]


# ========================================
# Skill service dependency
# ========================================

def get_skill_service(
    db: DatabaseSession,
) -> SkillService:

    return SkillService(db)


SkillServiceDependency = Annotated[
    SkillService,
    Depends(get_skill_service),
]


# ========================================
# Validated skill ID
# ========================================

SkillId = Annotated[
    int,
    Path(
        ge=1,
        le=9223372036854775807,
        description="Standardized skill ID",
    ),
]


# ========================================
# Prevent private response caching
# ========================================

def prevent_private_caching(
    response: Response,
) -> None:

    response.headers["Cache-Control"] = (
        "no-store"
    )





def get_job_service(
    db: DatabaseSession,
) -> JobService:

    return JobService(db)


JobServiceDependency = Annotated[
    JobService,
    Depends(get_job_service),
]


JobPathId = Annotated[
    int,
    Path(
        ge=1,
        le=9223372036854775807,
        description="Job identifier",
    ),
]


from app.services import ApplicationService


def get_application_service(
    db: DatabaseSession,
) -> ApplicationService:

    return ApplicationService(db)


ApplicationServiceDependency = Annotated[
    ApplicationService,
    Depends(get_application_service),
]


ApplicationPathId = Annotated[
    int,
    Path(
        ge=1,
        le=9223372036854775807,
        description="Application identifier",
    ),
]

from app.services import EngagementService


def get_engagement_service(
    db: DatabaseSession,
) -> EngagementService:

    return EngagementService(db)


EngagementServiceDependency = Annotated[
    EngagementService,
    Depends(get_engagement_service),
]


NotificationPathId = Annotated[
    int,
    Path(
        ge=1,
        le=9223372036854775807,
        description="Notification identifier",
    ),
]
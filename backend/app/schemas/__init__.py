
# ========================================
# User schemas
# ========================================

from app.schemas.user import (
    UserResponse,
    UserUpdateRequest,
)


# ========================================
# Authentication schemas
# ========================================

from app.schemas.auth import (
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
    PasswordResetItem,
    PasswordResetListResponse,
    PasswordResetCodeResponse,
    TokenResponse,
    AuthResponse,
    MessageResponse,
)


# ========================================
# Profile schemas
# ========================================

from app.schemas.profile import (
    ProfileUpdateRequest,
    ProfileResponse,
    ProfileCompletenessResponse,
)


# ========================================
# Skill schemas
# ========================================

from app.schemas.skill import (
    SkillCreateRequest,
    SkillUpdateRequest,
    SkillResponse,
    SkillListResponse,
    UserSkillCreateRequest,
    UserSkillUpdateRequest,
    UserSkillResponse,
)


# ========================================
# Job schemas
# ========================================

from app.schemas.job import (
    WageType,
    JobStatus,
    ModerationStatus,
    JobLanguage,
    JobCreateRequest,
    JobUpdateRequest,
    JobPublicResponse,
    JobResponse,
    JobListResponse,
    EmployerJobListResponse,
    JobSearchRequest,
    JobPublishRequest,
    JobStatusUpdateRequest,
    JobModerationRequest,
)


# ========================================
# Public schema exports
# ========================================

__all__ = [

    # User
    "UserResponse",
    "UserUpdateRequest",

    # Authentication
    "RegisterRequest",
    "LoginRequest",
    "RefreshTokenRequest",
    "LogoutRequest",
    "TokenResponse",
    "AuthResponse",
    "MessageResponse",

    # Profile
    "ProfileUpdateRequest",
    "ProfileResponse",
    "ProfileCompletenessResponse",

    # Skills
    "SkillCreateRequest",
    "SkillUpdateRequest",
    "SkillResponse",
    "SkillListResponse",
    "UserSkillCreateRequest",
    "UserSkillUpdateRequest",
    "UserSkillResponse",

    # Jobs
    "WageType",
    "JobStatus",
    "ModerationStatus",
    "JobLanguage",
    "JobCreateRequest",
    "JobUpdateRequest",
    "JobPublicResponse",
    "JobResponse",
    "JobListResponse",
    "EmployerJobListResponse",
    "JobSearchRequest",
    "JobPublishRequest",
    "JobStatusUpdateRequest",
    "JobModerationRequest",
]


from app.schemas.job import JobScreeningResult

__all__ += [
    "JobScreeningResult",
]

from app.schemas.application import (
    ApplicationStatus,
    EmployerApplicationStatus,
    ApplicationCreateRequest,
    ApplicationReviewRequest,
    ApplicationResponse,
    ApplicationListResponse,
    EmployerApplicationResponse,
    EmployerApplicationListResponse,
    RecruitmentSummaryResponse,
)

__all__ += [
    "ApplicationStatus",
    "EmployerApplicationStatus",
    "ApplicationCreateRequest",
    "ApplicationReviewRequest",
    "ApplicationResponse",
    "ApplicationListResponse",
    "EmployerApplicationResponse",
    "EmployerApplicationListResponse",
    "RecruitmentSummaryResponse",
]

from app.schemas.engagement import (
    InteractionType,
    ClientInteractionType,
    InteractionSource,
    NotificationType,
    InteractionCreateRequest,
    SavedJobResponse,
    SavedJobListResponse,
    SavedJobStateResponse,
    InteractionResponse,
    InteractionListResponse,
    NotificationResponse,
    NotificationListResponse,
    NotificationReadRequest,
    UnreadCountResponse,
    NotificationBulkReadResponse,
)

__all__ += [
    "InteractionType",
    "ClientInteractionType",
    "InteractionSource",
    "NotificationType",
    "InteractionCreateRequest",
    "SavedJobResponse",
    "SavedJobListResponse",
    "SavedJobStateResponse",
    "InteractionResponse",
    "InteractionListResponse",
    "NotificationResponse",
    "NotificationListResponse",
    "NotificationReadRequest",
    "UnreadCountResponse",
    "NotificationBulkReadResponse",
]

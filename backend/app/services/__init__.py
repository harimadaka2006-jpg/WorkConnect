
from app.services.auth_service import AuthService

from app.services.exceptions import (
    AuthServiceError,
    DuplicateAccountError,
    InvalidCredentialsError,
    InactiveAccountError,
    InvalidRefreshTokenError,
    RefreshTokenReuseError,
    UserNotFoundError,
)


from app.services.profile_service import (
    ProfileService,
)

from app.services.exceptions import (
    ProfileServiceError,
    ProfileUserNotFoundError,
    ProfileInactiveAccountError,
    ProfileNotFoundError,
    DuplicatePhoneError,
)


__all__ = [
    "AuthService",
    "AuthServiceError",
    "DuplicateAccountError",
    "InvalidCredentialsError",
    "InactiveAccountError",
    "InvalidRefreshTokenError",
    "RefreshTokenReuseError",
    "UserNotFoundError",
]


__all__ += [
    "ProfileService",
    "ProfileServiceError",
    "ProfileUserNotFoundError",
    "ProfileInactiveAccountError",
    "ProfileNotFoundError",
    "DuplicatePhoneError",
]


from app.services.skill_service import (
    SkillService,
)

from app.services.exceptions import (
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


__all__ += [
    "SkillService",
    "SkillServiceError",
    "SkillNotFoundError",
    "DuplicateSkillError",
    "SkillInUseError",
    "SkillPermissionError",
    "SkillUserNotFoundError",
    "SkillInactiveAccountError",
    "DuplicateUserSkillError",
    "UserSkillNotFoundError",
]


from app.services.job_lifecycle import (
    JobLifecycle,
    JobEditPlan,
    ALLOWED_JOB_TRANSITIONS,
    TERMINAL_JOB_STATUSES,
    EDITABLE_JOB_STATUSES,
)

from app.services.exceptions import (
    JobServiceError,
    JobNotFoundError,
    JobPermissionError,
    JobInactiveEmployerError,
    JobInvalidTransitionError,
    JobNotApprovedError,
    JobExpiredError,
    JobNotEditableError,
    JobNotAvailableError,
    JobPublicationError,
)
__all__ += [
    # Job lifecycle
    "JobLifecycle",
    "JobEditPlan",
    "ALLOWED_JOB_TRANSITIONS",
    "TERMINAL_JOB_STATUSES",
    "EDITABLE_JOB_STATUSES",

    # Job exceptions
    "JobServiceError",
    "JobNotFoundError",
    "JobPermissionError",
    "JobInactiveEmployerError",
    "JobInvalidTransitionError",
    "JobNotApprovedError",
    "JobExpiredError",
    "JobNotEditableError",
    "JobNotAvailableError",
    "JobPublicationError",
]

from app.services.job_service import (
    JobService,
)

from app.services.exceptions import (
    JobEmployerNotFoundError,
)

__all__ += [
    "JobService",
    "JobEmployerNotFoundError",
]

from app.services.exceptions import (
    JobStaleContentError,
    JobModerationConflictError,
)

__all__ += [
    "JobStaleContentError",
    "JobModerationConflictError",
]

from app.services.application_service import (
    ApplicationService,
)

from app.services.application_lifecycle import (
    ApplicationLifecycle,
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

__all__ += [
    "ApplicationService",
    "ApplicationLifecycle",
    "ApplicationServiceError",
    "ApplicationNotFoundError",
    "ApplicationJobNotFoundError",
    "ApplicationAccountNotFoundError",
    "ApplicationPermissionError",
    "ApplicationInactiveAccountError",
    "DuplicateApplicationError",
    "SelfApplicationError",
    "ApplicationUnavailableError",
    "ApplicationInvalidTransitionError",
    "RecruitmentCapacityError",
]

from app.services.engagement_service import (
    EngagementService,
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

__all__ += [
    "EngagementService",
    "EngagementServiceError",
    "EngagementAccountNotFoundError",
    "EngagementInactiveAccountError",
    "EngagementJobNotFoundError",
    "NotificationNotFoundError",
    "EngagementPermissionError",
    "InvalidInteractionError",
]
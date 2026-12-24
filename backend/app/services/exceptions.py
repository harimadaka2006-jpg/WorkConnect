
class AuthServiceError(Exception):
    pass


class DuplicateAccountError(AuthServiceError):
    pass


class InvalidCredentialsError(AuthServiceError):
    pass


class InactiveAccountError(AuthServiceError):
    pass


class InvalidRefreshTokenError(AuthServiceError):
    pass


class RefreshTokenReuseError(AuthServiceError):
    pass


class UserNotFoundError(AuthServiceError):
    pass


class InvalidResetCodeError(AuthServiceError):
    pass


class PasswordResetNotFoundError(AuthServiceError):
    pass


class EmailNotVerifiedError(AuthServiceError):
    pass


class EmailSendingOffError(AuthServiceError):
    pass


class IncorrectPasswordError(AuthServiceError):
    pass


# ========================================
# Profile service exceptions
# ========================================

class ProfileServiceError(Exception):
    """Base exception for profile operations."""
    pass


class ProfileUserNotFoundError(ProfileServiceError):
    """The requested user does not exist."""
    pass


class ProfileInactiveAccountError(ProfileServiceError):
    """The user's account is inactive."""
    pass


class ProfileNotFoundError(ProfileServiceError):
    """The user's profile does not exist."""
    pass


class DuplicatePhoneError(ProfileServiceError):
    """The phone number belongs to another user."""
    pass


class ProfilePhotoNotFoundError(ProfileServiceError):
    """The user has no profile photo."""
    pass


class InvalidProfilePhotoError(ProfileServiceError):
    """The uploaded file cannot be used as a profile photo."""
    pass

# ========================================
# Skill service exceptions
# ========================================

class SkillServiceError(Exception):
    """Base exception for skill operations."""
    pass


class SkillNotFoundError(SkillServiceError):
    """The requested catalogue skill does not exist."""
    pass


class DuplicateSkillError(SkillServiceError):
    """A skill with this name already exists."""
    pass


class SkillInUseError(SkillServiceError):
    """The skill is currently assigned to users."""
    pass


class SkillPermissionError(SkillServiceError):
    """The user lacks permission for this operation."""
    pass


class SkillUserNotFoundError(SkillServiceError):
    """The requested user does not exist."""
    pass


class SkillInactiveAccountError(SkillServiceError):
    """The user's account is inactive."""
    pass


class DuplicateUserSkillError(SkillServiceError):
    """The user already possesses this skill."""
    pass


class UserSkillNotFoundError(SkillServiceError):
    """The skill is not assigned to this user."""
    pass

# ========================================
# Job service exceptions
# ========================================

class JobServiceError(Exception):
    """Base exception for job management."""


class JobNotFoundError(JobServiceError):
    pass


class JobPermissionError(JobServiceError):
    pass


class JobInactiveEmployerError(JobServiceError):
    pass


class JobInvalidTransitionError(JobServiceError):
    pass


class JobNotApprovedError(JobServiceError):
    pass


class JobExpiredError(JobServiceError):
    pass


class JobNotEditableError(JobServiceError):
    pass


class JobNotAvailableError(JobServiceError):
    pass


class JobPublicationError(JobServiceError):
    pass
class JobEmployerNotFoundError(JobServiceError):
    pass

class JobStaleContentError(JobServiceError):
    pass


class JobModerationConflictError(JobServiceError):
    pass

class ApplicationServiceError(Exception):
    pass


class ApplicationNotFoundError(ApplicationServiceError):
    pass


class ApplicationJobNotFoundError(ApplicationServiceError):
    pass


class ApplicationAccountNotFoundError(ApplicationServiceError):
    pass


class ApplicationPermissionError(ApplicationServiceError):
    pass


class ApplicationInactiveAccountError(ApplicationServiceError):
    pass


class DuplicateApplicationError(ApplicationServiceError):
    pass


class SelfApplicationError(ApplicationServiceError):
    pass


class ApplicationUnavailableError(ApplicationServiceError):
    pass


class ApplicationInvalidTransitionError(ApplicationServiceError):
    pass


class RecruitmentCapacityError(ApplicationServiceError):
    pass

class EngagementServiceError(Exception):
    pass


class EngagementAccountNotFoundError(
    EngagementServiceError
):
    pass


class EngagementInactiveAccountError(
    EngagementServiceError
):
    pass


class EngagementJobNotFoundError(
    EngagementServiceError
):
    pass


class NotificationNotFoundError(
    EngagementServiceError
):
    pass


class EngagementPermissionError(
    EngagementServiceError
):
    pass


class InvalidInteractionError(
    EngagementServiceError
):
    pass
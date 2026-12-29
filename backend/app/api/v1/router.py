
from fastapi import APIRouter

from app.api.v1.endpoints.auth import (
    router as auth_router,
)

from app.api.v1.endpoints.users import (
    router as users_router,
)

from app.api.v1.endpoints.profiles import (
    router as profiles_router,
)

from app.api.v1.endpoints.skills import (
    router as skills_router,
)

from app.api.v1.endpoints.admin_skills import (
    router as admin_skills_router,
)

from app.api.v1.endpoints.jobs import (
    router as jobs_router,
)

from app.api.v1.endpoints.admin_jobs import (
    router as admin_jobs_router,
)


api_router = APIRouter(prefix="/api/v1")


# Authentication
api_router.include_router(auth_router)

# Administrator password resets
from app.api.v1.endpoints.admin_password_resets import (
    router as admin_password_resets_router,
    email_verifications_router,
)
api_router.include_router(admin_password_resets_router)
api_router.include_router(email_verifications_router)

# User management
api_router.include_router(users_router)

# Profile management
api_router.include_router(profiles_router)

# Skills catalogue
api_router.include_router(skills_router)

# Administrator skills management
api_router.include_router(admin_skills_router)

# Job management
api_router.include_router(jobs_router)

# Administrator job moderation
api_router.include_router(admin_jobs_router)

from app.api.v1.endpoints.applications import (
    router as applications_router,
)
api_router.include_router(applications_router)

from app.api.v1.endpoints.engagement import (
    router as engagement_router,
)

api_router.include_router(engagement_router)

# Phase 2.8: marketplace AI
from app.api.v1.endpoints.ai import router as ai_router
api_router.include_router(ai_router)

# Privacy choices
from app.api.v1.endpoints.privacy import router as privacy_router
api_router.include_router(privacy_router)

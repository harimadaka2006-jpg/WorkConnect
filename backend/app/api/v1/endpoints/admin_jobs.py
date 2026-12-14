
from fastapi import (
    APIRouter,
    Depends,
    Query,
)

from app.api.dependencies import (
    AdminUser,
    JobServiceDependency,
    JobPathId,
    prevent_private_caching,
)

from app.schemas.job import (
    JobResponse,
    JobModerationRequest,
    EmployerJobListResponse,
    JobStatus,
    ModerationStatus,
)


router = APIRouter(
    prefix="/admin/jobs",
    tags=["Admin - Job Moderation"],
    dependencies=[
        Depends(prevent_private_caching)
    ],
)


# ========================================
# Administrator job listings
# ========================================

@router.get(
    "",
    response_model=EmployerJobListResponse,
)
def list_admin_jobs(
    admin: AdminUser,
    service: JobServiceDependency,
    status: JobStatus | None = None,
    moderation_status: ModerationStatus | None = None,
    page: int = Query(
        default=1,
        ge=1,
        le=1000000,
    ),
    page_size: int = Query(
        default=20,
        ge=1,
        le=100,
    ),
):

    return service.list_admin_jobs(
        admin.id,
        status=status,
        moderation_status=moderation_status,
        page=page,
        page_size=page_size,
    )


# ========================================
# Administrator job details
# ========================================

@router.get(
    "/{job_id}",
    response_model=JobResponse,
)
def get_admin_job(
    job_id: JobPathId,
    admin: AdminUser,
    service: JobServiceDependency,
):

    return service.get_admin_job(
        admin.id,
        job_id,
    )


# ========================================
# Approve, flag or reject job
# ========================================

@router.patch(
    "/{job_id}/moderation",
    response_model=JobResponse,
)
def moderate_job(
    job_id: JobPathId,
    request: JobModerationRequest,
    admin: AdminUser,
    service: JobServiceDependency,
):

    return service.moderate_job(
        admin.id,
        job_id,
        request,
    )

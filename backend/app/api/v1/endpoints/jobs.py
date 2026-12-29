
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    Query,
    status,
)

from app.api.dependencies import (
    CurrentUser,
    OptionalUser,
    JobServiceDependency,
    JobPathId,
    prevent_private_caching,
)

from app.schemas.job import (
    JobCreateRequest,
    JobUpdateRequest,
    JobPublishRequest,
    JobStatusUpdateRequest,
    JobSearchRequest,
    JobResponse,
    JobPublicResponse,
    JobListResponse,
    EmployerJobListResponse,
    JobStatus,
    ModerationStatus,
)


router = APIRouter(
    prefix="/jobs",
    tags=["Jobs"],
)


private_dependencies = [
    Depends(prevent_private_caching)
]


# ========================================
# Create job
# ========================================

@router.post(
    "",
    response_model=JobResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=private_dependencies,
)
def create_job(
    request: JobCreateRequest,
    current_user: CurrentUser,
    service: JobServiceDependency,
):

    return service.create_job(
        current_user.id,
        request,
    )


# ========================================
# Public search
# ========================================

@router.get(
    "",
    response_model=JobListResponse,
)
def list_public_jobs(
    filters: Annotated[
        JobSearchRequest,
        Query(),
    ],
    service: JobServiceDependency,
    current_user: OptionalUser,
):

    return service.list_public_jobs(
        filters,
        viewer_id=current_user.id if current_user else None,
    )


# ========================================
# Employer job listings
# ========================================

@router.get(
    "/me",
    response_model=EmployerJobListResponse,
    dependencies=private_dependencies,
)
def list_my_jobs(
    current_user: CurrentUser,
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

    return service.list_employer_jobs(
        current_user.id,
        status=status,
        moderation_status=moderation_status,
        page=page,
        page_size=page_size,
    )


# ========================================
# Employer job details
# ========================================

@router.get(
    "/me/{job_id}",
    response_model=JobResponse,
    dependencies=private_dependencies,
)
def get_my_job(
    job_id: JobPathId,
    current_user: CurrentUser,
    service: JobServiceDependency,
):

    return service.get_job(
        current_user.id,
        job_id,
    )


# ========================================
# Update job
# ========================================

@router.patch(
    "/me/{job_id}",
    response_model=JobResponse,
    dependencies=private_dependencies,
)
def update_job(
    job_id: JobPathId,
    request: JobUpdateRequest,
    current_user: CurrentUser,
    service: JobServiceDependency,
):

    return service.update_job(
        current_user.id,
        job_id,
        request,
    )


# ========================================
# Publish job
# ========================================

@router.post(
    "/me/{job_id}/publish",
    response_model=JobResponse,
    dependencies=private_dependencies,
)
def publish_job(
    job_id: JobPathId,
    request: JobPublishRequest,
    current_user: CurrentUser,
    service: JobServiceDependency,
):

    return service.publish_job(
        current_user.id,
        job_id,
        request,
    )


# ========================================
# Close or cancel job
# ========================================

@router.patch(
    "/me/{job_id}/status",
    response_model=JobResponse,
    dependencies=private_dependencies,
)
def change_job_status(
    job_id: JobPathId,
    request: JobStatusUpdateRequest,
    current_user: CurrentUser,
    service: JobServiceDependency,
):

    return service.change_job_status(
        current_user.id,
        job_id,
        request,
    )


# ========================================
# Public job details
# Keep this dynamic route last.
# ========================================

@router.get(
    "/{job_id}",
    response_model=JobPublicResponse,
)
def get_public_job(
    job_id: JobPathId,
    service: JobServiceDependency,
):

    return service.get_public_job(
        job_id
    )

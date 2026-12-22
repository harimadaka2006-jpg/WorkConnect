
from fastapi import (
    APIRouter,
    Depends,
    Query,
    status,
)

from app.api.dependencies import (
    CurrentUser,
    JobPathId,
    ApplicationPathId,
    ApplicationServiceDependency,
    prevent_private_caching,
)

from app.schemas.application import (
    ApplicationCreateRequest,
    ApplicationReviewRequest,
    ApplicationResponse,
    ApplicationListResponse,
    EmployerApplicationResponse,
    EmployerApplicationListResponse,
    ApplicationStatus,
    RecruitmentSummaryResponse,
)


router = APIRouter(
    tags=["Applications and Recruitment"],
    dependencies=[
        Depends(prevent_private_caching)
    ],
)


# ========================================
# Worker applies for a job
# ========================================

@router.post(
    "/jobs/{job_id}/applications",
    response_model=ApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
def apply_for_job(
    job_id: JobPathId,
    request: ApplicationCreateRequest,
    current_user: CurrentUser,
    service: ApplicationServiceDependency,
):

    return service.apply_for_job(
        current_user.id,
        job_id,
        request,
    )


# ========================================
# Worker application history
# ========================================

@router.get(
    "/applications/me",
    response_model=ApplicationListResponse,
)
def list_my_applications(
    current_user: CurrentUser,
    service: ApplicationServiceDependency,
    status: ApplicationStatus | None = None,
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

    return service.list_my_applications(
        current_user.id,
        status=status,
        page=page,
        page_size=page_size,
    )


# ========================================
# Worker application details
# ========================================

@router.get(
    "/applications/me/{application_id}",
    response_model=ApplicationResponse,
)
def get_my_application(
    application_id: ApplicationPathId,
    current_user: CurrentUser,
    service: ApplicationServiceDependency,
):

    return service.get_my_application(
        current_user.id,
        application_id,
    )


# ========================================
# Worker withdraws application
# ========================================

@router.post(
    "/applications/me/{application_id}/withdraw",
    response_model=ApplicationResponse,
)
def withdraw_application(
    application_id: ApplicationPathId,
    current_user: CurrentUser,
    service: ApplicationServiceDependency,
):

    return service.withdraw_application(
        current_user.id,
        application_id,
    )


# ========================================
# Employer lists applicants
# ========================================

@router.get(
    "/jobs/me/{job_id}/applications",
    response_model=EmployerApplicationListResponse,
)
def list_job_applications(
    job_id: JobPathId,
    current_user: CurrentUser,
    service: ApplicationServiceDependency,
    status: ApplicationStatus | None = None,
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

    return service.list_job_applications(
        current_user.id,
        job_id,
        status=status,
        page=page,
        page_size=page_size,
    )


# ========================================
# Employer views application
# ========================================

@router.get(
    "/jobs/me/{job_id}/applications/{application_id}",
    response_model=EmployerApplicationResponse,
)
def get_job_application(
    job_id: JobPathId,
    application_id: ApplicationPathId,
    current_user: CurrentUser,
    service: ApplicationServiceDependency,
):

    return service.get_job_application(
        current_user.id,
        job_id,
        application_id,
    )


# ========================================
# Employer reviews application
# ========================================

@router.patch(
    "/jobs/me/{job_id}/applications/"
    "{application_id}/review",
    response_model=EmployerApplicationResponse,
)
def review_application(
    job_id: JobPathId,
    application_id: ApplicationPathId,
    request: ApplicationReviewRequest,
    current_user: CurrentUser,
    service: ApplicationServiceDependency,
):

    return service.review_application(
        current_user.id,
        job_id,
        application_id,
        request,
    )


# ========================================
# Employer recruitment dashboard
# ========================================

@router.get(
    "/jobs/me/{job_id}/recruitment",
    response_model=RecruitmentSummaryResponse,
)
def get_recruitment_summary(
    job_id: JobPathId,
    current_user: CurrentUser,
    service: ApplicationServiceDependency,
):

    return service.get_recruitment_summary(
        current_user.id,
        job_id,
    )

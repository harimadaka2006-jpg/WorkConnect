
from fastapi import (
    APIRouter,
    Depends,
    Query,
    status,
)

from app.api.dependencies import (
    CurrentUser,
    JobPathId,
    NotificationPathId,
    EngagementServiceDependency,
    prevent_private_caching,
)

from app.schemas.engagement import (
    InteractionType,
    InteractionCreateRequest,
    InteractionResponse,
    InteractionListResponse,
    SavedJobStateResponse,
    SavedJobListResponse,
    NotificationType,
    NotificationResponse,
    NotificationListResponse,
    NotificationReadRequest,
    UnreadCountResponse,
    NotificationBulkReadResponse,
)

from app.schemas.training import ShownListId


router = APIRouter(
    dependencies=[
        Depends(prevent_private_caching)
    ],
)


# ========================================
# Saved jobs
# ========================================

@router.put(
    "/saved-jobs/{job_id}",
    response_model=SavedJobStateResponse,
    tags=["Saved Jobs"],
)
def save_job(
    job_id: JobPathId,
    current_user: CurrentUser,
    service: EngagementServiceDependency,
    shown_list_id: ShownListId | None = None,
):

    return service.save_job(
        current_user.id,
        job_id,
        shown_list_id,
    )


@router.delete(
    "/saved-jobs/{job_id}",
    response_model=SavedJobStateResponse,
    tags=["Saved Jobs"],
)
def unsave_job(
    job_id: JobPathId,
    current_user: CurrentUser,
    service: EngagementServiceDependency,
):

    return service.unsave_job(
        current_user.id,
        job_id,
    )


@router.get(
    "/saved-jobs",
    response_model=SavedJobListResponse,
    tags=["Saved Jobs"],
)
def list_saved_jobs(
    current_user: CurrentUser,
    service: EngagementServiceDependency,
    available_only: bool = False,
    page: int = Query(
        default=1, ge=1, le=1000000
    ),
    page_size: int = Query(
        default=20, ge=1, le=100
    ),
):

    return service.list_saved_jobs(
        current_user.id,
        available_only=available_only,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/saved-jobs/{job_id}",
    response_model=SavedJobStateResponse,
    tags=["Saved Jobs"],
)
def get_saved_state(
    job_id: JobPathId,
    current_user: CurrentUser,
    service: EngagementServiceDependency,
):

    return service.get_saved_state(
        current_user.id,
        job_id,
    )


# ========================================
# Interaction tracking
# ========================================

@router.post(
    "/interactions",
    response_model=InteractionResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Interactions"],
)
def record_interaction(
    request: InteractionCreateRequest,
    current_user: CurrentUser,
    service: EngagementServiceDependency,
):

    return service.record_interaction(
        current_user.id,
        request,
    )


@router.get(
    "/interactions/me",
    response_model=InteractionListResponse,
    tags=["Interactions"],
)
def list_my_interactions(
    current_user: CurrentUser,
    service: EngagementServiceDependency,
    interaction_type: InteractionType | None = None,
    page: int = Query(
        default=1, ge=1, le=1000000
    ),
    page_size: int = Query(
        default=20, ge=1, le=100
    ),
):

    return service.list_interactions(
        current_user.id,
        interaction_type=interaction_type,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/interactions/me/search-history",
    response_model=InteractionListResponse,
    tags=["Interactions"],
)
def list_search_history(
    current_user: CurrentUser,
    service: EngagementServiceDependency,
    page: int = Query(
        default=1, ge=1, le=1000000
    ),
    page_size: int = Query(
        default=20, ge=1, le=100
    ),
):

    return service.list_interactions(
        current_user.id,
        searches_only=True,
        page=page,
        page_size=page_size,
    )


# ========================================
# Notification listing
# ========================================

@router.get(
    "/notifications",
    response_model=NotificationListResponse,
    tags=["Notifications"],
)
def list_notifications(
    current_user: CurrentUser,
    service: EngagementServiceDependency,
    unread_only: bool = False,
    notification_type: NotificationType | None = None,
    page: int = Query(
        default=1, ge=1, le=1000000
    ),
    page_size: int = Query(
        default=20, ge=1, le=100
    ),
):

    return service.list_notifications(
        current_user.id,
        unread_only=unread_only,
        notification_type=notification_type,
        page=page,
        page_size=page_size,
    )


# Keep static routes before dynamic ID routes.

@router.get(
    "/notifications/unread-count",
    response_model=UnreadCountResponse,
    tags=["Notifications"],
)
def get_unread_count(
    current_user: CurrentUser,
    service: EngagementServiceDependency,
):

    return service.get_unread_count(
        current_user.id
    )


@router.post(
    "/notifications/read-all",
    response_model=NotificationBulkReadResponse,
    tags=["Notifications"],
)
def mark_all_notifications_read(
    current_user: CurrentUser,
    service: EngagementServiceDependency,
):

    return service.mark_all_notifications_read(
        current_user.id
    )


@router.get(
    "/notifications/{notification_id}",
    response_model=NotificationResponse,
    tags=["Notifications"],
)
def get_notification(
    notification_id: NotificationPathId,
    current_user: CurrentUser,
    service: EngagementServiceDependency,
):

    return service.get_notification(
        current_user.id,
        notification_id,
    )


@router.patch(
    "/notifications/{notification_id}/read",
    response_model=NotificationResponse,
    tags=["Notifications"],
)
def set_notification_read_state(
    notification_id: NotificationPathId,
    request: NotificationReadRequest,
    current_user: CurrentUser,
    service: EngagementServiceDependency,
):

    return service.set_notification_read_state(
        current_user.id,
        notification_id,
        is_read=request.is_read,
    )

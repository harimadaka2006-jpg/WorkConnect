from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import (
    CurrentUser,
    DatabaseSession,
    prevent_private_caching,
)

from app.schemas.training import (
    TrainingConsentRequest,
    TrainingConsentResponse,
)

from app.services.training_data_service import TrainingDataService


router = APIRouter(
    prefix="/privacy",
    tags=["Privacy"],
    dependencies=[
        Depends(prevent_private_caching)
    ],
)


@router.get(
    "/training-consent",
    response_model=TrainingConsentResponse,
    summary="Whether my searches may be kept to improve the AI",
)
def get_training_consent(
    current_user: CurrentUser,
    db: DatabaseSession,
):

    return TrainingDataService(db).get_consent(current_user.id)


@router.put(
    "/training-consent",
    response_model=TrainingConsentResponse,
    summary="Allow or stop keeping my searches; stopping deletes them",
)
def set_training_consent(
    request: TrainingConsentRequest,
    current_user: CurrentUser,
    db: DatabaseSession,
):

    result = TrainingDataService(db).set_consent(current_user.id, request)

    if result is None:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The privacy notice has changed. Reload the page.",
        )

    return result

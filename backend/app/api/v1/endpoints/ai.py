"""Authenticated marketplace-facing AI endpoints."""
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool
from app.api.dependencies import (DatabaseSession, CurrentUser, AdminUser, JobPathId, prevent_private_caching)
from app.ai.client import AIError, Health, MAX_AUDIO
from app.schemas.ai import (AISearchRequest, AIFilters, AIClassifyRequest, AIResults,
                            VoiceFilters, VoiceResults, ClassificationResponse, ScreeningResponse)
from app.services.ai_service import AIService

router = APIRouter(tags=['Marketplace AI'], dependencies=[Depends(prevent_private_caching)])


def get_ai_service(db: DatabaseSession) -> AIService:
    return AIService(db)


AIServiceDependency = Annotated[AIService, Depends(get_ai_service)]


def invoke(method, *args, **kwargs):
    try:
        return method(*args, **kwargs)
    except AIError as exc:
        raise HTTPException(exc.status, str(exc), headers={'Cache-Control':'no-store'}) from exc


@router.get('/ai/health', response_model=Health)
def health(current_user: CurrentUser, service: AIServiceDependency):
    return invoke(service.health, current_user.id)


@router.post('/ai/search', response_model=AIResults)
def search(request: AISearchRequest, current_user: CurrentUser, service: AIServiceDependency):
    return invoke(service.search, current_user.id, request)


@router.post('/ai/recommendations', response_model=AIResults)
def recommend(request: AIFilters, current_user: CurrentUser, service: AIServiceDependency):
    return invoke(service.recommend, current_user.id, request)


@router.post('/ai/classify', response_model=ClassificationResponse)
def classify(request: AIClassifyRequest, current_user: CurrentUser, service: AIServiceDependency):
    return invoke(service.classify, current_user.id, request)


@router.post('/admin/jobs/{job_id}/screen', response_model=ScreeningResponse)
def screen(job_id: JobPathId, current_user: AdminUser, service: AIServiceDependency):
    return invoke(service.screen, current_user.id, job_id)


@router.post('/ai/voice-search', response_model=VoiceResults)
async def voice_search(request: Request, current_user: CurrentUser,
                       service: AIServiceDependency, filters: Annotated[VoiceFilters, Query()]):
    # Raw audio body; no extra multipart dependency in backend environment.
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload)+len(chunk) > MAX_AUDIO:
            raise HTTPException(413, 'Audio exceeds 10 MiB')
        payload.extend(chunk)
    if not payload:
        raise HTTPException(400, 'Empty audio')
    search_filters = AIFilters.model_validate(filters.model_dump(exclude={'language'}))
    return await run_in_threadpool(invoke, service.voice_search, current_user.id,
                                   bytes(payload), search_filters, filters.language)

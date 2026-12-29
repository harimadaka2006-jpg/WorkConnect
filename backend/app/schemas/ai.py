from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator
from app.schemas.job import JobPublicResponse, JobResponse
from app.schemas.training import ShownListId
from app.ai.client import Classification, Screening, Hit


class AIRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class AIFilters(AIRequest):
    top_k: int = Field(default=10, ge=1, le=30)
    wage_type: Literal['hourly','daily','monthly'] | None = None
    min_wage: float | None = Field(default=None, ge=0, le=9999999999.99)
    category: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    radius_km: float | None = Field(default=None, gt=0, le=10000)

    @field_validator('category','city','state',mode='before')
    @classmethod
    def strip_text(cls, value):
        return value.strip() or None if isinstance(value,str) else value

    @model_validator(mode='after')
    def check_filters(self):
        if self.min_wage is not None and self.wage_type is None:
            raise ValueError('Minimum wage requires wage_type')
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError('Both coordinates required')
        if self.radius_km is not None and self.latitude is None:
            raise ValueError('Radius requires coordinates')
        return self

    def geo(self):
        return dict(latitude=self.latitude, longitude=self.longitude, radius_km=self.radius_km)


class AISearchRequest(AIFilters):
    query: str = Field(min_length=1, max_length=500)

    @field_validator('query')
    @classmethod
    def clean_query(cls, value):
        value = ' '.join(value.split())
        if not value:
            raise ValueError('Query cannot be blank')
        return value


class AIClassifyRequest(AIRequest):
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(default='', max_length=5000)

    @field_validator('title')
    @classmethod
    def title_required(cls, value):
        if not value.strip():
            raise ValueError('Title cannot be blank')
        return value.strip()


class RankedJob(BaseModel):
    job: JobPublicResponse
    ranking_score: float
    semantic_similarity: float | None = None
    bm25_score: float | None = None
    reranker_score: float | None = None
    distance_km: float | None = None
    content_score: float | None = None
    collaborative_score: float | None = None
    # Recommendations only: linked to this person's skills or activity. None when
    # nothing is known about them yet, and in search results.
    related: bool | None = None


class AIResults(BaseModel):
    items: list[RankedJob]
    count: int
    indexed_candidates: int
    unindexed_candidates: int
    normalized_query: str | None = None
    # Set only when this list was saved with the person's permission.
    shown_list_id: ShownListId | None = None


class VoiceResults(AIResults):
    transcript: str
    language: str
    speech_model: str


class ClassificationResponse(Classification):
    suggested_marketplace_category: str | None = None
    advisory_only: bool = True


class ScreeningResponse(BaseModel):
    job: JobResponse
    screening: Screening
    score_explanation: str = 'Normalized rule score (rule_score / 13), not a fraud probability.'


class VoiceFilters(AIFilters):
    language: Literal['en','te','hi','auto'] = 'en'

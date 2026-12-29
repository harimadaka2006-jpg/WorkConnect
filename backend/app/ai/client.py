"""Bounded internal HTTP client; never sends credentials or PII to external hosts."""
import os
import math
import struct
from threading import BoundedSemaphore

_AI_SLOTS = BoundedSemaphore(2)
import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from typing import Literal

MODEL_NAME = 'intfloat/multilingual-e5-small'
MODEL_VERSION = 'marketplace-e5-v1-title-description-256'
DIMENSION = 384
MAX_JOBS = 1000
MAX_AUDIO = 10 * 1024 * 1024


class AIError(Exception):
    def __init__(self, message='AI service unavailable', status=503):
        super().__init__(message)
        self.status = status


class AIOffline(AIError):
    """Nothing is listening: the AI service is stopped or still loading its models."""


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class Hit(Contract):
    id: int = Field(strict=True, gt=0)
    content_hash: str = Field(pattern=r'^[0-9a-f]{64}$')
    ranking_score: float
    semantic_similarity: float | None = None
    bm25_score: float | None = None
    reranker_score: float | None = Field(default=None, ge=0, le=1)
    distance_km: float | None = Field(default=None, ge=0)
    content_score: float | None = None
    collaborative_score: float | None = Field(default=None, ge=0, le=1)
    related: bool | None = None


class Ranking(Contract):
    hits: list[Hit] = Field(max_length=30)
    normalized_query: str | None = None


class Embeddings(Contract):
    model_name: Literal[MODEL_NAME]
    model_version: Literal[MODEL_VERSION]
    dimension: Literal[384]
    vectors: list[list[float]] = Field(min_length=1, max_length=32)


class Health(Contract):
    status: Literal['ok']
    model_name: Literal[MODEL_NAME]
    model_version: Literal[MODEL_VERSION]
    dimension: Literal[384]
    device: str
    reranker_device: str
    whisper_loaded: bool
    cuda_allocated_mib: float | None = Field(default=None, ge=0)
    cuda_reserved_mib: float | None = Field(default=None, ge=0)
    cuda_peak_allocated_mib: float | None = Field(default=None, ge=0)
    cuda_peak_reserved_mib: float | None = Field(default=None, ge=0)


class Classification(Contract):
    category: str = Field(min_length=1, max_length=100)
    similarity: float | None = Field(default=None, ge=-1.00001, le=1.00001)
    method: Literal['occupation_rules','conflicting_rules','semantic_fallback']
    needs_confirmation: bool
    evidence: dict[str, list[str]]


class Flag(Contract):
    code: Literal['upfront_payment','credential_request','income_claim','pressure_tactic','repeated_post']
    weight: int = Field(gt=0, le=5)
    evidence: str


class Screening(Contract):
    review_priority: Literal['no_flag','review','high_review']
    rule_score: int = Field(ge=0, le=13)
    flags: list[Flag] = Field(max_length=5)


class Transcript(Contract):
    transcript: str = Field(max_length=500)
    language: str = Field(min_length=1, max_length=16)
    speech_model: Literal['whisper-small','indic-conformer-rnnt']


def pack_vector(vector):
    if len(vector) != DIMENSION or not all(math.isfinite(v) for v in vector):
        raise ValueError('Invalid embedding')
    if not math.isclose(math.sqrt(sum(v*v for v in vector)), 1., abs_tol=.01):
        raise ValueError('Embedding must be normalized')
    return struct.pack('<384f', *vector)


def unpack_vector(data):
    if len(data) != 4*DIMENSION:
        raise ValueError('Invalid embedding length')
    vector = list(struct.unpack('<384f', data))
    pack_vector(vector)
    return vector


class AIClient:
    def __init__(self, transport=None):
        # Fixed loopback URL: no user-controlled URL or proxy routing.
        self.base_url = 'http://127.0.0.1:8002'
        self.transport = transport

    def _request(self, method, path, contract, **kwargs):
        if not _AI_SLOTS.acquire(blocking=False):
            raise AIError('AI service busy; retry later', 503)
        try:
            return self._request_admitted(method, path, contract, **kwargs)
        finally:
            _AI_SLOTS.release()

    def _request_admitted(self, method, path, contract, **kwargs):
        token = os.getenv('MARKETPLACE_AI_TOKEN', '')
        if len(token) < 32:
            raise AIError('AI service is not configured')
        try:
            with httpx.Client(base_url=self.base_url, timeout=httpx.Timeout(180., connect=3.), trust_env=False, follow_redirects=False, transport=self.transport, headers={'X-AI-Token':token}) as client:
                response = client.request(method, path, **kwargs)
                if path == '/transcribe' and response.status_code in (400, 413, 422):
                    raise AIError('Invalid audio or transcription failed', response.status_code)
                response.raise_for_status()
                return contract.model_validate(response.json())
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise AIOffline() from exc
        except (httpx.HTTPError, ValueError, ValidationError) as exc:
            raise AIError() from exc

    def health(self):
        return self._request('GET','/health',Health)

    def embed(self, text):
        result = self._request('POST','/embed',Embeddings,json={'texts':[text],'query':False})
        try:
            if len(result.vectors) != 1:
                raise ValueError('Wrong vector count')
            return pack_vector(result.vectors[0])
        except ValueError as exc:
            raise AIError('Invalid model embedding') from exc

    def rank(self, body):
        return self._request('POST','/rank',Ranking,json=body)

    def recommend(self, body):
        return self._request('POST','/recommend',Ranking,json=body)

    def classify(self, title, description):
        return self._request('POST','/classify',Classification,json={'title':title,'description':description})

    def risk(self, title, description, prior):
        result = self._request('POST','/risk-check',Screening,json={'title':title,'description':description,'recent_same_author_posts':prior})
        weights = {'upfront_payment':3,'credential_request':5,'income_claim':2,'pressure_tactic':1,'repeated_post':2}
        if (len({f.code for f in result.flags}) != len(result.flags)
            or any(f.weight != weights[f.code] for f in result.flags)
            or result.rule_score != sum(f.weight for f in result.flags)
            or result.review_priority != ('high_review' if result.rule_score >= 5 else 'review' if result.rule_score else 'no_flag')):
            raise AIError('Invalid screening response')
        return result

    def transcribe(self, audio, language):
        return self._request('POST','/transcribe',Transcript,params={'language':language},content=audio,headers={'Content-Type':'application/octet-stream'})

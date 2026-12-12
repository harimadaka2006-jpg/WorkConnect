"""Local prototype API. Run uvicorn unified_api:app --host 127.0.0.1 --port 8000.
Requires existing engine, rerank_search, occupation_search, feed_v2, feed_v3,
voice_search and risk_screen modules. No authentication: trusted local use only.
"""
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from threading import Lock
from io import BytesIO
import os

from fastapi import FastAPI, HTTPException, Request, File, Form, UploadFile
from pydantic import BaseModel, Field, model_validator
from job_ai_engine.api.legacy_api import Filters, Feed, Job, Event
from job_ai_engine.core.engine import JobEngine, CATEGORIES
from job_ai_engine.classification.classify_v2 import classify_v2
from job_ai_engine.search.rerank_search import RelevanceModel, RerankedSearch
from job_ai_engine.search.occupation_search import normalize, select
from job_ai_engine.recommendation.feed_v3 import recommend_v3
from job_ai_engine.voice.voice_search import transcribe
from job_ai_engine.moderation.risk_screen import screen_post
from job_ai_engine.voice.indic_client import transcribe_indic, IndicUnavailable, IndicTranscriptionError

ROOT = Path(__file__).resolve().parents[1]
MAX_AUDIO = 10 * 1024 * 1024

class Search(Filters):
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=5, ge=1, le=30)

class ClassifyRequest(BaseModel):
    text: str | None = Field(default=None, min_length=1, max_length=3201)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str = Field(default='', max_length=3000)

    @model_validator(mode='after')
    def check_input(self):
        if self.text is not None:
            if not self.text.strip() or self.title is not None or self.description:
                raise ValueError('Use text alone or title and optional description')
        elif self.title is None or not self.title.strip():
            raise ValueError('Provide text or title')
        return self

class PriorPost(BaseModel):
    title: str = Field(max_length=200)
    description: str = Field(max_length=3000)

class Risk(PriorPost):
    recent_same_author_posts: list[PriorPost] = Field(default_factory=list, max_length=100)


def create_app(engine=None, scorer=None, whisper_factory=None):
    @asynccontextmanager
    async def lifespan(app):
        e = engine if engine is not None else JobEngine(
            os.getenv('JOB_DB', str(ROOT / 'storage' / 'unified_jobs.db')), min_similarity=.78)
        try:
            if engine is None and not e.jobs and os.getenv('JOB_SEED', '1') == '1':
                e.seed(ROOT / 'data/jobs.json')
            # Persist application exclusions independently of personalization resets.
            with e.lock, e.db:
                e.db.execute('CREATE TABLE IF NOT EXISTS applied_jobs(user_id TEXT, job_id INTEGER, PRIMARY KEY(user_id, job_id))')
                e.db.execute("INSERT OR IGNORE INTO applied_jobs SELECT user_id, job_id FROM events WHERE kind='apply' AND job_id IS NOT NULL")
            app.state.engine = e
            app.state.searcher = RerankedSearch(e, scorer if scorer is not None else RelevanceModel(4), 30)
            app.state.whisper = None
            app.state.voice_lock = Lock()
            yield
        finally:
            if engine is None:
                e.close()

    app = FastAPI(title='Local Work Unified AI', version='1.2.0', lifespan=lifespan)

    def search_jobs(r, query, top_k=5, **filters):
        query = normalize(query)
        if not query:
            return {'normalized_query': query, 'count': 0, 'jobs': []}
        e = r.app.state.engine
        s = r.app.state.searcher
        with e.lock:
            ranked = s.candidates(query, **filters)
            jobs = select(s, ranked, query, .01, top_k)
        return {'normalized_query': query, 'count': len(jobs), 'jobs': jobs}

    @app.get('/health')
    def health(r: Request):
        e = r.app.state.engine
        with e.lock:
            return {'status': 'ok', 'jobs': len(e.jobs), 'device': str(e.encoder.device),
                    'reranker_device': str(r.app.state.searcher.scorer.device),
                    'whisper_loaded': r.app.state.whisper is not None}

    @app.post('/search')
    def search(body: Search, r: Request):
        return search_jobs(r, **body.model_dump())

    @app.post('/recommend')
    def recommend(body: Feed, r: Request):
        e = r.app.state.engine
        data = body.model_dump()
        k = data.pop('top_k')
        with e.lock:
            excluded = {row[0] for row in e.db.execute('SELECT job_id FROM applied_jobs WHERE user_id=?', (body.user_id,))}
            jobs = recommend_v3(e, **data, top_k=len(e.jobs), category_weight=.05, cf_weight=.05)
            jobs = [j for j in jobs if j['id'] not in excluded][:k]
        return {'count': len(jobs), 'jobs': jobs}

    @app.post('/events', status_code=201)
    def event(body: Event, r: Request):
        e = r.app.state.engine
        try:
            with e.lock:
                e.event(**body.model_dump())
                if body.kind == 'apply':
                    with e.db:
                        e.db.execute('INSERT OR IGNORE INTO applied_jobs VALUES (?,?)', (body.user_id, body.job_id))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {'recorded': True}

    @app.delete('/events/{user_id}')
    def reset(user_id: str, r: Request):
        r.app.state.engine.reset(user_id)
        return {'reset': True, 'application_exclusions_preserved': True}

    @app.post('/classify')
    def classify(body: ClassifyRequest, r: Request):
        return classify_v2(r.app.state.engine, body.text if body.text is not None else body.title, body.description)

    @app.post('/risk-check')
    def risk(body: Risk):
        return screen_post(body.title, body.description, [p.model_dump() for p in body.recent_same_author_posts])

    @app.put('/jobs')
    def upsert(body: Job, r: Request):
        # Local demo only: flag for manual review, do not infer fraud or silently publish flagged jobs.
        risk = screen_post(body.title, body.description)
        if body.status == 'OPEN' and body.post_type == 'JOB_OPENING' and risk['flags']:
            raise HTTPException(409, detail={'message': 'Post needs review before publication', 'screening': risk})
        e = r.app.state.engine
        data = body.model_dump()
        if data.get('category'):
            if data['category'] not in CATEGORIES:
                raise HTTPException(422, detail={'message':'Choose a supported category', 'categories':list(CATEGORIES)})
            classification = {'category':data['category'], 'method':'manual', 'similarity':None, 'needs_confirmation':False}
        else:
            classification = classify_v2(e, body.title, body.description)
            if classification['needs_confirmation']:
                raise HTTPException(422, detail={'message':'Confirm category and resubmit with category field', 'classification':classification, 'categories':list(CATEGORIES)})
            data['category'] = classification['category']
        return {'job': e.upsert(data), 'screening': risk, 'classification':classification}

    @app.post('/voice-search')
    def voice_search(r: Request, audio: UploadFile = File(...),
                     language: Literal['auto','en','te','hi'] = Form('auto'),
                     top_k: int = Form(5, ge=1, le=30)):
        payload = audio.file.read(MAX_AUDIO + 1)
        if not payload:
            raise HTTPException(400, 'Empty audio')
        if len(payload) > MAX_AUDIO:
            raise HTTPException(413, 'Audio exceeds 10 MiB')
        # Explicit regional languages use the independent local IndicConformer service.
        if language in ('te', 'hi'):
            try:
                text, lang = transcribe_indic(payload, language)
            except IndicUnavailable as exc:
                raise HTTPException(503, 'Regional voice service unavailable; start indic_service.py') from exc
            except IndicTranscriptionError as exc:
                raise HTTPException(422, 'Could not transcribe regional audio') from exc
            return {'transcript': text, 'language': lang, 'speech_model': 'indic-conformer-rnnt', **search_jobs(r, text, top_k)}
        # Whisper is loaded lazily, once, on CPU to preserve GPU VRAM.
        with r.app.state.voice_lock:
            if r.app.state.whisper is None:
                if whisper_factory is None:
                    from faster_whisper import WhisperModel
                    r.app.state.whisper = WhisperModel('small', device='cpu', compute_type='int8')
                else:
                    r.app.state.whisper = whisper_factory()
            try:
                text, lang = transcribe(r.app.state.whisper, BytesIO(payload), None if language == 'auto' else language)
            except Exception as exc:
                # Do not expose internal paths or model errors to clients.
                import logging
                logging.getLogger(__name__).exception('Voice transcription failed')
                raise HTTPException(422, 'Could not transcribe audio') from exc
        return {'transcript': text, 'language': lang, 'speech_model': 'whisper-small', **search_jobs(r, text, top_k)}

    return app

app = create_app()

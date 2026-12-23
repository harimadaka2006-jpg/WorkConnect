"""Marketplace-only inference API. No persistent catalog or user database."""
from contextlib import asynccontextmanager
from io import BytesIO
from threading import RLock
from collections import Counter, OrderedDict, defaultdict
from typing import Literal
import math
import os
import secrets
import time

import numpy as np
from fastapi import FastAPI, Depends, Header, HTTPException, Request, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.concurrency import run_in_threadpool

from job_ai_engine.core.engine import E5Encoder, JobEngine, BM25, tokens, job_text
from job_ai_engine.search.rerank_search import RelevanceModel, RerankedSearch
from job_ai_engine.search.occupation_search import (MIN_SHARE_OF_BEST, normalize, query_variants,
                                                    ranked_candidates, select)
from job_ai_engine.classification.classify_v2 import classify_v2
from job_ai_engine.moderation.risk_screen import screen_post
from job_ai_engine.voice.voice_search import transcribe
from job_ai_engine.voice.indic_client import (
    transcribe_indic, IndicUnavailable, IndicTranscriptionError,
)

MODEL_NAME = 'intfloat/multilingual-e5-small'
MODEL_VERSION = 'marketplace-e5-v1-title-description-256'
DIMENSION = 384
MAX_JOBS = 1000
MAX_AUDIO = 10 * 1024 * 1024
MAX_SAMPLES = 30 * 16000
WEIGHTS = {'search': 1., 'view': .5, 'click': 1.5, 'save': 3., 'apply': 5.}
STRONG = {'click': 1.5, 'save': 3., 'apply': 5.}
PROFILE_WEIGHT = 2.  # All profile skills together; one fresh search weighs 1.
MAX_ACTIVITY_WEIGHT = 3.  # However much someone searches, their skills keep about 2 places in 5.
RECENT_SEARCHES = 5  # Older searches still shape the order, but do not mark jobs as related.
STRONG_SHARE = .5  # A search result this close to the best one counts as what was meant.
RELEVANCE_PAIRS = 30  # Reranker budget shared by those searches: about the cost of one search.


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class TextBatch(StrictModel):
    texts: list[str] = Field(min_length=1, max_length=32)
    query: bool = False

    @model_validator(mode='after')
    def bounds(self):
        if any(not t.strip() or len(t) > 5300 for t in self.texts):
            raise ValueError('Invalid embedding text length')
        return self


class Document(StrictModel):
    id: int = Field(gt=0, le=9223372036854775807)
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1, max_length=5000)
    category: str = Field(default='', max_length=100)
    wage: float = Field(gt=0)
    wage_type: Literal['hourly', 'daily', 'monthly']
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    created_at: float = Field(ge=0)
    content_hash: str = Field(pattern=r'^[0-9a-f]{64}$')
    vector: list[float] = Field(min_length=DIMENSION, max_length=DIMENSION)

    @model_validator(mode='after')
    def validate_document(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError('Both coordinates required')
        if not math.isclose(math.sqrt(sum(x*x for x in self.vector)), 1., abs_tol=.01):
            raise ValueError('Expected normalized vector')
        return self


class Catalog(StrictModel):
    documents: list[Document] = Field(max_length=MAX_JOBS)
    top_k: int = Field(default=10, ge=1, le=30)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    radius_km: float | None = Field(default=None, gt=0, le=10000)

    @model_validator(mode='after')
    def validate_catalog(self):
        ids = [d.id for d in self.documents]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate document IDs')
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError('Both coordinates required')
        if self.radius_km is not None and self.latitude is None:
            raise ValueError('Radius requires coordinates')
        return self

    def geo(self):
        return dict(latitude=self.latitude, longitude=self.longitude, radius_km=self.radius_km)


class RankRequest(Catalog):
    query: str = Field(min_length=1, max_length=500)


class HistoryEvent(StrictModel):
    kind: Literal['search', 'view', 'click', 'save', 'apply']
    job_id: int | None = Field(default=None, gt=0)
    query: str | None = Field(default=None, max_length=500)
    ts: float = Field(ge=0)

    @model_validator(mode='after')
    def validate_event(self):
        if self.kind == 'search':
            if not self.query or self.job_id is not None:
                raise ValueError('Invalid search event')
        elif self.job_id is None or self.query is not None:
            raise ValueError('Invalid job event')
        return self


class PeerEvent(StrictModel):
    peer: str = Field(min_length=1, max_length=32)
    job_id: int = Field(gt=0)
    kind: Literal['click', 'save', 'apply']
    ts: float = Field(ge=0)


class RecommendRequest(Catalog):
    history: list[HistoryEvent] = Field(default_factory=list, max_length=300)
    peers: list[PeerEvent] = Field(default_factory=list, max_length=10000)
    exclude_ids: list[int] = Field(default_factory=list, max_length=MAX_JOBS)
    profile_text: str | None = Field(default=None, max_length=500)
    profile_categories: list[str] = Field(default_factory=list, max_length=30)


class Post(StrictModel):
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(default='', max_length=5000)


class RiskRequest(Post):
    recent_same_author_posts: list[Post] = Field(default_factory=list, max_length=100)


class Snapshot:
    """Reuse the original engine's retrieval methods without its SQLite constructor."""
    eligible = JobEngine.eligible
    result = JobEngine.result
    search = JobEngine.search

    def __init__(self, documents, encoder):
        self.encoder = encoder
        self.lock = RLock()
        self.min_similarity = .78
        self.jobs = [dict(d.model_dump(exclude={'vector'}), status='OPEN', post_type='JOB_OPENING') for d in documents]
        self.ids = {j['id']: i for i, j in enumerate(self.jobs)}
        self.vectors = np.asarray([d.vector for d in documents], dtype=np.float32).reshape(-1, DIMENSION)
        self.bm25 = BM25([tokens(job_text(j)+' '+j['category']) for j in self.jobs])


class CategoryClassifier:
    classify = JobEngine.classify

    def __init__(self, encoder):
        self.encoder = encoder
        self.lock = RLock()


class CachedScorer:
    """Remember reranker scores, so a feed reuses what the person's own searches
    already computed. Callers hold the model lock."""
    def __init__(self, scorer, size=20000):
        self.scorer = scorer
        self.device = scorer.device
        self.size = size
        self.cache = OrderedDict()

    def score(self, query, jobs):
        keys = [(query, job_text(j)) for j in jobs]
        known = {k: self.cache[k] for k in keys if k in self.cache}
        missing = {k: j for k, j in zip(keys, jobs) if k not in known}
        if missing:
            fresh = self.scorer.score(query, list(missing.values()))
            if len(fresh) != len(missing):
                raise RuntimeError('Unexpected number of reranker scores')
            known.update(zip(missing, fresh))
        for k in keys:
            self.cache[k] = known[k]
            self.cache.move_to_end(k)
        while len(self.cache) > self.size:
            self.cache.popitem(last=False)
        return [known[k] for k in keys]


def average(vectors, weights):
    if not weights or sum(weights) <= 1e-8:
        return None
    v = np.average(np.asarray(vectors), axis=0, weights=weights)
    norm = np.linalg.norm(v)
    return v/norm if norm > 1e-8 else None


def searched_jobs(snapshot, scorer, searches, geo):
    """IDs of the search page's own results for these searches, without weak extras.

    A result far below the best one stays only if a strong result shares its category.
    """
    found = set()
    if not searches:
        return found
    searcher = RerankedSearch(snapshot, scorer, RELEVANCE_PAIRS//len(searches))
    for text in searches:
        queries = query_variants(text)
        if queries[0]:
            ranked = ranked_candidates(searcher, queries, **geo)
            results = select(searcher, ranked, queries[0], .01, len(ranked), MIN_SHARE_OF_BEST)
            strong = [j for j in results if j['reranker_score'] >= STRONG_SHARE*results[0]['reranker_score']]
            fields = {j['category'] for j in strong if j['category']}
            found.update(j['id'] for j in strong)
            found.update(j['id'] for j in results if j['category'] in fields)
    return found


def feed_order(scores, skills, activity, activity_weight):
    """Order scored jobs as (index, related) pairs.

    Jobs related to profile skills and jobs related to activity form two lists.
    They share the top places in proportion to their weights, so neither can
    push the other far down. Everything else follows, marked as unrelated.
    """
    def ranked(values):
        return sorted(values, key=lambda i: (-values[i], -scores[i], i))
    lanes = [[ranked(skills), PROFILE_WEIGHT, 0], [ranked(activity), min(activity_weight, MAX_ACTIVITY_WEIGHT), 0]]
    order, placed = [], set()
    while True:
        for lane in lanes:
            lane[0] = [i for i in lane[0] if i not in placed]
        waiting = [lane for lane in lanes if lane[0]]
        if not waiting:
            break
        # Highest weight per place already used; a tie goes to the list with fewer places.
        lane = max(waiting, key=lambda x: (x[1]/(x[2]+1), -x[2]))
        i = lane[0][0]
        lane[2] += 1
        placed.add(i)
        order.append((i, True))
    return order + [(i, False) for i in ranked(scores) if i not in placed]


def recommendation(snapshot, request, scorer):
    """Adapt V2/V3 to supplied history; preserve decay, affinity and CF support."""
    now = time.time()
    ids, distances = snapshot.eligible(**request.geo())
    if not len(ids):
        return []
    vectors, weights, categories, seen = [], [], Counter(), set()
    searches, chosen_categories = [], set()
    target = {}
    for event in sorted(request.history, key=lambda e: -e.ts):
        query = normalize(event.query) if event.kind == 'search' and event.query else None
        key = (event.kind, event.job_id, query)
        if key in seen:
            continue
        seen.add(key)
        weight = WEIGHTS[event.kind] * math.exp(-max(0, now-event.ts)/(30*86400))
        if query:
            vector = snapshot.encoder.query(query)
            if len(searches) < RECENT_SEARCHES:
                searches.append(event.query)
        elif event.job_id in snapshot.ids:
            i = snapshot.ids[event.job_id]
            vector = snapshot.vectors[i]
            category = snapshot.jobs[i].get('category')
            if category:
                categories[category] += weight
                if event.kind in STRONG:
                    chosen_categories.add(category)
            if event.kind in STRONG and event.ts >= now-90*86400:
                target[event.job_id] = max(target.get(event.job_id, 0), weight)
        else:
            continue
        vectors.append(vector)
        weights.append(weight)
    activity_weight, activity_vector = sum(weights), average(vectors, weights)
    skill_vector = None
    if request.profile_text and request.profile_text.strip():
        skill_vector = snapshot.encoder.query(normalize(request.profile_text))
        vectors.append(skill_vector)
        weights.append(PROFILE_WEIGHT)
    profile = average(vectors, weights)
    similarities = snapshot.vectors @ profile if profile is not None else None
    excluded = set(request.exclude_ids)
    total_category = sum(categories.values())
    scores = {}
    for i in ids:
        i = int(i)
        job = snapshot.jobs[i]
        if job['id'] in excluded:
            continue
        fresh = math.exp(-max(0, now-job['created_at'])/(14*86400))
        distance = distances[i]
        proximity = 1/(1+distance/10) if distance is not None else 0
        if similarities is None:
            score = .65*fresh + .35*proximity
        else:
            score = .85*float(similarities[i]) + .10*proximity + .05*fresh
            if total_category:
                score = .95*score + .05*categories[job['category']]/total_category
        scores[i] = score
    # Original V3 user-user similarity, recency, shrinkage, two-peer support.
    peer_profiles = defaultdict(dict)
    for event in request.peers:
        if event.job_id not in snapshot.ids or event.ts < now-90*86400:
            continue
        weight = STRONG[event.kind]*math.exp(-max(0, now-event.ts)/(30*86400))
        p = peer_profiles[event.peer]
        p[event.job_id] = max(p.get(event.job_id, 0), weight)
    neighbors = []
    if len(target) >= 2:
        norm = math.sqrt(sum(w*w for w in target.values()))
        for peer, p in peer_profiles.items():
            overlap = target.keys() & p.keys()
            if len(overlap) < 2:
                continue
            sim = sum(target[j]*p[j] for j in overlap)/(norm*math.sqrt(sum(w*w for w in p.values())))
            sim *= len(overlap)/(len(overlap)+2)
            if sim > 0:
                neighbors.append((sim, peer, p))
    neighbors = sorted(neighbors, key=lambda x: (-x[0], x[1]))[:20]
    votes, support = defaultdict(float), Counter()
    total = sum(s for s, _, _ in neighbors)
    if total:
        for similarity, _, p in neighbors:
            for jid, weight in p.items():
                if jid not in target:
                    votes[jid] += similarity*weight/5.
                    support[jid] += 1
    cf = {jid: min(1., vote/total) for jid, vote in votes.items() if support[jid] >= 2}
    has_cf = any(snapshot.jobs[i]['id'] in cf for i in scores)
    base_scores = dict(scores)
    if has_cf:
        scores = {i: .95*s + .05*cf.get(snapshot.jobs[i]['id'], 0.) for i, s in scores.items()}
    if similarities is not None:
        jobs = snapshot.jobs
        found = searched_jobs(snapshot, scorer, searches, request.geo())
        skill_categories = set(request.profile_categories)
        skills, activity = {}, {}
        for i in scores:
            job = jobs[i]
            # Swap the blended similarity for the list's own, keeping the other parts.
            if skill_vector is not None and job['category'] in skill_categories:
                skills[i] = scores[i] + .85*float(snapshot.vectors[i] @ skill_vector - similarities[i])
            if activity_vector is not None and (job['id'] in found or job['category'] in chosen_categories
                                                or cf.get(job['id'], 0.) > 0):
                activity[i] = scores[i] + .85*float(snapshot.vectors[i] @ activity_vector - similarities[i])
        results = []
        for i, related in feed_order(scores, skills, activity, activity_weight)[:request.top_k]:
            job = snapshot.result(i, scores[i], distances[i], similarities[i])
            job.update(content_score=float(base_scores[i]), related=related,
                       collaborative_score=float(cf.get(job['id'], 0.)))
            results.append(job)
        return results
    # Nothing is known about this person: newest and nearest jobs, varied by category.
    results, used = [], Counter()
    while scores and len(results) < request.top_k:
        def adjusted(i):
            return scores[i] - .05*used[snapshot.jobs[i]['category'] or 'Other']
        i = min(scores, key=lambda n: (-adjusted(n), snapshot.jobs[n]['id']))
        job = snapshot.result(i, scores.pop(i), distances[i])
        job['content_score'] = float(base_scores[i])
        job['collaborative_score'] = 0.
        used[job['category'] or 'Other'] += 1
        results.append(job)
    return results


def compact(job):
    return {k: job.get(k) for k in ('id', 'content_hash', 'ranking_score', 'semantic_similarity', 'bm25_score', 'reranker_score', 'distance_km', 'content_score', 'collaborative_score', 'related')}


def create_app(encoder=None, scorer=None, token=None, whisper_factory=None, indic=None):
    @asynccontextmanager
    async def lifespan(app):
        configured_token = token if token is not None else os.environ.get('MARKETPLACE_AI_TOKEN', '')
        if len(configured_token) < 32:
            raise RuntimeError('Set MARKETPLACE_AI_TOKEN (at least 32 characters)')
        app.state.token = configured_token
        app.state.encoder = encoder if encoder is not None else E5Encoder(MODEL_NAME)
        app.state.scorer = CachedScorer(scorer if scorer is not None else RelevanceModel(4))
        app.state.classifier = CategoryClassifier(app.state.encoder)
        app.state.model_lock = RLock()
        app.state.voice_lock = RLock()
        app.state.whisper = None
        yield

    app = FastAPI(title='Marketplace internal inference', version='1.0.0', lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    def authenticate(request: Request, x_ai_token: str = Header(default='')):
        if not secrets.compare_digest(x_ai_token.encode(), request.app.state.token.encode()):
            raise HTTPException(401, 'Unauthorized internal request')

    @app.get('/health', dependencies=[Depends(authenticate)])
    def health(r: Request):
        result = dict(status='ok', model_name=MODEL_NAME, model_version=MODEL_VERSION, dimension=DIMENSION, device=str(r.app.state.encoder.device), reranker_device=str(r.app.state.scorer.device), whisper_loaded=r.app.state.whisper is not None)
        if result['device'].startswith('cuda') or result['reranker_device'].startswith('cuda'):
            import torch
            if torch.cuda.is_available():
                mib = 1024**2
                result.update(cuda_allocated_mib=round(torch.cuda.memory_allocated()/mib,2),
                    cuda_reserved_mib=round(torch.cuda.memory_reserved()/mib,2),
                    cuda_peak_allocated_mib=round(torch.cuda.max_memory_allocated()/mib,2),
                    cuda_peak_reserved_mib=round(torch.cuda.max_memory_reserved()/mib,2))
        return result

    @app.post('/embed', dependencies=[Depends(authenticate)])
    def embed(body: TextBatch, r: Request):
        with r.app.state.model_lock:
            vectors = np.asarray(r.app.state.encoder.encode(body.texts, query=body.query), dtype=np.float32)
        if vectors.shape != (len(body.texts), DIMENSION) or not np.isfinite(vectors).all() or not np.allclose(np.linalg.norm(vectors, axis=1), 1., atol=.01):
            raise HTTPException(503, 'Invalid embedding output')
        return dict(model_name=MODEL_NAME, model_version=MODEL_VERSION, dimension=DIMENSION, vectors=vectors.tolist())

    @app.post('/rank', dependencies=[Depends(authenticate)])
    def rank(body: RankRequest, r: Request):
        queries = query_variants(body.query)
        query = queries[0]
        if not query or not body.documents:
            return {'normalized_query': query, 'hits': []}
        with r.app.state.model_lock:
            snapshot = Snapshot(body.documents, r.app.state.encoder)
            searcher = RerankedSearch(snapshot, r.app.state.scorer, 30)
            ranked = ranked_candidates(searcher, queries, **body.geo())
            hits = select(searcher, ranked, query, .01, body.top_k, MIN_SHARE_OF_BEST)
        return {'normalized_query': query, 'hits': [compact(j) for j in hits]}

    @app.post('/recommend', dependencies=[Depends(authenticate)])
    def recommend(body: RecommendRequest, r: Request):
        with r.app.state.model_lock:
            snapshot = Snapshot(body.documents, r.app.state.encoder)
            hits = recommendation(snapshot, body, r.app.state.scorer)
        return {'hits': [compact(j) for j in hits]}

    @app.post('/classify', dependencies=[Depends(authenticate)])
    def classify(body: Post, r: Request):
        with r.app.state.model_lock:
            return classify_v2(r.app.state.classifier, body.title, body.description)

    @app.post('/risk-check', dependencies=[Depends(authenticate)])
    def risk(body: RiskRequest):
        return screen_post(body.title, body.description, [p.model_dump() for p in body.recent_same_author_posts])

    def recognize(payload, language, state):
        if language in ('te', 'hi'):
            try:
                text, lang = (indic or transcribe_indic)(payload, language)
            except IndicUnavailable as exc:
                raise HTTPException(503, 'Regional voice service unavailable') from exc
            except IndicTranscriptionError as exc:
                raise HTTPException(422, 'Could not transcribe regional audio') from exc
            speech_model = 'indic-conformer-rnnt'
        else:
            with state.voice_lock:
                try:
                    # Bound decoded duration, not merely compressed bytes.
                    import av
                    resampler = av.AudioResampler(format='fltp', layout='mono', rate=16000)
                    chunks, count = [], 0
                    with av.open(BytesIO(payload)) as source:
                        for frame in source.decode(audio=0):
                            for f in resampler.resample(frame):
                                a = f.to_ndarray().reshape(-1)
                                count += a.size
                                if count > MAX_SAMPLES:
                                    raise ValueError('Audio exceeds 30 seconds')
                                chunks.append(a)
                        for f in resampler.resample(None):
                            a = f.to_ndarray().reshape(-1)
                            count += a.size
                            if count > MAX_SAMPLES:
                                raise ValueError('Audio exceeds 30 seconds')
                            chunks.append(a)
                    if not count:
                        raise ValueError('Empty decoded audio')
                    waveform = np.concatenate(chunks).astype(np.float32)
                except Exception as exc:
                    raise HTTPException(422, 'Invalid audio or duration exceeds 30 seconds') from exc
                if state.whisper is None:
                    if whisper_factory is not None:
                        state.whisper = whisper_factory()
                    else:
                        from faster_whisper import WhisperModel
                        state.whisper = WhisperModel('small', device='cpu', compute_type='int8')
                try:
                    text, lang = transcribe(state.whisper, waveform, None if language == 'auto' else language)
                except Exception as exc:
                    raise HTTPException(422, 'Could not transcribe audio') from exc
            speech_model = 'whisper-small'
        text = text.strip()
        if len(text) > 500:
            raise HTTPException(422, 'Transcript exceeds search length')
        return {'transcript': text, 'language': lang, 'speech_model': speech_model}

    @app.post('/transcribe', dependencies=[Depends(authenticate)])
    async def speech(r: Request, language: Literal['en','te','hi','auto'] = Query('en')):
        payload = bytearray()
        async for chunk in r.stream():
            if len(payload)+len(chunk) > MAX_AUDIO:
                raise HTTPException(413, 'Audio exceeds 10 MiB')
            payload.extend(chunk)
        if not payload:
            raise HTTPException(400, 'Empty audio')
        return await run_in_threadpool(recognize, bytes(payload), language, r.app.state)

    return app


app = create_app()

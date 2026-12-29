"""MySQL-authoritative AI orchestration. Inference never receives account PII."""
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import json

from sqlalchemy import select, and_, or_, func
from sqlalchemy.orm import Session
from app.ai.client import AIClient, AIError, MODEL_NAME, MODEL_VERSION, DIMENSION, MAX_JOBS, unpack_vector
from app.ai.adapters import document, epoch, within_radius
from app.models.user import User
from app.models.job import Job
from app.models.job_embedding import JobEmbedding
from app.models.interaction import Interaction
from app.models.saved_job import SavedJob
from app.models.application import Application
from app.models.skill import Skill
from app.models.user_skill import UserSkill
from app.repositories.job_repository import JobRepository
from app.repositories.interaction_repository import InteractionRepository
from app.schemas.job import JobPublicResponse, JobScreeningResult
from app.schemas.ai import (AIResults, RankedJob, VoiceResults, AISearchRequest,
                            ClassificationResponse, ScreeningResponse)
from app.services.job_content import calculate_job_content_hash
from app.services.job_service import JobService
from app.services.training_data_service import TrainingDataService

CATEGORY_MAP = {
    'Agriculture':'Agriculture', 'Construction':'Construction',
    'Domestic':'Household Services', 'Electrical':'Electrical',
    'Plumbing':'Plumbing', 'Driving':'Transportation',
    'Painting':'Construction', 'Cooking':'Food and Hospitality',
    'Gardening':'Gardening and Landscaping', 'Security':'Security',
    'Warehouse':'Warehouse and Logistics', 'Other':None,
}


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AIService:
    def __init__(self, db: Session, client=None):
        self.db = db
        self.client = client if client is not None else AIClient()

    def _active(self, user_id, *, admin=False, lock=False):
        stmt = select(User).where(User.id == user_id).execution_options(populate_existing=True)
        if lock:
            stmt = stmt.with_for_update()
        user = self.db.scalar(stmt)
        if user is None or not user.is_active or (admin and not user.is_admin):
            raise AIError('Account not authorized', 403)
        return user

    def _conditions(self, user_id, filters):
        conditions = [*JobRepository.public_conditions(utc_now()), Job.employer_id != user_id]
        for field in ('wage_type','category','city','state'):
            value = getattr(filters, field)
            if value is not None:
                conditions.append(getattr(Job, field) == value)
        if filters.wage_type is not None:
            conditions.append(Job.currency == 'INR')
        if filters.min_wage is not None:
            conditions.append(Job.wage_amount >= Decimal(str(filters.min_wage)))
        return conditions

    def _catalog(self, user_id, filters):
        join = and_(JobEmbedding.job_id == Job.id, JobEmbedding.model_name == MODEL_NAME,
                    JobEmbedding.model_version == MODEL_VERSION)
        rows = self.db.execute(select(Job, JobEmbedding).outerjoin(JobEmbedding, join)
                               .where(*self._conditions(user_id, filters)).order_by(Job.id)
                               .limit(MAX_JOBS+1)).all()
        if len(rows) > MAX_JOBS:
            raise AIError('Catalog exceeds local inference limit; narrow city, category or wage filters', 503)
        documents, missing = [], 0
        for job, embedding in rows:
            if not within_radius(job, filters):
                continue
            if (embedding is None or embedding.embedding_dimension != DIMENSION
                    or embedding.content_hash != calculate_job_content_hash(job)):
                missing += 1
                continue
            try:
                documents.append(document(job, embedding))
            except ValueError:
                missing += 1
        return documents, missing

    def _exclusions(self, user_id, ids):
        if not ids:
            return set()
        # All application statuses are excluded: the recruitment policy allows
        # one application per worker/job, even after rejection or withdrawal.
        applied = set(self.db.scalars(select(Application.job_id).where(
            Application.applicant_id == user_id, Application.job_id.in_(ids))))
        # Latest explicit preference per job, with a 90-day dismissal window.
        # A later click/save/apply reverses a dismissal, a passive view does not.
        recent = (select(Interaction.job_id, Interaction.interaction_type,
                         func.row_number().over(partition_by=Interaction.job_id,
                             order_by=(Interaction.created_at.desc(), Interaction.id.desc())).label('rn'))
                  .where(Interaction.user_id == user_id, Interaction.job_id.in_(ids),
                         Interaction.interaction_type.in_(['dismiss','click','save','apply']),
                         Interaction.created_at >= utc_now()-timedelta(days=90)).subquery())
        dismissed = set(self.db.scalars(select(recent.c.job_id).where(recent.c.rn == 1, recent.c.interaction_type == 'dismiss')))
        return applied | dismissed

    def _preferences(self, user_id, ids):
        saved = {s.job_id:s.saved_at for s in self.db.scalars(select(SavedJob).where(
            SavedJob.user_id == user_id, SavedJob.job_id.in_(ids)))}
        applied = {a.job_id:a.created_at for a in self.db.scalars(select(Application).where(
            Application.applicant_id == user_id, Application.job_id.in_(ids),
            Application.status.in_(['pending','shortlisted','accepted'])))}
        rows = self.db.scalars(select(Interaction).where(Interaction.user_id == user_id,
            Interaction.created_at >= utc_now()-timedelta(days=90))
            .order_by(Interaction.created_at.desc(), Interaction.id.desc()).limit(100)).all()
        history = []
        for event in rows:
            kind = 'search' if event.interaction_type == 'voice_search' else event.interaction_type
            if kind == 'search' and event.search_query:
                history.append(dict(kind=kind, query=event.search_query[:500], ts=epoch(event.created_at)))
            elif kind in ('view','click') and event.job_id in ids:
                history.append(dict(kind=kind, job_id=event.job_id, ts=epoch(event.created_at)))
            # Save/apply signals come from actual current records below, not
            # stale historical events after unsave/withdraw/rejection.
        history += [dict(kind='save',job_id=jid,ts=epoch(ts)) for jid,ts in saved.items()]
        history += [dict(kind='apply',job_id=jid,ts=epoch(ts)) for jid,ts in applied.items()]
        history = sorted(history, key=lambda e:-e['ts'])[:300]
        skills = self.db.execute(select(Skill.name, Skill.category).join(UserSkill, UserSkill.skill_id == Skill.id)
            .where(UserSkill.user_id == user_id).order_by(Skill.name).limit(30)).all()
        profile_text = ', '.join(name for name, _ in skills)[:500] or None
        return history, profile_text, sorted({category for _, category in skills})

    def _peers(self, user_id, ids, history):
        target_ids = {e['job_id'] for e in history if e['kind'] in ('click','save','apply') and 'job_id' in e}
        if len(target_ids) < 2:
            return []
        since = utc_now()-timedelta(days=90)
        # Current-state checks suppress obsolete save/apply history. No peer
        # search text, names, phone numbers or email addresses leave MySQL.
        live_save = select(SavedJob.user_id).where(SavedJob.user_id == Interaction.user_id,
                        SavedJob.job_id == Interaction.job_id).exists()
        live_apply = select(Application.id).where(Application.applicant_id == Interaction.user_id,
                        Application.job_id == Interaction.job_id,
                        Application.status.in_(['pending','shortlisted','accepted'])).exists()
        strong = or_(Interaction.interaction_type == 'click',
                     and_(Interaction.interaction_type == 'save', live_save),
                     and_(Interaction.interaction_type == 'apply', live_apply))
        eligible = [Interaction.user_id != user_id, Interaction.created_at >= since, User.is_active.is_(True), strong]
        overlapping = (select(Interaction.user_id).join(User, User.id == Interaction.user_id)
                        .where(*eligible, Interaction.job_id.in_(target_ids))
                        .group_by(Interaction.user_id).having(func.count(func.distinct(Interaction.job_id)) >= 2)
                        .order_by(func.count(func.distinct(Interaction.job_id)).desc(), Interaction.user_id).limit(100)).subquery()
        rows = self.db.execute(select(Interaction.user_id, Interaction.job_id, Interaction.interaction_type,
                                      func.max(Interaction.created_at).label('ts'))
                 .join(User, User.id == Interaction.user_id)
                 .where(*eligible, Interaction.user_id.in_(select(overlapping.c.user_id)), Interaction.job_id.in_(ids))
                 .group_by(Interaction.user_id, Interaction.job_id, Interaction.interaction_type)
                 .order_by(func.max(Interaction.created_at).desc(), Interaction.user_id, Interaction.job_id, Interaction.interaction_type)
                 .limit(10000)).all()
        aliases = {}
        result = []
        for uid, jid, kind, ts in rows:
            alias = aliases.setdefault(uid, f'p{len(aliases)+1}')
            result.append(dict(peer=alias, job_id=jid, kind=kind, ts=epoch(ts)))
        return result

    def _hydrate(self, user_id, filters, documents, ranking, missing, *, recommendations=False):
        # AI may not invent IDs, substitute content or repeat jobs.
        sent = {d['id']:d['content_hash'] for d in documents}
        seen = set()
        if len(ranking.hits) > filters.top_k:
            raise AIError('Invalid ranking response')
        for hit in ranking.hits:
            if hit.id in seen or sent.get(hit.id) != hit.content_hash:
                raise AIError('Invalid ranking response')
            seen.add(hit.id)
        if recommendations:
            seen -= self._exclusions(user_id, seen)
        rows = self.db.execute(select(Job, JobEmbedding).join(JobEmbedding, and_(
            JobEmbedding.job_id == Job.id, JobEmbedding.model_name == MODEL_NAME,
            JobEmbedding.model_version == MODEL_VERSION)).where(Job.id.in_(seen),
            *self._conditions(user_id, filters)).execution_options(populate_existing=True)).all() if seen else []
        current = {}
        for job, embedding in rows:
            if (not within_radius(job, filters) or embedding.embedding_dimension != DIMENSION
                or embedding.content_hash != sent[job.id]):
                continue
            try:
                unpack_vector(embedding.embedding)
            except ValueError:
                continue
            current[job.id] = job
        items = []
        for hit in ranking.hits:
            job = current.get(hit.id)
            if job is None or calculate_job_content_hash(job) != hit.content_hash:
                continue
            items.append(RankedJob(job=JobPublicResponse.model_validate(job),
                                   **hit.model_dump(exclude={'id','content_hash'})))
        return AIResults(items=items, count=len(items), indexed_candidates=len(documents),
                         unindexed_candidates=missing, normalized_query=ranking.normalized_query)

    def _keep(self, user_id, request, result, kind, *, language=None):
        """Save the list for training if the person allowed it. Never fails the search."""
        result.shown_list_id = TrainingDataService(self.db).record_list(
            user_id, kind=kind, filters=request.model_dump(mode='json'),
            results=[(position, item.job, item.model_dump(mode='json', exclude={'job'}))
                     for position, item in enumerate(result.items, 1)],
            candidates=result.indexed_candidates, query=getattr(request, 'query', None),
            normalized_query=result.normalized_query, language=language)
        return result

    def health(self, user_id):
        self._active(user_id)
        self.db.rollback()
        return self.client.health()

    def search(self, user_id, request, *, event_type='search', language=None):
        try:
            self._active(user_id)
            docs, missing = self._catalog(user_id, request)
            self.db.rollback()  # Never hold an open DB snapshot across inference.
            from app.ai.client import Ranking
            ranking = self.client.rank(dict(documents=docs, query=request.query, top_k=request.top_k, **request.geo())) if docs else Ranking(hits=[], normalized_query=request.query)
            self._active(user_id, lock=True)
            result = self._hydrate(user_id, request, docs, ranking, missing)
            InteractionRepository(self.db).create(user_id=user_id, interaction_type=event_type,
                    search_query=request.query, source='voice_search' if event_type == 'voice_search' else 'search',
                    event_metadata={'origin':'ai_backend'})
            self.db.commit()
            return self._keep(user_id, request, result, event_type, language=language)
        except Exception:
            self.db.rollback()
            raise

    def recommend(self, user_id, request):
        try:
            self._active(user_id)
            docs, missing = self._catalog(user_id, request)
            ids = {d['id'] for d in docs}
            history, profile, profile_categories = self._preferences(user_id, ids)
            peers = self._peers(user_id, ids, history)
            excluded = self._exclusions(user_id, ids)
            self.db.rollback()
            from app.ai.client import Ranking
            ranking = self.client.recommend(dict(documents=docs, top_k=request.top_k, **request.geo(),
                        history=history, profile_text=profile, profile_categories=profile_categories, peers=peers, exclude_ids=sorted(excluded))) if docs else Ranking(hits=[])
            self._active(user_id)
            result = self._hydrate(user_id, request, docs, ranking, missing, recommendations=True)
            self.db.rollback()
            return self._keep(user_id, request, result, 'recommendation') if result.items else result
        except Exception:
            self.db.rollback()
            raise

    def classify(self, user_id, request):
        self._active(user_id)
        self.db.rollback()
        result = self.client.classify(request.title, request.description)
        self._active(user_id)
        return ClassificationResponse(**result.model_dump(), suggested_marketplace_category=CATEGORY_MAP.get(result.category))

    def screen(self, admin_id, job_id):
        try:
            self._active(admin_id, admin=True)
            job = JobService(self.db).get_admin_job(admin_id, job_id)
            if job.status != 'draft' or job.moderation_status != 'pending':
                raise AIError('Only pending drafts can be screened', 409)
            prior = [dict(title=title, description=description) for title, description in self.db.execute(
                select(Job.title, Job.description).where(Job.employer_id == job.employer_id,
                    Job.id != job_id, Job.created_at >= utc_now()-timedelta(days=30))
                    .order_by(Job.created_at.desc(), Job.id.desc()).limit(100))]
            self.db.rollback()
            result = self.client.risk(job.title, job.description, prior)
            self._active(admin_id, admin=True, lock=True)
            score = (Decimal(result.rule_score)/Decimal(13)).quantize(Decimal('0.00001'))
            reason = json.dumps(dict(review_priority=result.review_priority, rule_score=result.rule_score,
                flags=[dict(code=f.code, weight=f.weight, evidence=f.evidence[:160]) for f in result.flags]),
                ensure_ascii=False, separators=(',',':'))
            screened = JobService(self.db).apply_screening_result(job_id, JobScreeningResult(
                expected_content_hash=job.content_hash, risk_score=score, risk_reason=reason, flagged=bool(result.flags)))
            return ScreeningResponse(job=screened, screening=result)
        except Exception:
            self.db.rollback()
            raise

    def voice_search(self, user_id, audio, filters, language):
        self._active(user_id)
        self.db.rollback()
        transcript = self.client.transcribe(audio, language)
        text = ' '.join(transcript.transcript.split())
        if not text:
            self._active(user_id)
            result = AIResults(items=[], count=0, indexed_candidates=0, unindexed_candidates=0, normalized_query='')
        else:
            request = AISearchRequest(query=text, **filters.model_dump())
            result = self.search(user_id, request, event_type='voice_search', language=transcript.language)
        return VoiceResults(**result.model_dump(), **transcript.model_dump())
